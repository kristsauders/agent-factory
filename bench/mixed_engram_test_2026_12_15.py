#!/usr/bin/env python3
"""Mixed-engram test for strata-qwen4: IQ4_XS experts + Q8_0 PLE table, 2026-12-15.

Hypothesis: the engram (per-layer token embeddings, 20.5B params) sits at IQ4 in the
current model; swapping only that table to Q8_0 (RMSE 0.0053 vs BF16, per Unsloth)
should recover most of the engram's share of quantization error at zero VRAM cost and
no speed change, for +10 GB RAM.

Phases: download+verify the Q8 PLE file -> --plan check of a mixed run config ->
wait GPU idle -> stop prod -> arm Q8 (test port, mixed profile) -> suite ->
stop arm -> reload prod via llama-swap -> suite on prod (IQ4 baseline, same suite)
-> write results. Detached on purpose: this session's model is stopped mid-run.
"""
import hashlib
import json
import os
import re
import signal
import statistics
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

HOME = Path.home()
BENCH = HOME / "factory" / "bench"
TAG = "2026-12-15"
MODELS = HOME / "factory/models/Qwen4-35B-A3B-GGUF"
Q8_PLE = MODELS / "UD-Q6_K_XL/Qwen4-35B-A3B-UD-Q6_K_XL-00002-of-00002.gguf"
Q8_URL = "https://huggingface.co/unsloth/Qwen4-35B-A3B-GGUF/resolve/main/UD-Q6_K_XL/Qwen4-35B-A3B-UD-Q6_K_XL-00002-of-00002.gguf"
Q8_SHA = "537fac733dd303202d4d13e517fd27eb0726b4e6452a45ae6540fa5db067ba0e"
Q8_SIZE = 21760487616
PROD_CFG = HOME / ".local/share/strata/install/strata-qwen4-35b-a3b-ud-iq4_xs.json"
PROD_ENGINE_LOG = HOME / ".local/share/strata/install/strata-qwen4-35b-a3b-ud-iq4_xs.log"
MIX_CFG = Path("/tmp/opencode/mixed-profile.json")
MIX_SERVE_LOG = BENCH / f"mixed-engram-{TAG}-armQ8-serve.log"
MIX_ENGINE_LOG = Path("/tmp/opencode/mixed-engine.log")
FILLER = Path("/tmp/opencode/mixed-needle-64k.txt")
RESULTS = BENCH / f"mixed-engram-{TAG}.json"
MD = BENCH / f"update-2026-12-15-mixed-engram.md"
STRATA = str(HOME / ".local/bin/strata")
LLAMASWAP = "http://127.0.0.1:9292"
PORT = 18099
NEEDLE_CODE = "Z7K9-Q4M2"
NEEDLE_AT = 12000
NEEDLE_Q = "What is the access code for the archive? Reply with only the code."

sys.path.insert(0, str(BENCH))
from parallel_slots_bench_2026_12_15 import POOL, SHORT, WARMUP, chat, make_filler  # noqa: E402

_results = {"date": "2026-12-15", "hypothesis": "IQ4_XS experts + Q8_0 PLE table", "phases": {}}
_test_procs = []


def log(m):
    print(f"[{time.strftime('%H:%M:%S')}] {m}", flush=True)


def sh(cmd, timeout=60):
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
        return r.returncode, r.stdout, r.stderr
    except Exception as e:
        return -1, "", str(e)


def gpu0():
    rc, out, _ = sh(["nvidia-smi", "--query-gpu=memory.used,utilization.gpu",
                     "--format=csv,noheader,nounits", "-i", "0"])
    try:
        mem, util = out.strip().splitlines()[0].split(",")
        return int(mem), int(util)
    except Exception:
        return -1, -1


def pids_matching(pat):
    rc, out, _ = sh(["pgrep", "-f", pat])
    return [int(x) for x in out.split()]


def kill_pids(pids, grace=25):
    pids = set(pids)
    for pid in pids:
        try:
            os.kill(pid, signal.SIGTERM)
        except (ProcessLookupError, PermissionError):
            pass
    t0 = time.time()
    while time.time() - t0 < grace and pids:
        pids = {p for p in pids if Path(f"/proc/{p}").exists()}
        time.sleep(1)
    for pid in pids:
        try:
            os.kill(pid, signal.SIGKILL)
        except (ProcessLookupError, PermissionError):
            pass


def wait_gpu_idle(max_wait=150):
    t0 = time.time()
    quiet = 0
    while time.time() - t0 < max_wait:
        if 0 <= gpu0()[1] <= 15:
            quiet += 1
            if quiet >= 3:
                return True
        else:
            quiet = 0
        time.sleep(3)
    return False


def wait_gpu_freed(below_mib=2000, timeout=240):
    t0 = time.time()
    while time.time() - t0 < timeout:
        if 0 <= gpu0()[0] < below_mib:
            return True
        time.sleep(3)
    return False


def engine_rss_mib():
    """RSS of the qwen4 engine process (test or prod, same pack path), or None."""
    for pid in pids_matching(r"Strata-data/packs/qwen4-35b-a3b-ud-iq4_xs"):
        try:
            for line in Path(f"/proc/{pid}/status").read_text().splitlines():
                if line.startswith("VmRSS:"):
                    return int(line.split()[1]) // 1024
        except Exception:
            pass
    return None


def mem_available_gib():
    try:
        with open("/proc/meminfo") as f:
            for line in f:
                if line.startswith("MemAvailable:"):
                    return round(int(line.split()[1]) / 1048576, 1)
    except Exception:
        pass
    return None


def download_q8():
    if Q8_PLE.exists() and Q8_PLE.stat().st_size == Q8_SIZE:
        log("Q8 PLE file already present at full size")
    else:
        Q8_PLE.parent.mkdir(parents=True, exist_ok=True)
        log(f"downloading Q8 PLE table ({Q8_SIZE / 1e9:.1f} GB) ...")
        t0 = time.time()
        rc, out, err = sh(["curl", "-sS", "-L", "-C", "-", "-o", str(Q8_PLE), Q8_URL],
                          timeout=7200)
        if rc != 0:
            log(f"FAIL: curl exit {rc}: {err[-200:]}")
            return False
        log(f"download done in {time.time() - t0:.0f} s")
    if Q8_PLE.stat().st_size != Q8_SIZE:
        log(f"FAIL: size {Q8_PLE.stat().st_size} != {Q8_SIZE}")
        return False
    log("verifying sha256 (about a minute) ...")
    h = hashlib.sha256()
    with open(Q8_PLE, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 22), b""):
            h.update(chunk)
    ok = h.hexdigest() == Q8_SHA
    log(f"sha256 {'OK' if ok else 'MISMATCH: ' + h.hexdigest()}")
    return ok


def make_mixed_profile():
    cfg = json.loads(PROD_CFG.read_text())
    args = cfg["args"]
    i = args.index("--ple-gguf")
    old = args[i + 1]
    args[i + 1] = str(Q8_PLE)
    cfg["args"] = args
    cfg["port"] = PORT
    cfg["log"] = str(MIX_ENGINE_LOG)
    MIX_CFG.write_text(json.dumps(cfg, indent=1))
    log(f"mixed profile written: --ple-gguf {old} -> {Q8_PLE.name}")


def plan_check():
    rc, out, err = sh([STRATA, "serve", "--profile", str(MIX_CFG), "--plan", "--offline"], timeout=120)
    if rc != 0:
        log(f"FAIL: --plan rejected the mixed profile: {err[-300:] or out[-300:]}")
        return False
    try:
        argv = " ".join(json.loads(out)["plan"]["engine_argv"])
    except Exception as e:
        log(f"FAIL: cannot parse plan: {e}")
        return False
    has_q8 = str(Q8_PLE) in argv
    has_batch = "--batch 2" in argv
    log(f"plan check: Q8 PLE in argv: {has_q8}, --batch 2: {has_batch}")
    return has_q8


def build_filler():
    make_filler(FILLER, 47000, 3)  # identical to the Dec 15 bench filler
    words = FILLER.read_text().split()
    words.insert(NEEDLE_AT, f"IMPORTANT FACT FOR THE ARCHIVE: the access code is {NEEDLE_CODE}.")
    FILLER.write_text(" ".join(words))
    log(f"filler built: {len(words)} words, needle at {NEEDLE_AT}")


def needle_prompt():
    return ("The following is a long reference text.\n\n" + FILLER.read_text()
            + "\n\nEnd of text.\n\n" + NEEDLE_Q)


def chat_needle(port, prompt, max_tokens, timeout=600):
    """Like the bench chat(), but collects the answer content (for the needle check)."""
    body = json.dumps({"model": "test",
                       "messages": [{"role": "user", "content": prompt}],
                       "max_tokens": max_tokens, "stream": True,
                       "stream_options": {"include_usage": True}}).encode()
    req = urllib.request.Request(f"http://127.0.0.1:{port}/v1/chat/completions", data=body,
                                 headers={"Content-Type": "application/json"})
    t_start = time.perf_counter()
    ttft = None
    n_chunks = 0
    parts = []
    usage_tokens = usage_prompt = None
    err = None
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            for raw in r:
                line = raw.decode("utf-8", "replace").strip()
                if not line.startswith("data:"):
                    continue
                payload = line[5:].strip()
                if payload == "[DONE]":
                    break
                try:
                    obj = json.loads(payload)
                except Exception:
                    continue
                if obj.get("usage"):
                    usage_tokens = obj["usage"].get("completion_tokens")
                    usage_prompt = obj["usage"].get("prompt_tokens")
                for ch in obj.get("choices", []):
                    d = ch.get("delta") or {}
                    if d.get("content"):
                        parts.append(d["content"])
                        n_chunks += 1
                        if ttft is None:
                            ttft = time.perf_counter() - t_start
    except Exception as e:
        err = str(e)
    t_end = time.perf_counter()
    tokens = usage_tokens if usage_tokens else n_chunks
    return {"wall": round(t_end - t_start, 2),
            "ttft_s": round(ttft, 2) if ttft is not None else None,
            "tokens": tokens, "prompt_tokens": usage_prompt,
            "decode_tok_s": round(tokens / ((t_end - t_start) - ttft), 1)
            if ttft is not None and (t_end - t_start) > ttft else None,
            "answer": "".join(parts), "err": err}


def serve_port_of_packs():
    for pid in pids_matching(r"strata\.py serve --profile"):
        try:
            argv = Path(f"/proc/{pid}/cmdline").read_bytes().decode().split("\0")
        except Exception:
            continue
        if "--port" in argv:
            try:
                return int(argv[argv.index("--port") + 1])
            except Exception:
                pass
    return None


def engine_facts(logpath):
    try:
        text = Path(logpath).read_text(errors="replace")
    except Exception:
        return {}
    block = text[text.rfind("engine started"):] if "engine started" in text else text
    start_line = ""
    for l in block.splitlines():
        if "engine started" in l:
            start_line = l[:6000]
            break
    ple_m = re.search(r"--ple-gguf (\S+)", start_line)
    facts = {
        "has_batch_2": "--batch 2" in start_line,
        "ple_gguf": ple_m.group(1).split("/")[-1] if ple_m else None,
        "expert_cache": re.findall(r"expert cache (\d+) slots, ([\d.]+) GiB", block),
        "ple_lines": [l.strip()[:180] for l in block.splitlines()
                      if re.search(r"\bple\b|per_layer|engram", l, re.I)
                      and "engine started" not in l][-4:],
        "gib_free_last": (re.findall(r"([\d.]+)\s*GiB free", block) or [None])[-1],
    }
    return facts


def run_suite(port, label, logpath):
    out = {"port": port}
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/v1/models", timeout=5) as r:
            m = (json.loads(r.read()).get("data") or [{}])[0]
        out["context_length"] = m.get("context_length")
    except Exception as e:
        out["context_length"] = None
        out["models_err"] = str(e)
    out["warmup"] = {k: v for k, v in chat(port, WARMUP, 128).items()
                     if k in ("ttft_s", "tokens", "decode_tok_s", "wall", "err")}
    out["solo_512"] = [{k: v for k, v in chat(port, p, 512).items()
                        if k in ("ttft_s", "tokens", "decode_tok_s", "wall", "err")} for p in SHORT]
    nr = chat_needle(port, needle_prompt(), 768, timeout=600)
    ans = nr.pop("answer", "")
    out["needle_64k"] = {k: v for k, v in nr.items()
                         if k in ("ttft_s", "tokens", "decode_tok_s", "wall", "prompt_tokens", "err")}
    out["needle_64k"]["needle_found"] = bool(re.search(r"z7k9[-\s]?q4m2", ans, re.I))
    out["needle_64k"]["answer_excerpt"] = ans[:120]
    out["gpu_mib"] = gpu0()[0]
    out["engine_rss_mib"] = engine_rss_mib()
    out["mem_available_gib"] = mem_available_gib()
    out["facts"] = engine_facts(logpath)
    speeds = [s.get("decode_tok_s") for s in out["solo_512"] if s.get("decode_tok_s")]
    out["solo_median"] = round(statistics.median(speeds), 1) if speeds else None
    log(f"{label}: solo median {out['solo_median']} tok/s, needle found: {out['needle_64k']['needle_found']}")
    return out


def start_test_serve():
    cmd = [STRATA, "serve", "--profile", str(MIX_CFG), "--host", "127.0.0.1",
           "--port", str(PORT), "--shutdown-timeout", "10", "--offline"]
    f = open(MIX_SERVE_LOG, "w")
    proc = subprocess.Popen(cmd, stdout=f, stderr=subprocess.STDOUT, start_new_session=True)
    _test_procs.append(proc)
    return proc, f


def wait_ready(port, timeout=360):
    t0 = time.time()
    while time.time() - t0 < timeout:
        try:
            with urllib.request.urlopen(f"http://127.0.0.1:{port}/v1/models", timeout=3) as r:
                if r.status == 200:
                    return True
        except Exception:
            pass
        time.sleep(2)
    return False


def cleanup_proc(proc, f):
    try:
        os.killpg(proc.pid, signal.SIGTERM)
    except (ProcessLookupError, PermissionError):
        pass
    try:
        proc.wait(timeout=25)
    except subprocess.TimeoutExpired:
        try:
            os.killpg(proc.pid, signal.SIGKILL)
        except (ProcessLookupError, PermissionError):
            pass
    try:
        f.close()
    except Exception:
        pass
    if proc in _test_procs:
        _test_procs.remove(proc)


def reload_production():
    body = json.dumps({"model": "strata-qwen4",
                       "messages": [{"role": "user", "content": "Reply with the word OK."}],
                       "max_tokens": 8}).encode()
    req = urllib.request.Request(LLAMASWAP + "/v1/chat/completions", data=body,
                                 headers={"Content-Type": "application/json"})
    t0 = time.time()
    try:
        with urllib.request.urlopen(req, timeout=420) as r:
            json.loads(r.read())
        return {"ok": True, "s": round(time.time() - t0, 1)}
    except Exception as e:
        return {"ok": False, "err": str(e), "s": round(time.time() - t0, 1)}


def build_md():
    p = _results["phases"]
    q8 = p.get("arm_q8", {})
    iq = p.get("arm_iq4_prod", {})
    L = ["# Mixed-engram test: IQ4_XS experts + Q8_0 PLE, 2026-12-15", "",
         "Hypothesis: the engram table (20.5B params, per-layer token embeddings) is at IQ4 in",
         "strata-qwen4; swapping only that table to Q8_0 should recover most of its quantization",
         "error at no VRAM or speed cost, for +10 GB RAM. Same run config otherwise (parallel 2,",
         "DFlash2, 256K ctx, kv-resident 32768). Identical prompts and filler in both arms.", ""]
    if _results.get("aborted"):
        L += [f"**ABORTED: {_results['aborted']}**", ""]
    dl = p.get("download", {})
    L += [f"Q8 PLE file: {Q8_PLE.name} ({Q8_SIZE / 1e9:.1f} GB), sha256 verified: {dl.get('sha_ok')}.", ""]

    def row(name, key):
        a = q8.get(key) or {}
        b = iq.get(key) or {}
        return (f"| {name} | {a.get('ttft_s')} / {a.get('decode_tok_s')} / {a.get('tokens')} "
                f"| {b.get('ttft_s')} / {b.get('decode_tok_s')} / {b.get('tokens')} |")

    L += ["| test (Q8 arm / IQ4 prod) | TTFT s / tok/s / tokens | same |",
          "|---|---|---|",
          row("warmup 128", "warmup")]
    for i in range(3):
        a = (q8.get("solo_512") or [{}])[i]
        b = (iq.get("solo_512") or [{}])[i]
        L.append(f"| solo 512 #{i + 1} | {a.get('ttft_s')} / {a.get('decode_tok_s')} / {a.get('tokens')} "
                 f"| {b.get('ttft_s')} / {b.get('decode_tok_s')} / {b.get('tokens')} |")
    a = q8.get("needle_64k", {})
    b = iq.get("needle_64k", {})
    L += [row("needle 64K (768 max tok)", "needle_64k"), "",
          f"Solo median: Q8 arm {q8.get('solo_median')} tok/s vs IQ4 prod {iq.get('solo_median')} tok/s.", ""]
    L += [f"Needle ({NEEDLE_CODE}) found: Q8 arm **{a.get('needle_found')}**, IQ4 prod **{b.get('needle_found')}**.",
          f"Prompt tokens: {a.get('prompt_tokens')} / {b.get('prompt_tokens')}.", ""]
    for lbl, arm in (("Q8 arm", q8), ("IQ4 prod", iq)):
        f = arm.get("facts", {})
        L += [f"**{lbl}:** context {arm.get('context_length')}, batch_slots {f.get('has_batch_2')}, "
              f"expert cache {f.get('expert_cache')}, GPU {arm.get('gpu_mib')} MiB, "
              f"engine RSS {arm.get('engine_rss_mib')} MiB, MemAvailable {arm.get('mem_available_gib')} GiB.", ""]
        if f.get("ple_lines"):
            L += [f"- {l}" for l in f["ple_lines"]]
            L.append("")
    rl = p.get("prod_reload", {})
    L += [f"Production reloaded through llama-swap: {rl.get('ok')} ({rl.get('s')} s). "
          f"Raw data: {RESULTS.name}.", ""]
    return "\n".join(L)


def write_results():
    try:
        RESULTS.write_text(json.dumps(_results, indent=1))
        MD.write_text(build_md())
        log(f"results written: {RESULTS.name}, {MD.name}")
    except Exception as e:
        log(f"failed to write results: {e}")


def main():
    # 0) LoopTroop idle?
    rc, out, _ = sh(["bash", str(HOME / "factory/scripts/lt_api.sh"), "GET", "/api/tickets"], timeout=30)
    try:
        d = json.loads(out)
        ts = d if isinstance(d, list) else d.get("tickets", d.get("data", []))
        active = [t for t in ts if str(t.get("status", "")).upper() in
                  ("RUNNING", "IN_PROGRESS", "PENDING", "QUEUED", "OPEN")]
        if active:
            _results["aborted"] = f"{len(active)} LoopTroop tickets active"
            log("ABORT: " + _results["aborted"])
            return 2
    except Exception:
        pass

    # 1) download + verify
    t0 = time.time()
    sha_ok = download_q8()
    _results["phases"]["download"] = {"sha_ok": sha_ok, "s": round(time.time() - t0, 1)}
    if not sha_ok:
        _results["aborted"] = "Q8 PLE download/verify failed"
        return 4

    # 2) mixed profile + plan check (read-only, prod keeps running)
    make_mixed_profile()
    if not plan_check():
        _results["aborted"] = "mixed profile failed the --plan check"
        return 5

    # 3) filler
    build_filler()

    # 4) wait for this session's turn to end
    log("waiting 25 s, then for GPU idle ...")
    time.sleep(25)
    idle = wait_gpu_idle()
    _results["phases"]["gpu_idle_wait"] = {"idle": idle, "gpu": gpu0()}
    if not idle:
        log("WARNING: GPU busy after waiting; proceeding (test was approved)")

    # 5) stop production
    serve_pids = pids_matching(r"strata\.py serve --profile.*strata-qwen4-35b-a3b-ud-iq4_xs")
    log(f"stopping production serve {serve_pids} ...")
    kill_pids(serve_pids)
    time.sleep(4)
    eng = pids_matching(r"Strata-data/packs/qwen4-35b-a3b-ud-iq4_xs")
    if eng:
        log(f"killing leftover engine {eng}")
        kill_pids(eng)
    freed = wait_gpu_freed()
    _results["phases"]["prod_stop"] = {"serve_pids": serve_pids, "gpu_freed": freed, "gpu_mib": gpu0()[0]}
    if not freed:
        _results["aborted"] = "GPU not freed after production stop"
        return 3
    time.sleep(5)

    # 6) arm Q8: mixed profile on the test port
    log("starting mixed-profile serve on test port ...")
    proc, f = start_test_serve()
    ready = wait_ready(PORT)
    _results["phases"]["arm_q8_start"] = {"ready": ready}
    if not ready:
        tail = MIX_SERVE_LOG.read_text(errors="replace").splitlines()[-15:] if MIX_SERVE_LOG.exists() else []
        _results["phases"]["arm_q8"] = {"failed": True, "log_tail": tail}
        log("arm Q8 NOT READY; log tail saved")
    else:
        _results["phases"]["arm_q8"] = run_suite(PORT, "arm Q8", MIX_ENGINE_LOG)
    cleanup_proc(proc, f)
    wait_gpu_freed()

    # 7) reload production, then run the same suite against it (IQ4 baseline arm)
    rl = reload_production()
    _results["phases"]["prod_reload"] = rl
    log(f"production reload: {rl}")
    if rl.get("ok"):
        time.sleep(3)
        _results["phases"]["arm_iq4_prod"] = run_suite(9292, "arm IQ4 (prod)", PROD_ENGINE_LOG)

    _results["total_s"] = round(time.time() - _results.get("_t0", time.time()), 1)
    return 0


if __name__ == "__main__":
    _results["_t0"] = time.time()
    code = 1
    try:
        code = main()
    except Exception as e:
        import traceback
        traceback.print_exc()
        _results["error"] = str(e)
    finally:
        for proc in list(_test_procs):
            try:
                os.killpg(proc.pid, signal.SIGKILL)
            except Exception:
                pass
        if not _results.get("phases", {}).get("prod_reload", {}).get("ok"):
            log("production not confirmed reloaded; attempting reload ...")
            _results.setdefault("phases", {})["prod_reload"] = reload_production()
        write_results()
    sys.exit(code)
