#!/usr/bin/env python3
"""Parallel-slots benchmark for strata-qwen4, 2026-12-15.

Runs the production run config (copy, log redirected) on a test port with
--parallel 1, then --parallel 2, measuring solo speed, concurrent speed and
long-context behaviour. Detached on purpose: the host session's model
(strata-qwen4) is stopped during the run and reloaded through llama-swap at
the end, so nothing in this script may run inside a live session turn.

Phases: safety check -> wait GPU idle -> stop prod engine -> arm 1 (parallel 1)
-> arm 2 (parallel 2) -> reload prod via llama-swap -> write results.
"""
import json
import os
import random
import re
import signal
import statistics
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path

HOME = Path.home()
BENCH = HOME / "factory" / "bench"
TAG = "2026-12-15"
PROFILE_SRC = HOME / ".local/share/strata/install/strata-qwen4-35b-a3b-ud-iq4_xs.json"
PROFILE_COPY = Path("/tmp/opencode/psb-profile.json")
RESULTS = BENCH / f"parallel-slots-{TAG}.json"
MD = BENCH / f"update-2026-12-15-parallel-slots.md"
ARM1_LOG = BENCH / f"parallel-slots-{TAG}-arm1.log"
ARM2_LOG = BENCH / f"parallel-slots-{TAG}-arm2.log"
RUN_LOG = BENCH / f"parallel-slots-{TAG}-run.log"
ENGINE_LOG = Path("/tmp/opencode/psb-engine.log")
FILLER_DIR = Path("/tmp/opencode")
STRATA = str(HOME / ".local/bin/strata")
LLAMASWAP = "http://127.0.0.1:9292"
PORT1, PORT2 = 18099, 18098

WARMUP = "Say hello in one short sentence."
SHORT = [
    "Explain in detail how a mixture-of-experts language model routes tokens to experts during inference.",
    "Describe the tradeoffs of keeping a model's KV cache in video memory versus system memory for very long conversations.",
    "Write a short practical guide to benchmarking local LLM inference speed: what to measure, and how to avoid misleading numbers.",
]

POOL = """about above across after again against all almost along already also although always among another answer around because been before being below best better between both called came come could country course did different does each even every fact family find first found four from front gave get give going good great had hand have head help here high keep kind knew known last later least left let life light like line little long look made make many might more most move much must name never new next night none north nothing number only open order other over part people place point put question right said same seem seen several should show side since small some still such sure take than that their them then there these thing think third those though three through time together took toward under until upon used using very want water way week well went were what when where which while white whole why will with within without word work world would year yes yet you your""".split()

_test_procs = []
_results = {"date": "2026-12-15", "profile": str(PROFILE_SRC), "phases": {}}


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


def gpu0_used():
    return gpu0()[0]


def gpu0_util():
    return gpu0()[1]


def pids_matching(pat):
    rc, out, _ = sh(["pgrep", "-f", pat])
    return [int(x) for x in out.split()]


def kill_pids(pids, grace=20):
    pids = set(pids)
    for pid in pids:
        try:
            os.kill(pid, signal.SIGTERM)
        except ProcessLookupError:
            pass
        except PermissionError:
            log(f"no permission to kill {pid}")
    t0 = time.time()
    while time.time() - t0 < grace and pids:
        pids = {p for p in pids if Path(f"/proc/{p}").exists()}
        time.sleep(1)
    for pid in pids:
        try:
            os.kill(pid, signal.SIGKILL)
        except (ProcessLookupError, PermissionError):
            pass


def wait_gpu_freed(below_mib=2000, timeout=180):
    t0 = time.time()
    while time.time() - t0 < timeout:
        u = gpu0_used()
        if 0 <= u < below_mib:
            return True
        time.sleep(3)
    return False


def wait_host_idle(max_wait=150):
    t0 = time.time()
    quiet = 0
    while time.time() - t0 < max_wait:
        if 0 <= gpu0_util() <= 15:
            quiet += 1
            if quiet >= 3:
                return True
        else:
            quiet = 0
        time.sleep(3)
    return False


def make_profile_copy():
    src = json.loads(PROFILE_SRC.read_text())
    src["log"] = str(ENGINE_LOG)
    src["port"] = PORT1
    PROFILE_COPY.parent.mkdir(parents=True, exist_ok=True)
    PROFILE_COPY.write_text(json.dumps(src, indent=1))


def start_serve(port, parallel, logfile):
    cmd = [STRATA, "serve", "--profile", str(PROFILE_COPY), "--parallel", str(parallel),
           "--host", "127.0.0.1", "--port", str(port), "--shutdown-timeout", "10", "--offline"]
    f = open(logfile, "w")
    proc = subprocess.Popen(cmd, stdout=f, stderr=subprocess.STDOUT, start_new_session=True)
    _test_procs.append(proc)
    return proc, f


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


def wait_ready(port, timeout=300):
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


def fetch_ctx(port):
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/v1/models", timeout=5) as r:
            d = json.loads(r.read())
        m = (d.get("data") or [{}])[0]
        return m.get("context_length") or m.get("context_window")
    except Exception:
        return None


def chat(port, prompt, max_tokens, timeout=420):
    body = json.dumps({"model": "test",
                       "messages": [{"role": "user", "content": prompt}],
                       "max_tokens": max_tokens, "stream": True,
                       "stream_options": {"include_usage": True}}).encode()
    req = urllib.request.Request(f"http://127.0.0.1:{port}/v1/chat/completions", data=body,
                                 headers={"Content-Type": "application/json"})
    t_start = time.perf_counter()
    ttft = None
    n_chunks = 0
    usage_tokens = None
    usage_prompt = None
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
                    if d.get("content") or d.get("reasoning_content"):
                        n_chunks += 1
                        if ttft is None:
                            ttft = time.perf_counter() - t_start
    except urllib.error.HTTPError as e:
        try:
            err = f"HTTP {e.code}: {e.read()[:200]!r}"
        except Exception:
            err = f"HTTP {e.code}"
    except Exception as e:
        err = str(e)
    t_end = time.perf_counter()
    tokens = usage_tokens if usage_tokens else n_chunks
    return {"t_start": t_start, "t_end": t_end, "wall": round(t_end - t_start, 2),
            "ttft_s": round(ttft, 2) if ttft is not None else None,
            "tokens": tokens, "chunks": n_chunks, "prompt_tokens": usage_prompt,
            "decode_tok_s": round(tokens / ((t_end - t_start) - ttft), 1)
            if ttft is not None and (t_end - t_start) > ttft else None,
            "err": err}


def brief(r):
    return {k: r.get(k) for k in ("ttft_s", "tokens", "decode_tok_s", "wall", "prompt_tokens", "err")}


def run_concurrent(port, prompts, max_tokens):
    barrier = threading.Barrier(len(prompts))
    results = [None] * len(prompts)

    def worker(i, p):
        try:
            barrier.wait(timeout=30)
        except threading.BrokenBarrierError:
            pass
        results[i] = chat(port, p, max_tokens)

    ths = [threading.Thread(target=worker, args=(i, p)) for i, p in enumerate(prompts)]
    for t in ths:
        t.start()
    for t in ths:
        t.join(timeout=600)
    ok = [r for r in results if r and not r.get("err") and r.get("tokens")]
    total = sum(r["tokens"] for r in ok)
    span = (max(r["t_end"] for r in ok) - min(r["t_start"] for r in ok)) if ok else 0
    return {"per_request": results, "total_tokens": total,
            "aggregate_tok_s": round(total / span, 1) if span > 0 else None,
            "wall": round(span, 1)}


def make_filler(path, n_words, seed):
    rnd = random.Random(seed)
    parts = []
    for i in range(n_words):
        if i % 25 == 24:
            parts.append(str(rnd.randint(1000, 99999)))
        else:
            parts.append(rnd.choice(POOL))
    path.write_text(" ".join(parts))
    return path


def long_prompt(filler_path, q):
    return ("The following is a long reference text.\n\n" + filler_path.read_text()
            + "\n\nEnd of text.\n\n" + q)


def tail(path, n=25):
    try:
        return Path(path).read_text(errors="replace").splitlines()[-n:]
    except Exception:
        return []


def log_facts(path):
    try:
        text = Path(path).read_text(errors="replace")
    except Exception:
        return {}
    lines = text.splitlines()
    facts = {}
    m = re.findall(r"batch_slots=(\d+)", text)
    facts["batch_slots"] = m[-1] if m else None
    facts["engine_argv_has_batch"] = bool(re.search(r"--batch \d+", text))
    facts["slot_lines"] = [l.strip()[:200] for l in lines
                           if re.search(r"slot (sessions|drafters)|slot sessions take|dflash2.*slot", l)][-8:]
    facts["expert_cache"] = [l.strip()[:200] for l in lines if "expert cache" in l.lower()][-3:]
    facts["context"] = [l.strip()[:200] for l in lines
                        if re.search(r"max.context|context window|262144", l)][-4:]
    free = re.findall(r"([\d.]+)\s*GiB free", text)
    facts["gib_free_last"] = free[-1] if free else None
    return facts


def run_arm(parallel, port, logfile, fillers):
    out = {"port": port, "parallel": parallel, "ready": False}
    log(f"arm parallel={parallel}: starting engine on port {port} ...")
    proc, f = start_serve(port, parallel, logfile)
    t0 = time.time()
    out["ready"] = wait_ready(port)
    out["start_s"] = round(time.time() - t0, 1)
    out["gpu_used_mib_at_ready"] = gpu0_used()
    if not out["ready"]:
        out["log_tail"] = tail(logfile)
        log(f"arm parallel={parallel}: NOT READY, log tail saved")
        cleanup_proc(proc, f)
        wait_gpu_freed()
        return out
    try:
        out["server_context_length"] = fetch_ctx(port)
        out["warmup"] = brief(chat(port, WARMUP, 128))
        if parallel == 1:
            out["solo_512"] = [brief(chat(port, p, 512)) for p in SHORT]
            out["solo_64k"] = brief(chat(port, long_prompt(fillers["64k"],
                                    "In two short sentences, state what this text seems to be about."), 256))
        else:
            out["conc_short"] = []
            for _ in range(2):
                c = run_concurrent(port, [SHORT[0], SHORT[1]], 512)
                out["conc_short"].append({"per": [brief(r) for r in c["per_request"]],
                                          "aggregate_tok_s": c["aggregate_tok_s"], "wall_s": c["wall"]})
            c = run_concurrent(port, [long_prompt(fillers["24ka"],
                                                  "In two short sentences, state what this text seems to be about."),
                                      long_prompt(fillers["24kb"],
                                                  "In two short sentences, state what this text seems to be about.")],
                               256)
            out["conc_24k"] = {"per": [brief(r) for r in c["per_request"]],
                               "aggregate_tok_s": c["aggregate_tok_s"], "wall_s": c["wall"]}
            out["solo_after_concurrent"] = brief(chat(port, SHORT[2], 512))
        out["log_facts"] = log_facts(logfile)
        out["gpu_used_mib_end"] = gpu0_used()
    finally:
        log(f"arm parallel={parallel}: stopping engine ...")
        cleanup_proc(proc, f)
        wait_gpu_freed()
    return out


def reload_production():
    body = json.dumps({"model": "strata-qwen4",
                       "messages": [{"role": "user", "content": "Reply with the word OK."}],
                       "max_tokens": 8}).encode()
    req = urllib.request.Request(LLAMASWAP + "/v1/chat/completions", data=body,
                                 headers={"Content-Type": "application/json"})
    t0 = time.time()
    try:
        with urllib.request.urlopen(req, timeout=360) as r:
            d = json.loads(r.read())
        reply = ((d.get("choices") or [{}])[0].get("message") or {}).get("content", "")
        return {"ok": True, "load_and_answer_s": round(time.time() - t0, 1), "reply": reply.strip()[:40]}
    except Exception as e:
        return {"ok": False, "err": str(e), "s": round(time.time() - t0, 1)}


def med(vals):
    vals = [v for v in vals if v is not None]
    return round(statistics.median(vals), 1) if vals else None


def build_md():
    p = _results.get("phases", {})
    a1 = p.get("arm1", {})
    a2 = p.get("arm2", {})
    L = ["# Strata parallel slots bench, 2026-12-15", "",
         f"Model: strata-qwen4 (Qwen4-35B-A3B UD-IQ4_XS, Strata q4-lite engine, DFlash2 drafter).",
         f"Run config: copy of {PROFILE_SRC} (log redirected), `strata serve --parallel N`, port {PORT1}/{PORT2}, --offline.",
         f"Strata: {_results.get('strata_version', '?')}", ""]
    if _results.get("aborted"):
        L += [f"**ABORTED: {_results['aborted']}**", ""]
    pr = p.get("prod_stop", {})
    rl = _results.get("prod_reloaded", {})
    L += ["Production engine stopped for the test and reloaded at the end: "
          f"{'yes' if rl.get('ok') else 'NO / ' + str(rl.get('err', 'not attempted'))}"
          f" (reload took {rl.get('load_and_answer_s', '?')} s). GPU freed after stop: {pr.get('gpu_freed')}.", ""]

    def solo_table(r):
        if not r:
            return ["(no data)"]
        rows = [f"| warmup | {r.get('warmup', {}).get('decode_tok_s')} | {r.get('warmup', {}).get('tokens')} |"]
        for i, s in enumerate(r.get("solo_512", [])):
            rows.append(f"| solo {i+1} (512) | {s.get('ttft_s')} | {s.get('decode_tok_s')} | {s.get('tokens')} |")
        s64 = r.get("solo_64k", {})
        if s64:
            rows.append(f"| solo 64K prompt | {s64.get('ttft_s')} | {s64.get('decode_tok_s')} | {s64.get('tokens')} (prompt {s64.get('prompt_tokens')}) |")
        return rows

    L += ["## Arm 1: parallel 1 (baseline)", "",
          f"server context_length: {a1.get('server_context_length')}, engine start {a1.get('start_s')} s, "
          f"VRAM at ready {a1.get('gpu_used_mib_at_ready')} MiB", "",
          "| request | TTFT s | decode tok/s | tokens |", "|---|---|---|---|"]
    L += solo_table(a1)
    L += ["", "## Arm 2: parallel 2", "",
          f"server context_length: {a2.get('server_context_length')}, engine start {a2.get('start_s')} s, "
          f"VRAM at ready {a2.get('gpu_used_mib_at_ready')} MiB",
          f"log batch_slots: {a2.get('log_facts', {}).get('batch_slots')}, "
          f"--batch in argv: {a2.get('log_facts', {}).get('engine_argv_has_batch')}", ""]
    if a2.get("conc_short"):
        L += ["| concurrent pair (512 tok) | req A TTFT / tok/s | req B TTFT / tok/s | aggregate tok/s |",
              "|---|---|---|---|"]
        for i, c in enumerate(a2["conc_short"]):
            per = c.get("per", [])
            a = per[0] if len(per) > 0 else {}
            b = per[1] if len(per) > 1 else {}
            L.append(f"| round {i+1} | {a.get('ttft_s')} / {a.get('decode_tok_s')} | "
                     f"{b.get('ttft_s')} / {b.get('decode_tok_s')} | {c.get('aggregate_tok_s')} |")
        L.append("")
    cl = a2.get("conc_24k", {})
    if cl:
        per = cl.get("per", [])
        pa = per[0] if per else {}
        pb = per[1] if len(per) > 1 else {}
        L += [f"Concurrent 24K-prompt pair: aggregate {cl.get('aggregate_tok_s')} tok/s over {cl.get('wall_s')} s; "
              f"prompt tokens {pa.get('prompt_tokens')} / {pb.get('prompt_tokens')}; "
              f"TTFT {pa.get('ttft_s')} / {pb.get('ttft_s')} s; decode {pa.get('decode_tok_s')} / {pb.get('decode_tok_s')} tok/s.", ""]
    sa = a2.get("solo_after_concurrent")
    if sa:
        L += [f"Solo after concurrent (512): TTFT {sa.get('ttft_s')} s, {sa.get('decode_tok_s')} tok/s.", ""]
    lf = a2.get("log_facts", {})
    if lf.get("slot_lines"):
        L += ["Slot-related engine log lines (arm 2):", ""]
        L += [f"- {l}" for l in lf["slot_lines"]]
        L.append("")
    if lf.get("expert_cache"):
        L += ["Expert cache lines (arm 2):", ""]
        L += [f"- {l}" for l in lf["expert_cache"]]
        L.append("")
    L += [f"Total bench time: {_results.get('total_s', '?')} s. Raw data: {RESULTS.name}.", ""]
    return "\n".join(L)


def write_results():
    try:
        RESULTS.write_text(json.dumps(_results, indent=1))
        MD.write_text(build_md())
        log(f"results written: {RESULTS} and {MD}")
    except Exception as e:
        log(f"failed to write results: {e}")


def main():
    t_all = time.time()
    # 0) safety: LoopTroop idle
    rc, out, _ = sh(["bash", str(HOME / "factory/scripts/lt_api.sh"), "GET", "/api/tickets"], timeout=30)
    active = []
    try:
        d = json.loads(out)
        ts = d if isinstance(d, list) else d.get("tickets", d.get("data", []))
        active = [t for t in ts if str(t.get("status", "")).upper() in
                  ("RUNNING", "IN_PROGRESS", "PENDING", "QUEUED", "OPEN")]
    except Exception:
        pass
    if active:
        _results["aborted"] = f"{len(active)} LoopTroop tickets active"
        log("ABORT: " + _results["aborted"])
        return 2
    _results["strata_version"] = sh([STRATA, "--version"])[1].strip()
    make_profile_copy()

    # 1) wait for the host session's turn to finish
    log("waiting 20 s, then for GPU idle ...")
    time.sleep(20)
    idle = wait_host_idle()
    _results["phases"]["host_idle_wait"] = {"idle": idle, "gpu_util": gpu0_util(),
                                            "gpu_used_mib": gpu0_used()}
    if not idle:
        log("WARNING: GPU still busy after waiting; proceeding")

    # 2) stop the production engine
    serve_pids = pids_matching(r"strata serve --profile")
    log(f"stopping production serve pids {serve_pids} ...")
    kill_pids(serve_pids)
    time.sleep(3)
    eng_pids = pids_matching(r"Strata-data/packs/qwen4-35b-a3b-ud-iq4_xs")
    if eng_pids:
        log(f"killing leftover engine pids {eng_pids}")
        kill_pids(eng_pids)
    freed = wait_gpu_freed()
    _results["phases"]["prod_stop"] = {"serve_pids": serve_pids, "engine_pids": eng_pids,
                                       "gpu_freed": freed, "gpu_used_mib_after": gpu0_used()}
    if not freed:
        _results["aborted"] = "GPU not freed after production stop"
        log("ABORT: " + _results["aborted"])
        return 3
    time.sleep(5)

    # 3) fillers
    fillers = {
        "24ka": make_filler(FILLER_DIR / "psb-filler-24k-a.txt", 18000, 1),
        "24kb": make_filler(FILLER_DIR / "psb-filler-24k-b.txt", 18000, 2),
        "64k": make_filler(FILLER_DIR / "psb-filler-64k.txt", 47000, 3),
    }
    log("fillers built")

    # 4) arms
    _results["phases"]["arm1"] = run_arm(1, PORT1, ARM1_LOG, fillers)
    _results["phases"]["arm2"] = run_arm(2, PORT2, ARM2_LOG, fillers)

    _results["total_s"] = round(time.time() - t_all, 1)
    return 0


if __name__ == "__main__":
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
        if "prod_stop" in _results.get("phases", {}) and not _results.get("prod_reloaded"):
            log("reloading production model via llama-swap ...")
            _results["prod_reloaded"] = reload_production()
        _results["gpu_final_mib"] = gpu0_used()
        write_results()
    sys.exit(code)