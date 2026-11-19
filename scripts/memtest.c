// Simple multi-threaded RAM stress test (user space, no root needed).
// usage: memtest <total GiB> <passes> [threads]
// Each thread fills its block with a pattern, reads it back, and counts mismatches. Patterns: all-zeros, all-ones,
// alternating bits, walking ones, address-in-address and a pseudo-random sequence (different seed each pass).
// Running all threads at once also stresses the memory controller at full bandwidth, which is what exposes unstable
// XMP settings.
#include <pthread.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>

typedef struct { uint64_t *mem; size_t n; int id; int passes; uint64_t errors; } job_t;

static uint64_t rng(uint64_t *s) { *s ^= *s << 13; *s ^= *s >> 7; *s ^= *s << 17; return *s; }

static uint64_t check(uint64_t *m, size_t n, int kind, uint64_t arg) {
    uint64_t err = 0, s = arg | 1;
    for (size_t i = 0; i < n; i++) {
        uint64_t v = kind == 0 ? arg : kind == 1 ? (uint64_t)(uintptr_t)&m[i] ^ arg : rng(&s);
        m[i] = v;
    }
    s = arg | 1;
    for (size_t i = 0; i < n; i++) {
        uint64_t v = kind == 0 ? arg : kind == 1 ? (uint64_t)(uintptr_t)&m[i] ^ arg : rng(&s);
        if (m[i] != v) err++;
    }
    return err;
}

static void *worker(void *p) {
    job_t *j = p;
    uint64_t fixed[] = {0, ~0ULL, 0x5555555555555555ULL, 0xAAAAAAAAAAAAAAAAULL, 0x0F0F0F0F0F0F0F0FULL};
    for (int pass = 0; pass < j->passes; pass++) {
        for (unsigned k = 0; k < sizeof fixed / sizeof *fixed; k++) j->errors += check(j->mem, j->n, 0, fixed[k]);
        for (int b = 0; b < 64; b += 8) j->errors += check(j->mem, j->n, 0, 1ULL << b);   // walking ones (sampled)
        j->errors += check(j->mem, j->n, 1, 0);                                             // address in address
        j->errors += check(j->mem, j->n, 1, ~0ULL);
        j->errors += check(j->mem, j->n, 2, 0x9E3779B97F4A7C15ULL * (pass + 1) + j->id);   // random
    }
    return NULL;
}

int main(int argc, char **argv) {
    if (argc < 3) { fprintf(stderr, "usage: memtest <GiB> <passes> [threads]\n"); return 2; }
    double gib = atof(argv[1]); int passes = atoi(argv[2]); int t = argc > 3 ? atoi(argv[3]) : 8;
    size_t per = (size_t)(gib * (1ULL << 30) / t) / sizeof(uint64_t);
    job_t *jobs = calloc(t, sizeof *jobs); pthread_t *th = calloc(t, sizeof *th);
    time_t t0 = time(NULL);
    for (int i = 0; i < t; i++) {
        jobs[i] = (job_t){ malloc(per * sizeof(uint64_t)), per, i, passes, 0 };
        if (!jobs[i].mem) { fprintf(stderr, "allocation failed\n"); return 2; }
        pthread_create(&th[i], NULL, worker, &jobs[i]);
    }
    uint64_t total = 0;
    for (int i = 0; i < t; i++) { pthread_join(th[i], NULL); total += jobs[i].errors; }
    printf("tested %.1f GiB x %d passes on %d threads in %ld s: %llu errors\n",
           gib, passes, t, (long)(time(NULL) - t0), (unsigned long long)total);
    return total ? 1 : 0;
}
