#!/usr/bin/env python3
"""Nov 23 candidate run: wait for the downloads and for the machine to be idle, then test the new models.

Idle = no tokens generated or processed by any loaded model for QUIET minutes. Steps (log: logs/candidates-nov23.log):
  1. restart factory-agents so OpenCode loads the new models and the `eval` agent
  2. test_router.py (load + tool call), review_eval.py (planted bugs), agentic_eval.py (ledger task with hidden tests)
"""
import json, os, re, subprocess, sys, time, urllib.request

F = os.path.expanduser("~/factory")
NEW = ["ornith35", "gptoss", "ornith122"]
AGENTIC = ["coder", "ornith35", "gptoss", "ornith122", "bolt", "mistral4"]
QUIET = 15


def log(msg):
    line = time.strftime("%Y-%m-%d %H:%M:%S ") + msg
    print(line, flush=True)


def activity():
    total = 0
    try:
        run = json.load(urllib.request.urlopen("http://127.0.0.1:9292/running", timeout=10)).get("running", [])
    except Exception:
        return None
    for m in run:
        try:
            txt = urllib.request.urlopen(m["proxy"] + "/metrics", timeout=10).read().decode()
            for k in ("llamacpp:n_decode_total", "llamacpp:tokens_predicted_total", "llamacpp:prompt_tokens_total",
                      "llamacpp:requests_processing"):
                mm = re.search(rf"^{re.escape(k)} (\S+)", txt, re.M)
                total += float(mm.group(1)) if mm else 0
        except Exception:
            total += time.time()  # unreachable while loading: counts as activity
    return (tuple(sorted(m["model"] for m in run)), total)


def wait_downloads():
    while True:
        tail = open(f"{F}/logs/fetch-nov23.log").read()
        if re.search(r"^exit \d+", tail, re.M):
            log("downloads finished: " + tail.strip().splitlines()[-1])
            return "exit 0" in tail
        time.sleep(60)


def wait_idle():
    last, since = activity(), time.time()
    while time.time() - since < QUIET * 60:
        time.sleep(60)
        now = activity()
        if now != last:
            last, since = now, time.time()
    log(f"idle for {QUIET} min")


def run(cmd, timeout):
    log("$ " + " ".join(cmd))
    p = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
    for line in (p.stdout + p.stderr).strip().splitlines()[-25:]:
        log("  " + line)
    return p.returncode


def main():
    log("waiting for downloads")
    if not wait_downloads():
        log("a download failed; stopping (see logs/fetch-nov23.log)")
        return 1
    log("waiting for the user's OpenCode work to finish")
    wait_idle()
    run(["systemctl", "--user", "restart", "factory-agents"], 600)
    time.sleep(30)
    run([sys.executable, "-I", f"{F}/scripts/test_router.py", *NEW], 3600)
    run([sys.executable, "-I", f"{F}/scripts/review_eval.py", *NEW], 3 * 3600)
    for m in AGENTIC:
        run([sys.executable, "-I", f"{F}/scripts/agentic_eval.py", m], 2 * 3600)
    log("all done")


if __name__ == "__main__":
    sys.exit(main())
