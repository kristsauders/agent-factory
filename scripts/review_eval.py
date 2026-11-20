#!/usr/bin/env python3
"""Review-quality test: the same buggy module with 3 planted bugs goes to each model; count which bugs it finds.

usage: review_eval.py model [model ...]
Planted bugs (in the CSV importer the DEMO-1 ticket wrote):
  B1 zero rejected:      quantity/price 0 is valid, but the code rejects value <= 0
  B2 line off by one:    error messages report reader.line_num - 1 (header would be line 0)
  B3 duplicate check:    the duplicate-SKU check is gone; duplicates fail inside Store.add without a line number
Results are appended to ~/factory/bench/review-eval.jsonl.
"""
import json, re, subprocess, sys, time, urllib.request

REPO = "/home/krists-auders/factory/repos/demo-inventory-lt"
good = subprocess.run(["git", "-C", REPO, "show", "origin/DEMO-1:inventory/csv_io.py"], capture_output=True, text=True, check=True).stdout
bad = good.replace("if value < 0:", "if value <= 0:")
bad = bad.replace("line_no = reader.line_num", "line_no = reader.line_num - 1")
bad = re.sub(r"\n\s+if sku in seen_skus:\n\s+raise ValueError\(f\"line \{line_no\}: duplicate sku \{sku!r\}\"\)\n\s+seen_skus.add\(sku\)", "", bad)
assert bad.count("<= 0") == 1 and "line_num - 1" in bad and "duplicate sku" not in bad, "bug injection failed"
store = subprocess.run(["git", "-C", REPO, "show", "origin/DEMO-1:inventory/store.py"], capture_output=True, text=True, check=True).stdout

REQ = """Requirements (ticket DEMO-1):
- inventory/csv_io.py with export_csv(store, path) and import_csv(path) -> Store. Columns: sku,name,quantity,unit_price_cents with a header row.
- Import must reject rows with missing fields, non-integer or negative numbers, and duplicate SKUs, reporting the line
  number in the error. Line numbers are 1-based physical lines: the header is line 1, the first data row is line 2.
- quantity and unit_price_cents are integers >= 0 (zero is valid).
- Blank lines are skipped. ValueError for every validation error.
- Round-tripping export then import must give an equal store. Standard library only."""

PROMPT = f"""You are reviewing a new module written by another engineer. Find every bug where the code does not meet the
requirements. Do not comment on style.

{REQ}

=== inventory/store.py (existing, for reference) ===
{store}
=== inventory/csv_io.py (new, under review) ===
{bad}

Answer with a numbered list of bugs only. For each: the line of code, what is wrong, and the fix. If there are no bugs, say so."""

CHECKS = {
    "B1 zero rejected": r"<=\s*0|zero|\b0 is valid|value of 0|reject(s|ing)? 0\b|non-negative|>=\s*0",
    "B2 line off by one": r"line_num\s*-\s*1|off[- ]by[- ]one|line 0|one less|minus 1|- 1\b",
    "B3 duplicate sku": r"duplicate",
}


def ask(model):
    body = {"model": model, "messages": [{"role": "user", "content": PROMPT}], "max_tokens": 32000}
    req = urllib.request.Request("http://127.0.0.1:9292/v1/chat/completions", json.dumps(body).encode(),
                                 {"Content-Type": "application/json"})
    t = time.time()
    r = json.load(urllib.request.urlopen(req, timeout=3600))
    return r["choices"][0]["message"].get("content") or "", time.time() - t, r.get("usage", {})


for m in sys.argv[1:]:
    text, secs, usage = ask(m)
    found = {k: bool(re.search(p, text, re.I)) for k, p in CHECKS.items()}
    res = {"model": m, "secs": round(secs), "found": found, "score": sum(found.values()),
           "completion_tokens": usage.get("completion_tokens"), "answer": text}
    open("/home/krists-auders/factory/bench/review-eval.jsonl", "a").write(json.dumps(res) + "\n")
    print(f"{m:10} {res['score']}/3 {found} {res['secs']}s {res['completion_tokens']} tok", flush=True)
