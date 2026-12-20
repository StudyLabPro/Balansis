/* Copyright (c) 2024-2026 Andrey Tikhonov (XTeam-Pro).
 * AGPL-3.0-only OR commercial license; see LICENSING.md.
 *
 * Differential test of the primary exact kernels against the v1 reference:
 * bitwise-equal result and equal status for every case. Families:
 *   A full range (zero, subnormal, inf, nan, overflow), B cancellation,
 *   C products in the subnormal range, D near-midpoint constructions,
 *   E products beyond binary64 range that cancel, F long repeated-exponent
 *   runs, G sums. Usage: test_exact_dot_v2 [cases] [seed]. */
#include "exact_dot.h"
#include <assert.h>
#include <float.h>
#include <math.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

static uint64_t state;
static uint64_t rnd64(void)
{
    uint64_t z = (state += UINT64_C(0x9E3779B97F4A7C15));
    z = (z ^ (z >> 30)) * UINT64_C(0xBF58476D1CE4E5B9);
    z = (z ^ (z >> 27)) * UINT64_C(0x94D049BB133111EB);
    return z ^ (z >> 31);
}
static double mk(uint64_t sign, uint64_t ex, uint64_t frac)
{
    uint64_t bits = ((sign & 1) << 63) | ((ex & 2047) << 52) |
                    (frac & UINT64_C(0x000fffffffffffff));
    double d;
    memcpy(&d, &bits, sizeof(d));
    return d;
}
static double rnd_full(void)
{
    uint64_t r = rnd64(), k = rnd64() % 64;
    if (k == 0) return 0.0;
    if (k == 1) return -0.0;
    if (k < 6) return mk(r >> 63, 0, r);
    if (k == 6) return mk(r >> 63, 2047, (r & 1) ? 0 : (r | 1));
    return mk(r >> 63, rnd64() % 2047, r);
}
static int same(double a, double b) { return !memcmp(&a, &b, sizeof(a)); }

static long mismatches;
static void check_dot(const double *x, const double *y, size_t n)
{
    double r1 = 0, r2 = 0;
    int s1 = balansis_exact_dot_v1(x, y, n, &r1);
    int s2 = balansis_exact_dot(x, y, n, &r2);
    if (s1 != s2 || (s1 == BALANSIS_SUM_OK && !same(r1, r2))) {
        if (mismatches < 5)
            fprintf(stderr, "dot mismatch n=%zu v1=%d %a primary=%d %a\n",
                    n, s1, r1, s2, r2);
        ++mismatches;
    }
}
static void check_sum(const double *x, size_t n)
{
    double r1 = 0, r2 = 0;
    int s1 = balansis_exact_sum_v1(x, n, &r1);
    int s2 = balansis_exact_sum(x, n, &r2);
    if (s1 != s2 || (s1 == BALANSIS_SUM_OK && !same(r1, r2))) {
        if (mismatches < 5)
            fprintf(stderr, "sum mismatch n=%zu v1=%d %a primary=%d %a\n",
                    n, s1, r1, s2, r2);
        ++mismatches;
    }
}

static void fixed_cases(void)
{
    double r;
    assert(balansis_exact_dot(NULL, NULL, 0, &r) == BALANSIS_SUM_OK);
    assert(r == 0 && !signbit(r));
    assert(balansis_exact_sum(NULL, 0, &r) == BALANSIS_SUM_OK);
    assert(r == 0 && !signbit(r));
    double a[] = {-0.0, -0.0}, b[] = {1.0, -1.0};
    assert(balansis_exact_dot(a, b, 2, &r) == BALANSIS_SUM_OK && !signbit(r));
    assert(balansis_exact_sum(a, 2, &r) == BALANSIS_SUM_OK && !signbit(r));
    /* 1 + 2^-53 ties to even (1.0); 1 + 2^-53 + 2^-1074 rounds up. */
    double t[] = {1.0, 0x1p-53, 0x1p-1074};
    assert(balansis_exact_sum(t, 2, &r) == BALANSIS_SUM_OK && r == 1.0);
    assert(balansis_exact_sum(t, 3, &r) == BALANSIS_SUM_OK &&
           r == nextafter(1.0, 2.0));
    double big[] = {DBL_MAX, DBL_MAX, -DBL_MAX};
    assert(balansis_exact_sum(big, 3, &r) == BALANSIS_SUM_OK && r == DBL_MAX);
    assert(balansis_exact_sum(big, 2, &r) == BALANSIS_SUM_OVERFLOW);
    double nan_after[] = {1.0, 2.0, 3.0, NAN};
    assert(balansis_exact_sum(nan_after, 4, &r) == BALANSIS_SUM_NONFINITE);
    /* The error path must leave the scratch bins clean for the next call. */
    double ones[] = {1.0, 2.0, 3.0};
    assert(balansis_exact_sum(ones, 3, &r) == BALANSIS_SUM_OK && r == 6.0);
}

static void long_cases(void)
{
    /* Max significands, one exponent: every product lands in one bin per
     * copy; crosses the 2^22-element fold boundary. */
    size_t n = ((size_t)1 << 22) + 3;
    double *x = malloc(n * sizeof(double)), *y = malloc(n * sizeof(double));
    assert(x && y);
    for (size_t i = 0; i < n; ++i) {
        x[i] = mk(0, 1500, ~UINT64_C(0));
        y[i] = mk(i % 3 == 0, 1500, ~UINT64_C(0));
    }
    check_dot(x, y, n);
    check_sum(x, n);
    for (size_t i = 0; i < n; ++i) y[i] = mk(0, 1500, ~UINT64_C(0));
    check_dot(x, y, n);
    for (size_t i = 0; i < n; ++i) x[i] = mk(0, 1600, ~UINT64_C(0));
    check_dot(x, y, n); /* every product overflows; so does the sum */
    double r;
    assert(balansis_exact_dot(x, y, n, &r) == BALANSIS_SUM_OVERFLOW);
    /* Unaligned storage. */
    unsigned char *ux = malloc(4096 * sizeof(double) + 1);
    unsigned char *uy = malloc(4096 * sizeof(double) + 1);
    assert(ux && uy);
    for (size_t i = 0; i < 4096; ++i) {
        double p = mk(rnd64() & 1, 900 + rnd64() % 300, rnd64());
        double q = mk(rnd64() & 1, 900 + rnd64() % 300, rnd64());
        memcpy(ux + 1 + i * sizeof(double), &p, sizeof(p));
        memcpy(uy + 1 + i * sizeof(double), &q, sizeof(q));
    }
    double r1, r2;
    assert(balansis_exact_dot_v1(ux + 1, uy + 1, 4096, &r1) ==
           balansis_exact_dot(ux + 1, uy + 1, 4096, &r2));
    assert(same(r1, r2));
    free(x); free(y); free(ux); free(uy);
}

int main(int argc, char **argv)
{
    long cases = argc > 1 ? atol(argv[1]) : 70000;
    state = argc > 2 ? (uint64_t)atoll(argv[2]) : 907;
    fixed_cases();
    long_cases();
    double x[64], y[64];
    long per_family[7] = {0};
    for (long c = 0; c < cases; ++c) {
        int fam = (int)(c % 7);
        size_t n = 1 + rnd64() % 32;
        if (fam == 0) {
            for (size_t i = 0; i < n; ++i) { x[i] = rnd_full(); y[i] = rnd_full(); }
        } else if (fam == 1) {
            size_t h = (n + 1) / 2;
            int base = (int)(rnd64() % 200) - 100;
            for (size_t i = 0; i < h; ++i) {
                x[i] = mk(rnd64(), 1023 + base + (int)(rnd64() % 60) - 30, rnd64());
                y[i] = mk(rnd64(), 1023 + (int)(rnd64() % 60) - 30, rnd64());
            }
            for (size_t i = h; i < 2 * h && i < 64; ++i) {
                uint64_t bits;
                memcpy(&bits, &x[i - h], sizeof(bits));
                bits ^= UINT64_C(1) << 63;
                if (rnd64() & 1) bits ^= rnd64() & 3;
                memcpy(&x[i], &bits, sizeof(bits));
                y[i] = y[i - h];
            }
            n = 2 * h;
        } else if (fam == 2) {
            for (size_t i = 0; i < n; ++i) {
                int es = 946 + (int)(rnd64() % 101);
                int ex = 1 + (int)(rnd64() % (unsigned)(es - 1));
                int ey = es - ex < 1 ? 1 : es - ex;
                uint64_t rx = rnd64();
                if (rnd64() & 1) rx &= ~UINT64_C(0xffffffffff);
                x[i] = mk(rnd64(), (uint64_t)ex, rx);
                y[i] = mk(rnd64(), (uint64_t)ey, rnd64());
            }
        } else if (fam == 3) {
            int e = 100 + (int)(rnd64() % 1800);
            x[0] = mk(0, (uint64_t)e, rnd64()); y[0] = 1.0;
            x[1] = mk(0, (uint64_t)(e - 53), 0); y[1] = 1.0;
            n = 2;
            int t = (int)(rnd64() % 3);
            if (t) {
                x[2] = mk(t == 1, (uint64_t)(e - 60 - (int)(rnd64() % 40)), rnd64());
                y[2] = mk(0, 1023 - (int)(rnd64() % 900), rnd64());
                n = 3;
            }
        } else if (fam == 4) {
            int ex = 1500 + (int)(rnd64() % 540), ey = 1500 + (int)(rnd64() % 540);
            uint64_t fx = rnd64(), fy = rnd64();
            x[0] = mk(0, (uint64_t)ex, fx); y[0] = mk(0, (uint64_t)ey, fy);
            x[1] = mk(1, (uint64_t)ex, fx); y[1] = mk(0, (uint64_t)ey, fy);
            x[2] = mk(rnd64(), 1023 + (int)(rnd64() % 100), rnd64());
            y[2] = mk(0, 1023, rnd64());
            n = 3;
        } else if (fam == 5) {
            int ex = (int)(rnd64() % 2047), ey = (int)(rnd64() % 2047);
            for (size_t i = 0; i < n; ++i) {
                x[i] = mk(rnd64(), (uint64_t)ex, ~UINT64_C(0) - (rnd64() & 7));
                y[i] = mk(rnd64(), (uint64_t)ey, ~UINT64_C(0));
            }
        } else {
            for (size_t i = 0; i < n; ++i) x[i] = rnd_full();
            check_sum(x, n);
            per_family[fam]++;
            continue;
        }
        check_dot(x, y, n);
        per_family[fam]++;
    }
    printf("{\"cases\":%ld,\"mismatches\":%ld,\"per_family\":[%ld,%ld,%ld,%ld,%ld,%ld,%ld],"
           "\"kernel\":\"%s\"}\n", cases, mismatches, per_family[0], per_family[1],
           per_family[2], per_family[3], per_family[4], per_family[5], per_family[6],
           balansis_exact_kernel_name());
    return mismatches != 0;
}
