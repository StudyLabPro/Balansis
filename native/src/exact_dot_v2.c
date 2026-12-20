/* Copyright (c) 2024-2026 Andrey Tikhonov (XTeam-Pro).
 * AGPL-3.0-only OR commercial license; see LICENSING.md. */
#include "exact_dot.h"
#include "exact_internal.h"
#include <stdint.h>
#include <string.h>

#if defined(__SIZEOF_INT128__)
/* Binned exact dot product (v2).
 *
 * A finite product x*y is mx*my * 2^(sh-2148) with 53-bit integer significands
 * mx, my and sh = (ex - [ex>0]) + (ey - [ey>0]) in [0, 4092]. The exact
 * 106-bit product mx*my is added to a 128-bit bin selected by (sh, sign).
 * Each of the two bin copies receives at most 2^21 products per block of 2^22
 * elements, so a bin stays below 2^21 * 2^106 = 2^127. After each block every
 * used bin is folded into the v1 long accumulator at offset sh and cleared;
 * the final value is rounded once by balansis_rounded_difference. Two copies
 * (even/odd elements) break store-to-load chains on repeated exponents.
 *
 * Both operands normal (the common case) take one predictable branch: the
 * bin index is ((ex + ey) << 1 | sign), i.e. sh + 2. Zero, subnormal and
 * nonfinite operands take the slow branch, which stores at the same sh + 2
 * offset, so the fold subtracts 2 uniformly.
 *
 * Bins live in thread-local storage and are all zero between calls (the fold
 * and the error path clear every bin in the used index range), so the kernel
 * is reentrant and safe to run without the GIL. Bin indices depend only on
 * the 11-bit exponent fields, never on lengths, so a concurrent writer can
 * change the result but cannot cause an out-of-bounds access. */
typedef unsigned __int128 v2_u128;

#define V2_COPIES 2u
#define V2_NIDX 8192u
#define V2_BLOCK ((size_t)1 << 22)
#define V2_ONE UINT64_C(0x3ff0000000000000)

_Static_assert(V2_BLOCK / V2_COPIES <= ((size_t)1 << 21),
               "bin bound 2^127 requires at most 2^21 products per bin");

static _Thread_local v2_u128 v2_bins[V2_COPIES][V2_NIDX];

/* The thread-local address is taken once per call through this opaque
 * accessor; otherwise a shared object may recompute it (__tls_get_addr) for
 * every element inside the hot loop. */
static __attribute__((noinline)) v2_u128 (*v2_scratch(void))[V2_NIDX]
{
    return v2_bins;
}

/* acc += v * 2^shift, v < 2^128, shift in [0, 4092]. */
static void v2_add128(uint32_t *acc, v2_u128 v, unsigned shift)
{
    unsigned index = shift / 32, offset = shift % 32;
    v2_u128 low = v << offset;
    uint32_t word[5] = {
        (uint32_t)low, (uint32_t)(low >> 32), (uint32_t)(low >> 64),
        (uint32_t)(low >> 96), offset ? (uint32_t)(v >> (128 - offset)) : 0};
    uint64_t carry = 0;
    for (unsigned j = 0; j < 5; ++j) {
        uint64_t term = (uint64_t)word[j] + acc[index] + carry;
        acc[index++] = (uint32_t)term;
        carry = term >> 32;
    }
    while (carry) {
        uint64_t term = (uint64_t)acc[index] + carry;
        acc[index++] = (uint32_t)term;
        carry = term >> 32;
    }
}

static inline __attribute__((always_inline)) void v2_put(
    v2_u128 *bins, uint64_t x, uint64_t y,
    unsigned *lo, unsigned *hi, unsigned *bad)
{
    unsigned ex = (unsigned)(x >> 52) & 2047u, ey = (unsigned)(y >> 52) & 2047u;
    uint64_t mx, my;
    unsigned idx;
    if (__builtin_expect(((ex - 1u) >= 2046u) | ((ey - 1u) >= 2046u), 0)) {
        if (ex == 2047u || ey == 2047u) {
            *bad = 1;
            return;
        }
        mx = (x & FRACTION_MASK) | ((uint64_t)(ex != 0) << 52);
        my = (y & FRACTION_MASK) | ((uint64_t)(ey != 0) << 52);
        if (!mx || !my) return;
        unsigned sh = ex + ey - (ex != 0) - (ey != 0);
        idx = ((sh + 2u) << 1) | (unsigned)((x ^ y) >> 63);
    } else {
        mx = (x & FRACTION_MASK) | (UINT64_C(1) << 52);
        my = (y & FRACTION_MASK) | (UINT64_C(1) << 52);
        idx = ((ex + ey) << 1) | (unsigned)((x ^ y) >> 63);
    }
    bins[idx] += (v2_u128)mx * my;
    *lo = idx < *lo ? idx : *lo;
    *hi = idx > *hi ? idx : *hi;
}

static void v2_fold(v2_u128 (*bins)[V2_NIDX], uint32_t *positive,
                    uint32_t *negative, unsigned lo, unsigned hi)
{
    for (unsigned idx = lo; idx <= hi; ++idx)
        for (unsigned c = 0; c < V2_COPIES; ++c) {
            v2_u128 v = bins[c][idx];
            if (v) {
                v2_add128((idx & 1) ? negative : positive, v, (idx >> 1) - 2u);
                bins[c][idx] = 0;
            }
        }
}

static inline __attribute__((always_inline)) enum balansis_sum_status v2_run(
    const unsigned char *a, const unsigned char *b, size_t n, int sum_only,
    double *result)
{
    uint32_t positive[LIMBS] = {0}, negative[LIMBS] = {0};
    v2_u128 (*bins)[V2_NIDX] = v2_scratch();
    size_t i = 0;
    while (i < n) {
        size_t end = n - i > V2_BLOCK ? i + V2_BLOCK : n;
        unsigned lo = V2_NIDX - 1, hi = 0, bad = 0;
        for (; i + 2 <= end; i += 2) {
            uint64_t x0, x1, y0 = V2_ONE, y1 = V2_ONE;
            memcpy(&x0, a + i * sizeof(double), sizeof(x0));
            memcpy(&x1, a + (i + 1) * sizeof(double), sizeof(x1));
            if (!sum_only) {
                memcpy(&y0, b + i * sizeof(double), sizeof(y0));
                memcpy(&y1, b + (i + 1) * sizeof(double), sizeof(y1));
            }
            v2_put(bins[0], x0, y0, &lo, &hi, &bad);
            v2_put(bins[1], x1, y1, &lo, &hi, &bad);
        }
        if (i < end) {
            uint64_t x0, y0 = V2_ONE;
            memcpy(&x0, a + i * sizeof(double), sizeof(x0));
            if (!sum_only) memcpy(&y0, b + i * sizeof(double), sizeof(y0));
            v2_put(bins[0], x0, y0, &lo, &hi, &bad);
            ++i;
        }
        if (bad) {
            for (unsigned c = 0; c < V2_COPIES; ++c)
                for (unsigned idx = lo; idx <= hi; ++idx) bins[c][idx] = 0;
            return BALANSIS_SUM_NONFINITE;
        }
        if (lo <= hi) v2_fold(bins, positive, negative, lo, hi);
    }
    return balansis_rounded_difference(positive, negative, result);
}

enum balansis_sum_status balansis_exact_dot(
    const void *left, const void *right, size_t n, double *result)
{
    return v2_run(left, right, n, 0, result);
}

enum balansis_sum_status balansis_exact_sum(
    const void *data, size_t n, double *result)
{
    return v2_run(data, NULL, n, 1, result);
}

const char *balansis_exact_kernel_name(void) { return "v2"; }

#else /* no 128-bit integers: the v1 reference kernels are primary */

enum balansis_sum_status balansis_exact_dot(
    const void *left, const void *right, size_t n, double *result)
{
    return balansis_exact_dot_v1(left, right, n, result);
}

enum balansis_sum_status balansis_exact_sum(
    const void *data, size_t n, double *result)
{
    return balansis_exact_sum_v1(data, n, result);
}

const char *balansis_exact_kernel_name(void) { return "v1"; }

#endif
