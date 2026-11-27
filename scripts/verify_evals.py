#!/usr/bin/env python3
"""Check that an eval's hidden tests are fair: the reference solution (evals/<task>/ref) must pass all of them, and the
untouched starting code (evals/<task>/template) should fail most of them.

usage: verify_evals.py [task ...]      (default: every task that has a ref/ folder)
"""
import os, re, subprocess, sys

F = os.path.expanduser("~/factory")
PY = f"{F}/venv/bin/python"


def run(task, code_dir):
    p = subprocess.run([PY, "-m", "pytest", "-q", "-p", "no:cacheprovider", f"{F}/evals/{task}/hidden",
                        "--rootdir", code_dir], cwd=code_dir, env={**os.environ, "PYTHONPATH": code_dir},
                       capture_output=True, text=True, timeout=900)
    tail = (p.stdout.strip().splitlines() or [""])[-1]
    passed = int(m.group(1)) if (m := re.search(r"(\d+) passed", tail)) else 0
    failed = sum(int(x) for x in re.findall(r"(\d+) (?:failed|error)", tail))
    return passed, failed, p.stdout


def main():
    tasks = sys.argv[1:] or sorted(t for t in os.listdir(f"{F}/evals") if os.path.isdir(f"{F}/evals/{t}/ref"))
    ok = True
    for t in tasks:
        rp, rf, rout = run(t, f"{F}/evals/{t}/ref")
        tp, tf, _ = run(t, f"{F}/evals/{t}/template")
        good = rf == 0 and rp > 0
        ok &= good
        print(f"{t:12} ref {rp}/{rp + rf} {'OK' if good else 'FAIL'}   template {tp}/{tp + tf}")
        if not good:
            print(rout[-4000:])
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
