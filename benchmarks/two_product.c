/* Copyright (c) 2024-2026 Andrey Tikhonov (XTeam-Pro).
 * AGPL-3.0-only OR commercial license; see LICENSING.md.
 * Benchmark comparator only. Inputs are bounded by the Python driver. */
#include <math.h>
#include <stddef.h>

void two_product_terms(const double *restrict x, const double *restrict y,
                       double *restrict out, size_t n)
{
    for (size_t i = 0; i < n; ++i) {
        const double h = x[i] * y[i];
        out[i] = h;
        out[n + i] = fma(x[i], y[i], -h);
    }
}
