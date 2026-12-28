/* Copyright (c) 2024-2026 Andrey Tikhonov (XTeam-Pro).
 * AGPL-3.0-only OR commercial license; see LICENSING.md. */
#ifndef BALANSIS_EXACT_DOT_H
#define BALANSIS_EXACT_DOT_H
#include "neumaier.h"

/* Finite native binary64 buffers, n elements each, unaligned storage allowed.
 * Exact accumulation followed by round-to-nearest-even. Returns NONFINITE for
 * nonfinite inputs, OVERFLOW only when the rounded final value overflows.
 * Exact zero is +0.0. The primary kernel is the binned v2 kernel where the
 * compiler provides 128-bit integers, otherwise the v1 reference kernel.
 * Reentrant and thread-safe (per-thread scratch). */
enum balansis_sum_status balansis_exact_dot(
    const void *left, const void *right, size_t n, double *result);

/* Exact sum of n binary64 values rounded once; same contract as above. */
enum balansis_sum_status balansis_exact_sum(
    const void *data, size_t n, double *result);

/* Exact decision for finite binary64 data. Writes -1, 0 or 1, even
 * where rounding the result would underflow or overflow. */
enum balansis_sum_status balansis_sum_sign(const void *data, size_t n, int *sign);
enum balansis_sum_status balansis_dot_sign(
    const void *left, const void *right, size_t n, int *sign);

/* Reference kernels (v1): one long-accumulator update per element. Same
 * results and statuses as the primary kernels; kept as differential oracle. */
enum balansis_sum_status balansis_exact_dot_v1(
    const void *left, const void *right, size_t n, double *result);
enum balansis_sum_status balansis_exact_sum_v1(
    const void *data, size_t n, double *result);

/* Name of the primary exact kernel: "v2" (binned) or "v1". */
const char *balansis_exact_kernel_name(void);

/* One input pass for (dot(a,a), dot(b,b), dot(a,b)). Each result is rounded
 * independently, once. Outputs are valid only on BALANSIS_SUM_OK. */
enum balansis_sum_status balansis_gram_pair(
    const void *left, const void *right, size_t n, double result[3]);
#endif
