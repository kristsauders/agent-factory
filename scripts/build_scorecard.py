#!/usr/bin/env python3
"""Build the model scorecard from the raw benchmark files.

Reads bench/repair-eval.jsonl, bench/agentic-eval.jsonl (rows with "invalid" are skipped) and bench/speed-probe.jsonl,
keeps each model's best valid run per task (highest score, then fastest) and its latest speed check, and writes
bench/scorecard.csv (one row per model, uploaded to the scorecard artifact) and bench/SCORECARD.md.
usage: scripts/build_scorecard.py
"""
import csv, json, os, time

F = os.path.expanduser("~/factory")
B = f"{F}/bench"

# Sizes: total / active parameters in billions. Read from the GGUF headers (tensor shapes, expert counts) except
# where noted. "where": the weights fit in VRAM, or part of the experts sit in system RAM.
MODELS = {
    "ornith35":         dict(name="Ornith-1.5 35B-A3B", family="Qwen3.5 (Ornith)", total_b=35.5, active_b=3.5,
                             quant="Q6_K", engine="llama.cpp", where="GPU only"),
    "coder":            dict(name="Qwen3.8-27B", family="Qwen3.8", total_b=27.0, active_b=27.0,
                             quant="Q6_K", engine="llama.cpp", where="GPU only"),
    "bolt":             dict(name="Nemotron 3.5 Bolt 74B-A9B", family="NVIDIA Nemotron", total_b=74.0, active_b=9.0,
                             quant="2-bit (24 GB build)", engine="llama.cpp", where="GPU only"),
    "gptoss":           dict(name="gpt-oss-120b", family="OpenAI gpt-oss", total_b=116.8, active_b=5.7,
                             quant="MXFP4", engine="llama.cpp", where="GPU + RAM"),
    "ornith122":        dict(name="Ornith-1.5 122B", family="Qwen3.5 (Ornith)", total_b=124.6, active_b=10.0,
                             quant="UD-Q2_K_XL", engine="llama.cpp", where="GPU + RAM"),
    "strata-inkling":   dict(name="Inkling 2 Mini", family="Thinking Machines Inkling", total_b=26.1, active_b=3.4,
                             quant="SQ-20", engine="Strata", where="GPU only"),
    "strata-flashnext": dict(name="Qwen3.8-Flash-Next", family="Qwen3.8", total_b=125.7, active_b=7.3,
                             quant="IQ3_XXS", engine="Strata", where="GPU + RAM",
                             note="plus a 51B per-layer embedding table (looked up, not computed)"),
    "strata-hy4":       dict(name="Tencent Hy4-Flash", family="Tencent Hy4", total_b=155.5, active_b=12.0,
                             quant="SQ-64", engine="Strata", where="GPU + RAM + SSD",
                             note="sizes from Tencent's model card; plus a 64B Engram table read from the SSD"),
}
TASKS = {"repair": 9, "sheet": 102, "depsolve": 136}


def rows(name):
    p = f"{B}/{name}"
    return [json.loads(l) for l in open(p) if l.strip()] if os.path.exists(p) else []


def best(runs, score):
    return max(runs, key=lambda r: (score(r), -r["secs"])) if runs else None


def main():
    repair = [r for r in rows("repair-eval.jsonl") if not r.get("invalid")]
    agentic = [r for r in rows("agentic-eval.jsonl") if not r.get("invalid")]
    speed = {}
    for r in rows("speed-probe.jsonl"):
        speed[r["model"]] = r  # latest wins
    out = []
    for m, info in MODELS.items():
        row = {"model": m, **{k: info.get(k, "") for k in ("name", "family", "total_b", "active_b", "quant", "engine",
                                                         "where", "note")}}
        s = speed.get(m)
        row["write_tps"] = s["gen_tps"] if s else ""
        row["read_tps"] = s["prompt_tps"] if s else ""
        r = best([x for x in repair if x["model"] == m], lambda x: (x["tests_passed"], x["bugs_fixed"]))
        row["repair_fixed"] = r["bugs_fixed"] if r else ""
        row["repair_broke"] = len(r["keep_broken"]) if r else ""
        row["repair_pct"] = round(100 * r["tests_passed"] / r["tests_total"], 1) if r else ""
        row["repair_min"] = round(r["secs"] / 60, 1) if r else ""
        row["repair_tokens"] = r["completion_tokens"] if r else ""
        pcts, mins = ([row["repair_pct"]], [row["repair_min"]]) if r else ([], [])
        for t in ("sheet", "depsolve"):
            a = best([x for x in agentic if x["model"] == m and x["task"] == t], lambda x: x["hidden_passed"])
            row[f"{t}_passed"] = a["hidden_passed"] if a else ""
            row[f"{t}_pct"] = round(100 * a["hidden_passed"] / TASKS[t], 1) if a else ""
            row[f"{t}_min"] = round(a["secs"] / 60, 1) if a else ""
            row[f"{t}_tokens"] = a["tokens"]["output"] if a else ""
            row[f"{t}_status"] = ("finished" if a["status"] == "ok" else a["status"]) if a else "to do"
            if a:
                pcts.append(row[f"{t}_pct"]); mins.append(row[f"{t}_min"])
        row["tasks_done"] = len(pcts)
        row["quality_pct"] = round(sum(pcts) / len(pcts), 1) if pcts else ""
        row["total_min"] = round(sum(mins), 1) if mins else ""
        out.append(row)
    cols = list(out[0])
    with open(f"{B}/scorecard.csv", "w", newline="") as f:
        w = csv.DictWriter(f, cols); w.writeheader(); w.writerows(out)

    def cell(v, fmt="{}"):
        return "—" if v == "" else fmt.format(v)
    md = [f"# Model scorecard (built {time.strftime('%Y-%m-%d %H:%M')})", "",
          "Best valid run per model and task (highest score, then fastest). Generated by `scripts/build_scorecard.py`",
          "from `bench/*.jsonl`; the same rows are in `bench/scorecard.csv` and the scorecard artifact.", "",
          "Speed: `scripts/speed_probe.py` (~7.5K-token prompt, 400 tokens written), RAM at DDR4-3200.",
          "Quality: average of the task scores the model has done (repair = share of its 29 tests passing, so a",
          "broken function counts against it). Times are wall-clock minutes, thinking included.", "",
          "| Model | Size (total / active) | Runs on | Writes tok/s | Reads tok/s | Repair (9 bugs) | Sheet (102) | Depsolve (136) | Quality | Total time |",
          "| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |"]
    for r in sorted(out, key=lambda r: -(r["quality_pct"] or 0)):
        rep = "—" if r["repair_fixed"] == "" else f"{r['repair_fixed']}/9" + (f", broke {r['repair_broke']}" if r["repair_broke"] else "") + f" · {r['repair_min']} min"
        sh = "—" if r["sheet_passed"] == "" else f"{r['sheet_passed']} · {r['sheet_min']} min" + ("" if r["sheet_status"] == "finished" else f" ({r['sheet_status']})")
        dp = "—" if r["depsolve_passed"] == "" else f"{r['depsolve_passed']} · {r['depsolve_min']} min" + ("" if r["depsolve_status"] == "finished" else f" ({r['depsolve_status']})")
        md.append(f"| {r['model']} ({r['name']}) | {r['total_b']}B / {r['active_b']}B | {r['where']} | {cell(r['write_tps'])} | "
                  f"{cell(r['read_tps'])} | {rep} | {sh} | {dp} | {cell(r['quality_pct'], '{}%')} ({r['tasks_done']}/3 tasks) | {cell(r['total_min'], '{} min')} |")
    notes = [f"- {r['model']}: {r['note']}." for r in out if r["note"]]
    md += ["", "Size notes:", *notes, ""]
    open(f"{B}/SCORECARD.md", "w").write("\n".join(md))
    print(f"wrote {B}/scorecard.csv and {B}/SCORECARD.md ({len(out)} models)")


if __name__ == "__main__":
    main()
