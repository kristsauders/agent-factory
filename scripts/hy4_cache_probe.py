"""Multi-turn prompt-cache probe through llama-swap, OpenCode-style: each reply is sent back as plain text
(no reasoning), plus a tool turn, then a new user message. Prints time to first token and cached tokens per turn.
usage: hy4_cache_probe.py [model] [prompt_tokens]"""
import json, os, sys, time, glob, urllib.request
model = sys.argv[1] if len(sys.argv) > 1 else "strata-hy4"
want = int((int(sys.argv[2]) if len(sys.argv) > 2 else 8000) * 3.3)
src = ""
for p in sorted(glob.glob(os.path.expanduser("~/llama.cpp/common/*.cpp"))):
    src += f"\n// ===== {os.path.basename(p)}\n" + open(p, errors="ignore").read()
    if len(src) > want: break
tools = [{"type": "function", "function": {"name": "read_file", "description": "Read a file",
          "parameters": {"type": "object", "properties": {"path": {"type": "string"}}, "required": ["path"]}}}]
msgs = [{"role": "system", "content": "You are a code reviewer. Be brief."},
        {"role": "user", "content": "Here is some source:\n" + src[:want] + "\n\nIn one sentence, what is the first file for?"}]
def call(msgs):
    body = {"model": model, "messages": msgs, "tools": tools, "stream": True, "max_tokens": 1500,
            "stream_options": {"include_usage": True}}
    req = urllib.request.Request("http://127.0.0.1:9292/v1/chat/completions", json.dumps(body).encode(), {"Content-Type": "application/json"})
    t0 = time.time(); first = None; text = ""; usage = {}; rtoks = 0
    with urllib.request.urlopen(req, timeout=7200) as r:
        for line in r:
            line = line.strip()
            if not line.startswith(b"data:") or line.endswith(b"[DONE]"): continue
            d = json.loads(line[5:])
            if d.get("usage"): usage = d["usage"]
            for c in d.get("choices", []):
                dl = c.get("delta", {})
                if (dl.get("content") or dl.get("reasoning_content")) and first is None: first = time.time()
                text += dl.get("content") or ""
    return text, first - t0, time.time() - t0, usage
asks = ["Now name the longest function in that file, nothing else.", "Last: one risk you see in it, one line."]
for turn in range(3):
    text, ttft, total, u = call(msgs)
    cached = (u.get("prompt_tokens_details") or {}).get("cached_tokens")
    print(json.dumps({"turn": turn + 1, "prompt_tokens": u.get("prompt_tokens"), "cached": cached,
                      "completion_tokens": u.get("completion_tokens"), "ttft_s": round(ttft, 1), "total_s": round(total, 1),
                      "answer": text.strip()[:120]}), flush=True)
    if turn < 2:
        msgs += [{"role": "assistant", "content": text or "(no answer)"}, {"role": "user", "content": asks[turn]}]
