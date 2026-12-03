"""Long-context speed check through llama-swap: read a big prompt of real source, then write 400 tokens.
usage: speed_probe_long.py TOKENS model [model ...]   e.g. speed_probe_long.py 100000 strata-flashnext
Prompt = source files concatenated until about TOKENS tokens (3.3 chars/token estimate; the server's own
prompt_tokens count is what gets recorded). No prompt cache reuse: each model reads it once, cold.
Appends to ~/factory/bench/speed-probe-long.jsonl."""
import json, os, sys, time, glob, urllib.request

def build_prompt(tokens):
    want = int(tokens * 3.3)
    roots = [os.path.expanduser("~/llama.cpp/src"), os.path.expanduser("~/llama.cpp/common"),
             os.path.expanduser("~/llama.cpp/tools/server")]
    parts, size = [], 0
    for root in roots:
        for path in sorted(glob.glob(root + "/**/*.cpp", recursive=True) + glob.glob(root + "/**/*.h", recursive=True)):
            text = open(path, errors="ignore").read()
            parts.append(f"\n// ===== {os.path.relpath(path, os.path.expanduser('~'))}\n{text}")
            size += len(text)
            if size >= want:
                return "".join(parts)[:want]
    return "".join(parts)[:want]

def run(model, prompt, n):
    body = {"model": model, "stream": True, "max_tokens": n, "temperature": 0, "stream_options": {"include_usage": True},
            "messages": [{"role": "user", "content": prompt}]}
    req = urllib.request.Request("http://127.0.0.1:9292/v1/chat/completions", json.dumps(body).encode(),
                                 {"Content-Type": "application/json"})
    t0 = time.time(); first = None; usage = None; chunks = 0
    with urllib.request.urlopen(req, timeout=7200) as r:
        for line in r:
            line = line.strip()
            if not line.startswith(b"data:") or line.endswith(b"[DONE]"):
                continue
            d = json.loads(line[5:])
            if d.get("usage"):
                usage = d["usage"]
            for c in d.get("choices", []):
                delta = c.get("delta", {})
                if delta.get("content") or delta.get("reasoning_content") or delta.get("reasoning"):
                    chunks += 1
                    if first is None:
                        first = time.time()
    t1 = time.time()
    pt = (usage or {}).get("prompt_tokens", 0); ct = (usage or {}).get("completion_tokens", chunks)
    return pt, ct, first - t0, t1 - first

tokens = int(sys.argv[1])
prompt = "Summarise what each file below is for, one line per file, then name the three most complex functions.\n\n" + build_prompt(tokens)
for m in sys.argv[2:]:
    t = time.time(); run(m, "Say hi.", 8); load = time.time() - t
    pt, ct, ttft, gen = run(m, prompt, 400)
    row = {"model": m, "target_tokens": tokens, "load_s": round(load, 1), "prompt_tokens": pt,
           "prompt_tps": round(pt / ttft, 1), "ttft_s": round(ttft, 1), "gen_tokens": ct,
           "gen_tps": round((ct - 1) / gen, 1) if gen > 0 else None, "date": time.strftime("%Y%m%d %H:%M")}
    print(json.dumps(row), flush=True)
    open(os.path.expanduser("~/factory/bench/speed-probe-long.jsonl"), "a").write(json.dumps(row) + "\n")
