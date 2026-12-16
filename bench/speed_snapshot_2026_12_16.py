#!/usr/bin/env python3
"""Snapshot: is production strata-qwen4 still at its Dec 10 speed? 2026-12-16.

Runs the same speed_probe.py workload as the Dec 10 baselines (gen 183-230 t/s
in speed-probe.jsonl) against production via llama-swap, 3 runs, appended to
bench/speed-probe.jsonl. No restarts, no config changes, read-only apart from
the jsonl append. Waits for a GPU-idle gap so it does not contend with an
active chat; if no gap comes within 15 min it runs anyway and logs that.
"""
import json
import subprocess
import sys
import time
from pathlib import Path

BENCH = Path.home() / "factory" / "bench"
SCRIPTS = Path.home() / "factory" / "scripts"
sys.path.insert(0, str(BENCH))
import mixed_engram_test_2026_12_15 as m  # noqa: E402

LOG = BENCH / "speed-snapshot-2026-12-16.log"
JSONL = BENCH / "speed-probe.jsonl"
TODAY = time.strftime("%Y%m%d")
_lines = []


def log(msg):
    _lines.append(f"[{time.strftime('%H:%M:%S')}] {msg}")
    print(msg, flush=True)


def main():
    log("waiting 20 s for this session's turn to end, then for a GPU-idle gap ...")
    time.sleep(20)
    idle = m.wait_gpu_idle(max_wait=900)
    log(f"gpu idle gap: {idle} (gpu {m.gpu0()})")
    if not idle:
        log("no idle gap in 15 min; probing anyway, numbers may read low")

    before = JSONL.read_text().count("\n") if JSONL.exists() else 0
    for i in range(3):
        rc = subprocess.run(
            [sys.executable, str(SCRIPTS / "speed_probe.py"), "strata-qwen4"],
            capture_output=True, text=True, timeout=900)
        tail = (rc.stdout + rc.stderr).strip().splitlines()
        log(f"probe {i + 1}: rc={rc.returncode} {tail[-1] if tail else '(no output)'}")
        time.sleep(8)

    entries = [json.loads(l) for l in JSONL.read_text().splitlines() if l.strip()]
    fresh = entries[before:]
    gens = [e.get("gen_tps") for e in fresh if e.get("gen_tps")]
    log(f"fresh entries: {fresh}")
    if gens:
        s = sorted(gens)
        log(f"snapshot median gen {s[len(s) // 2]} t/s "
            f"(Dec 10 probe band: 183-191 warm, 229.8 on the DFlash2 cold-load run; "
            f"solo 512-tok decode measured 151.1 with parallel 2 vs 161 with parallel 1)")
    return 0


if __name__ == "__main__":
    code = 1
    try:
        code = main()
    except Exception as e:
        import traceback
        traceback.print_exc()
        log(f"ERROR: {e}")
    finally:
        LOG.write_text("\n".join(_lines) + "\n")
    sys.exit(code)