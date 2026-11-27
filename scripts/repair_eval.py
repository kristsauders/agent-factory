#!/usr/bin/env python3
"""Repair test (harder replacement for review_eval.py): each model gets a module whose docstrings are the spec, with
9 planted bugs and several odd-looking but correct functions. It must return the whole corrected file. Hidden tests
(evals/<task>/hidden) then count which bugs it fixed (test_bugN_*) and which correct functions it broke (test_keep_*).

usage: repair_eval.py [--task repair-billing] model [model ...]
Results go to ~/factory/bench/repair-eval.jsonl; each model's file is kept in ~/factory/eval-archive/ (outside the
agents container, so later models cannot read earlier answers).
"""
import argparse, json, os, re, subprocess, sys, tempfile, time, urllib.request

F = os.path.expanduser("~/factory")
PY = f"{F}/venv/bin/python"
MAX_TOKENS = 32000

PROMPT = """You are fixing a module written by another engineer. Each function's docstring (and the module docstring)
is the specification. Some functions do not do what their docstring says; others are correct even if they look
unusual. Fix every bug, and do not change behaviour that already matches the docstrings. Keep every function's name
and signature (you may change a default value if that is part of a fix). Standard library only.
Your reply, thinking included, is cut off after {limit:,} tokens and anything cut off is lost, so keep your reasoning
well within that and leave room for the whole file.

Answer with the complete corrected file in a single ```python code block, and nothing after it.

=== {name} ===
{code}"""


def ask(model, prompt, timeout):
    body = {"model": model, "messages": [{"role": "user", "content": prompt}], "max_tokens": MAX_TOKENS}
    req = urllib.request.Request("http://127.0.0.1:9292/v1/chat/completions", json.dumps(body).encode(),
                                 {"Content-Type": "application/json"})
    t = time.time()
    r = json.load(urllib.request.urlopen(req, timeout=timeout))
    return r["choices"][0]["message"].get("content") or "", time.time() - t, r.get("usage", {})


def grade(task, code):
    with tempfile.TemporaryDirectory() as d:
        mod = [f for f in os.listdir(f"{F}/evals/{task}/template") if f.endswith(".py")][0]
        open(f"{d}/{mod}", "w").write(code)
        p = subprocess.run([PY, "-m", "pytest", "-q", "-rA", "-p", "no:cacheprovider", f"{F}/evals/{task}/hidden",
                            "--rootdir", d], cwd=d, env={**os.environ, "PYTHONPATH": d}, capture_output=True, text=True,
                           timeout=300)
    results = {}
    for status, test in re.findall(r"^(PASSED|FAILED|ERROR) \S*::(\S+)", p.stdout, re.M):
        results[test] = status == "PASSED"
    return results, p.stdout


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--task", default="repair-billing")
    ap.add_argument("--timeout", type=int, default=3600)
    ap.add_argument("models", nargs="+")
    a = ap.parse_args()
    tdir = f"{F}/evals/{a.task}/template"
    mod = [f for f in os.listdir(tdir) if f.endswith(".py")][0]
    prompt = PROMPT.format(limit=MAX_TOKENS, name=mod, code=open(f"{tdir}/{mod}").read())
    os.makedirs(f"{F}/eval-archive", exist_ok=True)
    for model in a.models:
        stamp = time.strftime("%Y%m%d-%H%M%S")
        try:
            text, secs, usage = ask(model, prompt, a.timeout)
        except Exception as e:  # noqa: BLE001
            text, secs, usage = "", 0, {"error": str(e)}
        blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, re.S)
        code = blocks[-1] if blocks else ""
        out = f"{F}/eval-archive/{a.task}-{model.replace(':', '_')}-{stamp}.py"
        open(out, "w").write(code)
        results, _ = grade(a.task, code) if code else ({}, "")
        bugs = {}
        for t, ok in results.items():
            if m := re.match(r"test_(bug\d+)_", t):
                bugs[m.group(1)] = bugs.get(m.group(1), True) and ok
        keep_total = sum(1 for t in results if t.startswith("test_keep"))
        keep_broken = sorted(t for t, ok in results.items() if t.startswith("test_keep") and not ok)
        fixed = sorted(k for k, ok in bugs.items() if ok)
        res = {"date": stamp, "task": a.task, "model": model, "secs": round(secs), "bugs_fixed": len(fixed),
               "bugs_total": len(bugs) or 9, "fixed": fixed, "keep_broken": keep_broken, "keep_total": keep_total,
               "tests_passed": sum(results.values()), "tests_total": len(results) or 29,
               "completion_tokens": usage.get("completion_tokens"), "file": out,
               "error": None if code else (usage.get("error") or "no python block in the answer")}
        open(f"{F}/bench/repair-eval.jsonl", "a").write(json.dumps(res) + "\n")
        print(f"{model:16} bugs {len(fixed)}/{res['bugs_total']}  broke {len(keep_broken)}/{keep_total} correct  "
              f"tests {res['tests_passed']}/{res['tests_total']}  {res['secs']}s  {usage.get('completion_tokens')} tok"
              + (f"  ERROR {res['error']}" if res["error"] else ""), flush=True)


if __name__ == "__main__":
    main()
