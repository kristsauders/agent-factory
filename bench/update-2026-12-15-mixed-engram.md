# Mixed-engram test: IQ4_XS experts + Q8_0 PLE, 2026-12-15

Hypothesis: the engram table (20.5B params, per-layer token embeddings) is at IQ4 in
strata-qwen4; swapping only that table to Q8_0 should recover most of its quantization
error at no VRAM or speed cost, for +10 GB RAM. Same run config otherwise (parallel 2,
DFlash2, 256K ctx, kv-resident 32768). Identical prompts and filler in both arms.

Q8 PLE file: Qwen4-35B-A3B-UD-Q6_K_XL-00002-of-00002.gguf (21.8 GB), sha256 verified: True.

| test (Q8 arm / IQ4 prod) | TTFT s / tok/s / tokens | same |
|---|---|---|
| warmup 128 | 0.25 / 86.7 / 16 | 0.47 / 176.1 / 18 |
| solo 512 #1 | 0.2 / 106.7 / 512 | 0.14 / 164.6 / 512 |
| solo 512 #2 | 0.21 / 124.1 / 512 | 0.15 / 195.7 / 512 |
| solo 512 #3 | 0.23 / 119.4 / 512 | 0.18 / 143.6 / 512 |
| needle 64K (768 max tok) | 26.12 / 2260.7 / 42 | 18.44 / 1994.7 / 45 |

Solo median: Q8 arm 119.4 tok/s vs IQ4 prod 164.6 tok/s.

Needle (Z7K9-Q4M2) found: Q8 arm **True**, IQ4 prod **True**.
Prompt tokens: 56321 / 56321.

**Q8 arm:** context 262144, batch_slots True, expert cache [['9561', '15.17']], GPU 23576 MiB, engine RSS 40685 MiB, MemAvailable 23.5 GiB.

- strata: the PLE table (20.3 GiB) was not locked in RAM: this program may lock only 7.8 GiB (RLIMIT_MEMLOCK). It still works, with the table's pages faulted in but reclaimable; the 
- strata generate: --ple-io ram chosen by the residency policy (the table is 20.3 GiB, the expert arena still to fill 8.5 GiB and 50.1 GiB of RAM is available; STRATA_PLE_AUTO_RAM=0 
- strata generate: PLE table loaded (not locked) (--ple-io ram chosen by the residency policy) in 18.6 s
- strata generate: PLE on, table 160003584 rows of /home/krists-auders/factory/models/Qwen4-35B-A3B-GGUF/UD-Q6_K_XL/Qwen4-35B-A3B-UD-Q6_K_XL-00002-of-00002.gguf

**IQ4 prod:** context 262144, batch_slots True, expert cache [('9561', '15.17')], GPU 23578 MiB, engine RSS 40413 MiB, MemAvailable 23.0 GiB.

- strata: the PLE table (10.7 GiB) was not locked in RAM: this program may lock only 7.8 GiB (RLIMIT_MEMLOCK). It still works, with the table's pages faulted in but reclaimable; the 
- strata generate: --ple-io ram chosen by the residency policy (the table is 10.7 GiB, the expert arena still to fill 8.5 GiB and 51.0 GiB of RAM is available; STRATA_PLE_AUTO_RAM=0 
- strata generate: PLE table loaded (not locked) (--ple-io ram chosen by the residency policy) in 14.0 s
- strata generate: PLE on, table 160003584 rows of /home/krists-auders/factory/models/Qwen4-35B-A3B-GGUF/UD-IQ4_XS/Qwen4-35B-A3B-UD-IQ4_XS-00002-of-00002.gguf

Production reloaded through llama-swap: True (73.0 s). Raw data: mixed-engram-2026-12-15.json.

(The needle rows' decode tok/s are not meaningful: the answer is ~42 tokens so TTFT ~=
wall time. The meaningful needle numbers are TTFT and that it was found.)

## Verdict

The mix works but is not free, and on this box it is not worth adopting.

- Decode: 119.4 vs 164.6 tok/s median, 27.5% slower with the Q8 table.
- 64K prompt first token: 26.12 s vs 18.44 s, 41.6% slower.
- Everything else identical: expert cache 9561 pairs / 15.17 GiB, VRAM ~23.6 GiB, 256K
  context, parallel 2, needle found in both arms with the exact code.

Mechanism, from the engine log: the Q8 PLE table is 20.3 GiB and the IQ4 one is 10.7 GiB,
and the process may lock only 7.8 GiB (RLIMIT_MEMLOCK), so neither table is locked; both
run with reclaimable pages. The Q8 table is twice the size and reads twice the bytes per
lookup, so under the same limit it gets evicted and re-faulted far more, and each gather
moves twice the data. That is the whole slowdown. It is a memory-residency effect, not an
expert-cache or VRAM effect (those are identical).

Quality signal: none beyond the needle, which both arms pass. Earlier research puts the
expected gain from this kind of upgrade small anyway: Strata's own top-1 match is 97.05%
for IQ4_XS vs ~97.8-98.0% for Q5/Q6/Q8, and Unsloth's scores are flat (94.8-95.3%) across
the whole ladder. About 1% of headroom, most of it already captured at Q5.

The one lever that could change the math is raising RLIMIT_MEMLOCK so the 20.3 GiB table
stays resident and stops being re-faulted. Not recommended: it needs a systemd service
change plus a restart of the shared llama-swap service, it would pin ~20 GiB of RAM on a
62 GiB machine (only ~23 GiB is free now), and even locked the Q8 table reads twice the
bytes per lookup, so it would not be free.

Recommendation: keep IQ4_XS experts with the IQ4 engram. That stays the speed/quality
sweet spot on the 3090. If higher quality is still wanted, the coherent option is a full
UD-Q6_K_XL A/B test (Strata's near-lossless tier, Q8 engram bundled, partial expert cache)
rather than this mixed build, but the plateau says to expect little.
