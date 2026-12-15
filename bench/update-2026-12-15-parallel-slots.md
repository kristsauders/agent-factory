# Strata parallel slots bench, 2026-12-15

Model: strata-qwen4 (Qwen4-35B-A3B UD-IQ4_XS, Strata q4-lite engine 0.1.77, DFlash2 drafter, RTX 3090).
Run config: copy of the production run config (log redirected), `strata serve --parallel N` on a test port, `--offline`.
Production engine was stopped for the test and reloaded through llama-swap afterwards (26.4 s, verified answering).
Speeds below are from the engine's own `done:` lines; TTFT from the test harness. Raw data: `parallel-slots-2026-12-15.json`, serve logs `parallel-slots-2026-12-15-arm{1,2}.log`, engine log `parallel-slots-2026-12-15-engine.log`.

## Arm 1: parallel 1 (baseline, current production setting)

- Server context_length: 262,144. Engine start 32 s. VRAM at ready: 21,636 MiB. Expert cache: 10,240 of 10,240 pairs (all experts, 16.25 GiB).
- Solo 512-token generations: **160.7 / 194.7 / 153.4 tok/s** (median ~161).
- Solo long prompt, 56,300 tokens: first token at 16.45 s (~3,400 t/s prefill), then 157.8 tok/s.
- 256K context serves fine; nothing in this arm uses more than one conversation at a time.

## Arm 2: parallel 2 (`--batch 2`)

The engine took all of it: 2 slot sessions (0.77 GiB VRAM each), 2 DFlash2 slot drafters (13 MiB each, sharing the solo drafter's pack), slot K/V 2.58 GiB pinned RAM each (43.8 GiB available). Expert cache dropped to **9,561 of 10,240 pairs (93.4%, 15.17 GiB)**. VRAM at ready: 23,386 MiB (~1.2 GiB headroom on the 3090). Engine start 102 s (vs 32 s). Server still reports context_length 262,144.

| test | result |
|---|---|
| two concurrent 512-token requests, round 1 | 95.1 + 92.7 tok/s, both started at TTFT 0.23-0.43 s |
| two concurrent 512-token requests, round 2 | 108.8 + 102.1 tok/s |
| two concurrent 21.6K-token prompts | both fit; the one decoding during the other's prompt read ran 29.9 tok/s; once the reader finished, the other ran 157.2 tok/s; pair wall ~14.9 s |
| solo request after the concurrent tests | 151.1 tok/s (solo path unaffected) |
| expert cache hit rate | 93-100% throughout |

Slot bookkeeping worked as documented: conversations hand into slots in 2-105 ms and back out in 9-68 ms, DFlash2 drafts were accepted in the batch windows (102-122% of proposals kept in the short tests).

## Reading

- **No solo cost.** One request alone runs the normal solo path; measured 151 tok/s right after the concurrent tests, inside the baseline range.
- **The win is latency, not throughput.** Two concurrent short requests each decode at ~95-110 tok/s (about 60% of solo each) but both start immediately instead of the second queuing behind the first answer. For the factory that means a scout/explore subagent on strata-qwen4 no longer waits for the main session's current reply to finish.
- **Two long prompts at once gain little.** Prompt reads go through one at a time and dominate the wall time (2x21.6K reads ≈ 12 s of the 14.9 s), so parallel 2 came out about even with serial there. It does not hurt either. A long prompt being read does slow the other conversation's decode (29.9 tok/s in the test) until the read finishes; that is the documented `STRATA_BATCH_DECODE_SHARE` behaviour.
- **Costs:** cold start roughly triples (32 s -> 102 s, slot sessions and batch graphs), ~1.2 GiB VRAM headroom left on the 3090, expert cache at 93.4% (hit rate stayed ~100% on these workloads; expert-miss-heavy workloads could feel it a little).
- Absolute solo speeds today (~155-195 tok/s) are below the Dec 10 note's 205-211 tok/s; that note used a different probe workload. Both arms here were measured back to back on identical conditions, so the A/B is the valid part.

## Recommendation

Enabling `"parallel": 2` on strata-qwen4 looks net-positive for the factory: no measured solo cost, subagents stop queueing behind the main session, context length preserved. The trade is a slower cold start and ~1.2 GiB less VRAM headroom. Worth trying in production; if the cold start bothers us, it only applies after an eviction.