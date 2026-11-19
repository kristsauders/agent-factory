#!/usr/bin/env python3
"""Watchdog for unattended OpenCode sessions (runs as factory-watchdog.service, every 60 s).

A session counts as stalled when OpenCode reports it busy but nothing in it (or in its subagent sessions) has changed
for STALL_MIN minutes. This catches the known "finished subagent does not wake the parent" problem and hung requests.

Action for stalled sessions:
  * LoopTroop-owned sessions (worktrees under .looptroop/): log only. LoopTroop has its own timeouts and Ralph-loop retries.
  * all other sessions: abort the stuck turn, then send a nudge so it continues with what it has. At most MAX_NUDGES
    per session; after that it is only logged.
Also checks free disk space and stops LoopTroop (no new work) if free space falls below DISK_MIN_GB.

Log: ~/factory/logs/watchdog.log    State: ~/factory/state/watchdog.json
"""
import base64, json, os, shutil, subprocess, time, urllib.parse, urllib.request

HOME = os.path.expanduser("~")
BASE = os.environ.get("OPENCODE_URL", "http://127.0.0.1:4096")
STALL_MIN = float(os.environ.get("WATCHDOG_STALL_MIN", "20"))
MAX_NUDGES = int(os.environ.get("WATCHDOG_MAX_NUDGES", "2"))
DRY = os.environ.get("WATCHDOG_DRY") == "1"   # log what it would do, change nothing
DISK_MIN_GB = float(os.environ.get("WATCHDOG_DISK_MIN_GB", "25"))
LOG = os.path.join(HOME, "factory/logs/watchdog.log")
STATE = os.path.join(HOME, "factory/state/watchdog.json")
NUDGE = ("[watchdog] This session made no progress for a while and the stuck step was interrupted. If you were waiting "
         "for a subagent, check its result now and continue. Otherwise continue from where you left off; if you are "
         "stuck, summarise what you tried and ask the architect subagent for a different approach.")


def log(msg):
    line = time.strftime("%Y-%m-%d %H:%M:%S ") + msg
    print(line, flush=True)
    with open(LOG, "a") as f:
        f.write(line + "\n")


def api(path, body=None, method=None):
    pw = os.environ.get("OPENCODE_SERVER_PASSWORD", "")
    req = urllib.request.Request(BASE + path, json.dumps(body).encode() if body is not None else None, method=method)
    req.add_header("Content-Type", "application/json")
    if pw:
        req.add_header("Authorization", "Basic " + base64.b64encode(f"opencode:{pw}".encode()).decode())
    with urllib.request.urlopen(req, timeout=30) as r:
        data = r.read()
        return json.loads(data) if data else None


def latest_ts(obj):
    """Largest epoch-millisecond timestamp found anywhere in obj."""
    best = 0
    if isinstance(obj, dict):
        for k, v in obj.items():
            if isinstance(v, (int, float)) and k in ("created", "updated", "start", "end", "completed") and v > 1e12:
                best = max(best, v)
            else:
                best = max(best, latest_ts(v))
    elif isinstance(obj, list):
        for v in obj:
            best = max(best, latest_ts(v))
    return best


def activity(sid, depth=0):
    """Most recent activity in a session and its subagent sessions (ms)."""
    t = latest_ts(api(f"/session/{sid}").get("time", {}))
    try:
        msgs = api(f"/session/{sid}/message?limit=3")
        t = max(t, latest_ts(msgs[-3:] if isinstance(msgs, list) else msgs))
    except Exception:
        pass
    if depth < 2:
        for child in api(f"/session/{sid}/children") or []:
            t = max(t, activity(child["id"], depth + 1))
    return t


def check_disk(state):
    free = shutil.disk_usage(HOME).free / 1e9
    if free < DISK_MIN_GB and not state.get("disk_stopped"):
        log(f"DISK free {free:.0f} GB < {DISK_MIN_GB:.0f} GB: stopping looptroop.service (no new work). "
            f"Free space, then: systemctl --user start factory-agents")
        subprocess.run(["systemctl", "--user", "stop", "factory-agents.service", "looptroop.service"])
        state["disk_stopped"] = True
    elif free >= DISK_MIN_GB + 5:
        state.pop("disk_stopped", None)


def main():
    os.makedirs(os.path.dirname(STATE), exist_ok=True)
    state = json.load(open(STATE)) if os.path.exists(STATE) else {}
    check_disk(state)
    now = time.time() * 1000
    busy = {}
    try:
        # OpenCode tracks status per project directory: ask each directory with recent sessions.
        recent = {s["directory"] for s in api("/experimental/session?limit=200") or []
                  if s.get("directory") and latest_ts(s.get("time", {})) > now - 2 * 86400000}
        for d in recent:
            st = api("/session/status?directory=" + urllib.parse.quote(d)) or {}
            busy.update({k: v for k, v in st.items() if v.get("type") != "idle"})
    except Exception as e:
        log(f"opencode not reachable: {e}")
    nudges = state.setdefault("nudges", {})
    for sid in busy:
        try:
            s = api(f"/session/{sid}")
            if s.get("parentID"):
                continue  # judged through its parent
            idle_min = (now - activity(sid)) / 60000
            if DRY:
                log(f"[dry] busy {sid} idle {idle_min:.1f} min")
            if idle_min < STALL_MIN:
                continue
            where = s.get("directory", "")
            name = f"{sid} '{s.get('title', '')[:60]}' in {where}"
            if "/.looptroop/" in where or "looptroop" in s.get("title", "").lower():
                if not state.get(f"logged:{sid}"):
                    log(f"STALL {idle_min:.0f} min (LoopTroop-owned, left to LoopTroop): {name}")
                    state[f"logged:{sid}"] = 1
                continue
            n = nudges.get(sid, 0)
            if n >= MAX_NUDGES:
                if not state.get(f"logged:{sid}"):
                    log(f"STALL {idle_min:.0f} min, nudge limit reached, needs a human: {name}")
                    state[f"logged:{sid}"] = 1
                continue
            log(f"STALL {idle_min:.0f} min: aborting stuck turn and nudging ({n + 1}/{MAX_NUDGES}): {name}")
            if DRY:
                continue
            api(f"/session/{sid}/abort", {}, "POST")
            time.sleep(3)
            api(f"/session/{sid}/prompt_async", {"parts": [{"type": "text", "text": NUDGE}]}, "POST")
            nudges[sid] = n + 1
        except Exception as e:
            log(f"error checking {sid}: {e}")
    json.dump(state, open(STATE, "w"), indent=1)


if __name__ == "__main__":
    main()
