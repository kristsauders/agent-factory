#!/usr/bin/env python3
"""Check every model behind llama-swap: swap time, a tool call, and which models stay loaded together.

usage: test_router.py [model ...]     (default: all models from /v1/models)
"""
import json, sys, time, urllib.request

BASE = "http://127.0.0.1:9292"
TOOLS = [{"type": "function", "function": {
    "name": "read_file", "description": "Read a file from the repository",
    "parameters": {"type": "object", "properties": {"path": {"type": "string"}}, "required": ["path"]}}}]


def call(path, body=None, timeout=900):
    req = urllib.request.Request(BASE + path, json.dumps(body).encode() if body else None,
                                 {"Content-Type": "application/json"})
    return json.load(urllib.request.urlopen(req, timeout=timeout))


def running():
    try:
        return sorted(m.get("model", m.get("id", "?")) for m in call("/running").get("running", []))
    except Exception as e:
        return [f"? {e}"]


models = sys.argv[1:] or [m["id"] for m in call("/v1/models")["data"]]
ok = True
for m in models:
    t = time.time()
    r = call("/v1/chat/completions", {
        "model": m, "tools": TOOLS, "max_tokens": 2048,
        "messages": [{"role": "user", "content": "What does src/main.py contain? Use the tool to look."}]})
    dt = time.time() - t
    msg = r["choices"][0]["message"]
    tc = msg.get("tool_calls") or []
    good = bool(tc) and tc[0]["function"]["name"] == "read_file" and "main.py" in json.loads(tc[0]["function"]["arguments"]).get("path", "")
    ok &= good
    print(f"{m:14} {dt:6.1f}s  tool_call={'OK ' if good else 'NO '} "
          f"{(tc[0]['function']['arguments'] if tc else (msg.get('content') or '')[:80])!s:40}  "
          f"reasoning={len(msg.get('reasoning_content') or '')}ch  loaded={running()}", flush=True)
sys.exit(0 if ok else 1)
