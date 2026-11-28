"""Quick speed check through llama-swap: the same ~7.5K-token prompt, 400 tokens written, per model.
usage: speed_probe.py model [model ...]   (appends to ~/factory/bench/speed-probe.jsonl)"""
import json, sys, time, glob, os, urllib.request
src = open(os.path.expanduser("~/llama.cpp/src/llama-vocab.cpp"), errors="ignore").read()[:24000]  # ~6-7K tokens
def run(model, prompt, n):
    body = {"model": model, "stream": True, "max_tokens": n, "temperature": 0, "stream_options": {"include_usage": True},
            "messages": [{"role": "user", "content": prompt}]}
    req = urllib.request.Request("http://127.0.0.1:9292/v1/chat/completions", json.dumps(body).encode(), {"Content-Type": "application/json"})
    t0 = time.time(); first = None; usage = None; chunks = 0
    with urllib.request.urlopen(req, timeout=3600) as r:
        for line in r:
            line = line.strip()
            if not line.startswith(b"data:") or line.endswith(b"[DONE]"): continue
            d = json.loads(line[5:])
            if d.get("usage"): usage = d["usage"]
            for c in d.get("choices", []):
                delta = c.get("delta", {})
                if delta.get("content") or delta.get("reasoning_content") or delta.get("reasoning"):
                    chunks += 1
                    if first is None: first = time.time()
    t1 = time.time()
    pt = (usage or {}).get("prompt_tokens", 0); ct = (usage or {}).get("completion_tokens", chunks)
    return pt, ct, first - t0, t1 - first
for m in sys.argv[1:]:
    t = time.time(); run(m, "Say hi.", 8); load = time.time() - t          # load the model, warm up
    pt, ct, ttft, gen = run(m, "Explain what this code does, file by file section:\n\n" + src, 400)
    row = {"model": m, "load_s": round(load, 1), "prompt_tokens": pt, "prompt_tps": round(pt / ttft, 1),
           "gen_tokens": ct, "gen_tps": round((ct - 1) / gen, 1), "date": time.strftime("%Y%m%d")}
    print(json.dumps(row), flush=True)
    open(os.path.expanduser("~/factory/bench/speed-probe.jsonl"), "a").write(json.dumps(row) + "\n")
