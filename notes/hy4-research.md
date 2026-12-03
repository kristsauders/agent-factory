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
