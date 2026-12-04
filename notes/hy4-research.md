# Hy4-Flash: how others run it, and what to try later (2026-12-03)

Context: hy4 (Strata, SQ-64, 3090 + 44 GB RAM experts, 128K, DFly2, reasoning budget 20K) was dropped as the
final reviewer because whole-ticket reviews took hours. Our numbers: ~10.7 tok/s decode, ~529 tok/s prompt read (7.5K).
Machine: i7-9700K (8 cores, AVX2, no VNNI/AVX-512), 64 GB DDR4 (XMP off), 3090 capped at 200 W.

## What others get
- Stock strata-hy4 on one 3090 + 128 GB (Strata #7177): 10-11 tok/s decode, 294-418 tok/s cold prompt read.
  Same box with a private local build: 21-23 tok/s, 633-1085 cold. So we are at the stock number; the 2x is not public.
- RTX 5070 12 GB + i7-12700K + 64 GB (#6555): 20-23 tok/s. 2x 4090 + Threadripper: ~35 tok/s.
- llama.cpp (support merged ~Nov 25): 2x 3090 + 128 GB, Q3_K: 20-24 tok/s decode, but only 60-65 tok/s prompt read.
- OpenRouter (Tencent Cloud, full model, 1M ctx): ~$0.035/M input, ~$0.14/M output, cache reads ~$0.0015/M.

## Why our reviews were slow
1. **No prompt-cache reuse.** Our run config (`~/.local/share/strata/install/strata-hy4-flash-sq-64.json`) has
   `--session-reuse 1` only. On 0.1.67+ the rewind path that handles a re-rendered last assistant turn is gated
   behind `--conversation-cache-dir` (#6996, #6652). OpenCode re-sends the reply without the model's exact
   tokens/thinking, so the prompt diverges at the last turn and every tool call re-reads the whole context.
2. **Long thinking at ~11 tok/s.** A 20K reasoning budget is up to 30 min per turn. Long thinking can also
   loop forever (#6530, DFly2 then accepts the repeated text at ~80 tok/s).
3. **CPU-bound expert pass.** Prompt chunks stream the RAM expert set; a bigger `--chunk` cut prefill 37% for others (#7161).

## Things to try (cheapest first)
1. Add to the run config args: `--conversation-cache-dir ~/.local/share/strata/Strata-data/hy4-convcache
   --conversation-cache-gib 40 --conversation-cache-min-tokens 1024`. Reported: turn 2 of a 2K-prompt chat
   231 s -> 1 s (#6996); 8K prompt 11.6 s -> 0.45 s (#6527). Measure with a 3-turn agent probe (cached tokens).
2. `--chunk 4096` (or 8192): prefill -37% reported, decode unchanged (#7161).
3. Review-specific reasoning: `reasoning_effort: medium` or a 6-8K budget for reviewer turns instead of 20K;
   model-card sampling temp 0.9, top_p 1.0, top_k off (we use OpenCode defaults). Check catch rate on the backtest.
4. `HY4_DEC_PCIE_SHARE=0`: never slower, +15-17% when the CPU is busy (#6848).
5. When released: `STRATA_HY4_REPLY_REUSE=1` (PR #7637, open) keeps the model's own reply tokens, fixing the
   re-tokenization misses that remain after (1). Also watch #7635 (anchor the system prompt across conversations).
6. Hardware already on the upgrade list helps hy4 most: XMP (RAM bandwidth = CPU-expert speed), and more RAM
   (128 GB lets the full expert set + Engram stay resident).

## How to use it once faster
- Dedicated review-only tickets over small areas (a few hundred lines each), using the backtest harness
  (scratchpad revtest scripts; worth moving into factory/scripts) to measure time and catch rate per change.
- Or OpenRouter Hy4-Flash for end-of-ticket review: full precision (SQ-64 has mean KL 0.23 on reasoning prompts),
  1M context, fast. A ticket review is likely well under $0.50. Sends the diff to Tencent Cloud: the repo is private,
  so that is the user's call.

## Second RTX 3090: what it would change (estimate, 2026-12-03)
Board: ASUS PRIME Z390-P. Slot 1 is CPU x16 (the 3090, gen3 x16); slot 2 is chipset gen3 x4 (the 2070S runs x4 now).
A second 3090 would replace the 2070S (only two x16-size slots), so the helper model moves onto a 3090 and
the second card gets ~3.9 GB/s, a quarter of the first.

- **hy4:** experts now 11.7 GB VRAM / 44.3 GB RAM (79% on the CPU). With ~22 GB more VRAM: ~34 / ~22 GB (40% on
  the CPU). Decode is bound by the CPU expert pass, so roughly 1.6-1.9x (est. 17-20 tok/s, cf. RTX 5070 + 12700K at
  20-23, 2x 4090 at ~35). Cold prompt reading streams the RAM experts per chunk, so it gains too, but the x4 slot
  limits how much. ~22 GB of RAM is freed for the Engram table's page cache (fewer SSD reads). Strata supports
  `--gpus` / `--layer-split auto`; one open bug: conversation cache + 2-GPU layer split crashed on AMD (#6953).
- **Flash-Next (implementer):** ~43 GB of experts in RAM today; ~22 GB more in VRAM is a large cut of the CPU share,
  probably 1.3-1.6x decode and faster long-prompt reading. Needs Strata's Qwen engine to split across cards (check).
- **Workflow:** the bigger win may be keeping the reviewer resident: Flash-Next on card 0 (+RAM) and Strata Inkling
  (fits in 24 GB) on card 1, so per-bead reviews stop swapping models (load/unload per bead was the old complaint).
- **llama.cpp models** (coder/planner already split 3090 + 2070S): 16 GB more VRAM, fewer CPU layers, bigger contexts.
- Caveats: the x4 chipset slot; PSU (two 3090s at the 200 W cap plus the CPU: fine on ~850 W, check transients);
  case fit (3-slot cards). The planned LGA1700 DDR4 board would give x8/x8 and a faster CPU for the expert pass.

## Applied 2026-12-03 (user request) and probe result
- Run config (`~/.local/share/strata/install/strata-hy4-flash-sq-64.json`, copy in configs/strata/):
  `--conversation-cache-dir ~/.local/share/strata/Strata-data/hy4-convcache --conversation-cache-gib 40
  --conversation-cache-min-tokens 1024`. Prompt chunk was already 4096 (engine's plan at 128K): unchanged.
- llama-swap strata-hy4: env HY4_DEC_PCIE_SHARE=0; setParams reasoning_budget_tokens 8000 (was 20000),
  temperature 0.9, top_p 1.0 (model card; Strata already applied these when the client sent none).
  "medium" effort does not exist for hy4: Strata clamps every effort to no_think | high | max, so the budget is the lever.
- New subagent `reviewer-hy4` (hy4) for review-only tickets; `reviewer` stays Strata Inkling for per-bead reviews.
- XMP is now on (user).
- Probe (scripts/hy4_cache_probe.py, 3 turns, ~7K-token prompt, reply re-sent without thinking, tools declared):

| turn | prompt | cached | time to first token | decode |
|---|---|---|---|---|
| 1 (cold, right after load) | 6,999 | 0 | 70.9 s | ~20 tok/s |
| 2 | 7,064 | 6,999 | **1.4 s** | ~23 tok/s (1,500 tokens) |
| 3 | 7,580 | 7,064 | **4.9 s** | ~22.5 tok/s (1,038 tokens) |

  Cache reuse works. Decode about doubled vs the Nov 28 ~10.7 tok/s (XMP + HY4_DEC_PCIE_SHARE=0 + DFly2 on
  thinking text; not separated). The cold first read (~100 tok/s) is slower than the 529 tok/s probe of Nov 28,
  probably first-request warm-up after load; check on the review ticket.
- Draft review ticket N64P-13 "Code review: render layer (hy4 review test)" created, not started.

## Dec 3 result: N64P-13 render-layer review (first run with the cache fixes)
- One reviewer-hy4 call over src/render/ (~700 lines) + rom/main.c + 3 specs: **53 min**, versus 1-2 h per scoped
  call (N64P-3) and repeated 3 h timeouts (N64P-5) before. Verdict returned; 1 medium (real, test registry), 0 render
  findings, 1 borderline spec contradiction considered and dropped.
