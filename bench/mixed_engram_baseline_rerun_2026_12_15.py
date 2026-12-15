#!/usr/bin/env python3
"""Re-run the IQ4 baseline arm of the mixed-engram test, 2026-12-15.

The first run's IQ4 arm was invalid: it sent model:"test" to llama-swap (port
9292), which routes by model name and 404'd. The raw strata serve port ignores
the model field, so this run points at the production serve's raw port instead.
No engine restart: production stays loaded; we only wait for GPU idle (this
session's turn to end) and send the same suite. Merges into the existing results
JSON and regenerates the comparison markdown.
"""
import json
import sys
import time
from pathlib import Path

BENCH = Path.home() / "factory" / "bench"
sys.path.insert(0, str(BENCH))
import mixed_engram_test_2026_12_15 as m  # noqa: E402

LOG = BENCH / "mixed-engram-2026-12-15-rerun.log"
_lines = []


def log(msg):
    _lines.append(f"[{time.strftime('%H:%M:%S')}] {msg}")
    print(msg, flush=True)


def find_serve_port():
    """Raw port of the production strata serve (ignores llama-swap routing)."""
    for pid in m.pids_matching(r"strata\.py serve --profile.*strata-qwen4-35b-a3b-ud-iq4_xs"):
        try:
            argv = Path(f"/proc/{pid}/cmdline").read_bytes().decode().split("\0")
            if "--port" in argv:
                return int(argv[argv.index("--port") + 1])
        except Exception:
            pass
    return None


def main():
    log("waiting 20 s for this session's turn to end, then for GPU idle ...")
    time.sleep(20)
    idle = m.wait_gpu_idle()
    log(f"GPU idle: {idle} (gpu {m.gpu0()})")

    port = find_serve_port()
    if port is None:
        log("FAIL: could not find the production serve port; is strata-qwen4 loaded?")
        return 1
    log(f"production serve raw port: {port}")

    # sanity: production must be on the IQ4 PLE, not a leftover Q8 test
    facts = m.engine_facts(m.PROD_ENGINE_LOG)
    log(f"prod engine facts: ple={facts.get('ple_gguf')}, batch2={facts.get('has_batch_2')}, "
        f"expert_cache={facts.get('expert_cache')}")
    if facts.get("ple_gguf") and "Q6_K_XL" in str(facts.get("ple_gguf")):
        log("FAIL: production is on the Q8 PLE, not IQ4; aborting (would mislabel the arm)")
        return 1

    suite = m.run_suite(port, "arm IQ4 (rerun)", m.PROD_ENGINE_LOG)
    log(f"rerun: solo median {suite.get('solo_median')} tok/s, needle found {suite['needle_64k']['needle_found']}, "
        f"RSS {suite.get('engine_rss_mib')} MiB")

    data = json.loads(m.RESULTS.read_text())
    data["phases"]["arm_iq4_prod"] = suite
    data["phases"]["arm_iq4_prod"]["note"] = "rerun on raw serve port (first attempt 404'd at llama-swap)"
    m.RESULTS.write_text(json.dumps(data, indent=1))
    m._results = data
    m.MD.write_text(m.build_md())
    log(f"results merged and markdown regenerated: {m.RESULTS.name}, {m.MD.name}")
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
