#!/usr/bin/env python3
"""Agentic coding test: each model gets the same small task in a fresh repo via OpenCode (agent `eval`, no subagents),
then hidden acceptance tests it never saw are run against its result.

usage: agentic_eval.py [--task ledger] [--timeout 3600] model [model ...]
Results are appended to ~/factory/bench/agentic-eval.jsonl; work dirs stay in ~/factory/repos/eval/ for inspection.
"""
import argparse, base64, json, os, re, shutil, subprocess, sys, time, urllib.request

F = os.path.expanduser("~/factory")
PY = f"{F}/venv/bin/python"
SERVER = "http://127.0.0.1:4096"


def secrets():
    env = {}
    for line in open(f"{F}/private/secrets.env"):
        if "=" in line and not line.startswith("#"):
            k, v = line.strip().split("=", 1)
            env[k] = v.strip().strip('"').strip("'")
    return env


def api(path, pw):
    req = urllib.request.Request(SERVER + path)
    req.add_header("Authorization", "Basic " + base64.b64encode(f"opencode:{pw}".encode()).decode())
    return json.load(urllib.request.urlopen(req, timeout=60))


def pytest_counts(args, cwd, env=None):
    p = subprocess.run([PY, "-m", "pytest", "-q", "-p", "no:cacheprovider", *args], cwd=cwd, env=env,
                       capture_output=True, text=True, timeout=600)
    tail = (p.stdout.strip().splitlines() or [""])[-1]
    passed = int(m.group(1)) if (m := re.search(r"(\d+) passed", tail)) else 0
    failed = sum(int(x) for x in re.findall(r"(\d+) (?:failed|error)", tail))
    return passed, failed, tail


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--task", default="ledger")
    ap.add_argument("--timeout", type=int, default=3600)
    ap.add_argument("--archive", action="store_true", help="move the work dir to ~/factory/eval-archive afterwards")
    ap.add_argument("models", nargs="+")
    a = ap.parse_args()
    task_dir = f"{F}/evals/{a.task}"
    prompt = open(f"{task_dir}/TASK.md").read()
    env = secrets()
    pw = env["OPENCODE_SERVER_PASSWORD"]
    for model in a.models:
        stamp = time.strftime("%Y%m%d-%H%M%S")
        work = f"{F}/repos/eval/{a.task}-{model.replace(':', '_')}-{stamp}"
        shutil.copytree(f"{task_dir}/template", work)
        for c in (["init", "-q", "-b", "main"], ["add", "-A"], ["-c", "user.name=eval", "-c", "user.email=eval@localhost",
                  "commit", "-q", "-m", "starting point"], ["checkout", "-q", "-b", "work"]):
            subprocess.run(["git", "-C", work, *c], check=True)
        cmd = [f"{F}/scripts/oc", "run", "--attach", SERVER, "--dir", work, "--agent", "eval",
               "-m", f"local/{model}", "--title", f"eval {a.task} {model}", prompt]
        t0 = time.time()
        try:
            p = subprocess.run(cmd, env={**os.environ, "OPENCODE_SERVER_PASSWORD": pw}, capture_output=True,
                               text=True, timeout=a.timeout)
            status = "ok" if p.returncode == 0 else f"exit {p.returncode}"
            out = p.stdout + p.stderr
        except subprocess.TimeoutExpired as e:
            status, out = "timeout", str(e.stdout or "")
        secs = round(time.time() - t0)
        # Stopping `oc run` does not stop the session on the server: without this it keeps running there and keeps
        # loading its model, evicting the next model under test (Nov 28: gptoss's and ornith122's sessions did).
        try:
            for s in api(f"/session?directory={work}", pw):
                if s.get("directory") == work:
                    req = urllib.request.Request(f"{SERVER}/session/{s['id']}/abort?directory={work}", method="POST")
                    req.add_header("Authorization", "Basic " + base64.b64encode(f"opencode:{pw}".encode()).decode())
                    urllib.request.urlopen(req, timeout=60).read()
        except Exception as e:  # noqa: BLE001
            print(f"warning: could not abort the session in {work}: {e}", file=sys.stderr)
        open(f"{work}.log", "w").write(out)
        # tokens and tool calls from the OpenCode session
        tokens = {"input": 0, "output": 0, "reasoning": 0, "cache_read": 0}
        calls = 0
        try:
            sess = [s for s in api(f"/session?directory={work}", pw) if s.get("directory") == work]
            sid = max(sess, key=lambda s: s["time"]["updated"])["id"]
            for m in api(f"/session/{sid}/message?directory={work}", pw):
                t = m["info"].get("tokens") or {}
                tokens["input"] += t.get("input", 0); tokens["output"] += t.get("output", 0)
                tokens["reasoning"] += t.get("reasoning", 0); tokens["cache_read"] += (t.get("cache") or {}).get("read", 0)
                calls += sum(1 for part in m.get("parts", []) if part.get("type") == "tool")
        except Exception as e:  # noqa: BLE001
            sid = f"? ({e})"
        vis = pytest_counts([], work)
        hid = pytest_counts([f"{task_dir}/hidden", "--rootdir", work], work, env={**os.environ, "PYTHONPATH": work})
        commits = subprocess.run(["git", "-C", work, "rev-list", "--count", "main..work"], capture_output=True,
                                 text=True).stdout.strip()
        dirty = bool(subprocess.run(["git", "-C", work, "status", "--porcelain"], capture_output=True, text=True).stdout.strip())
        hidden_total = hid[0] + hid[1]
        res = {"date": stamp, "task": a.task, "model": model, "status": status, "secs": secs,
               "hidden_passed": hid[0], "hidden_total": hidden_total, "own_tests": vis[2], "own_tests_passed": vis[0],
               "commits": int(commits or 0), "uncommitted_changes": dirty, "tool_calls": calls, "tokens": tokens,
               "session": sid, "work": work}
        os.makedirs(f"{F}/bench", exist_ok=True)
        if a.archive:  # move the finished work dir out of the agents' reach so later models cannot copy it
            os.makedirs(f"{F}/eval-archive", exist_ok=True)
            dest = f"{F}/eval-archive/{os.path.basename(work)}"
            shutil.move(work, dest)
            if os.path.exists(f"{work}.log"):
                shutil.move(f"{work}.log", f"{dest}.log")
            res["work"] = dest
        open(f"{F}/bench/agentic-eval.jsonl", "a").write(json.dumps(res) + "\n")
        print(f"{model:14} hidden {hid[0]}/{hidden_total}  own: {vis[2]}  {secs}s  calls {calls}  "
              f"out {tokens['output']} tok  commits {commits}  {status}", flush=True)


if __name__ == "__main__":
    main()
