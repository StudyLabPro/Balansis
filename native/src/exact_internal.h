/* Copyright (c) 2024-2026 Andrey Tikhonov (XTeam-Pro).
 * AGPL-3.0-only OR commercial license; see LICENSING.md. */
#ifndef BALANSIS_EXACT_INTERNAL_H
#define BALANSIS_EXACT_INTERNAL_H
#include <stdint.h>
#include "neumaier.h"

/* Long fixed-point accumulator shared by the exact kernels: 136 little-endian
 * 32-bit limbs; bit k has weight 2^(k-2148). */
#define LIMBS 136
#define FRACTION_MASK UINT64_C(0x000fffffffffffff)

/* Round positive - negative once to nearest-even binary64. Both arrays are
 * clobbered. An exact zero is +0.0; OVERFLOW if the rounded value is
 * infinite (result is then not written). */
enum balansis_sum_status balansis_rounded_difference(
    uint32_t *positive, uint32_t *negative, double *result);

#endif
