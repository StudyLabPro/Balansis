-- Copyright (c) 2024-2026 Andrey Tikhonov (XTeam-Pro). All rights reserved.
-- This file is part of Balansis, dual-licensed under AGPLv3 / Commercial.
import Std

/-!
Integer safety obligations for the two-lane binned binary64 dot product.
Inputs here are already decoded. A list represents the terms mapped to one
sign, one exponent sum, one lane in a block. This is a model of the integer
invariants, not a verification of the decoder, compiler, TLS or final rounding.
-/
namespace BalansisFormal.ExactBins
set_option exponentiation.threshold 5000

abbrev Mantissa := Fin (2^53)
abbrev Term := Mantissa × Mantissa

def product (p : Term) : Nat := p.1.val * p.2.val

theorem product_lt (p : Term) : product p < 2^106 := by
  have h := Nat.mul_le_mul (show p.1.val ≤ 2^53 - 1 by omega)
    (show p.2.val ≤ 2^53 - 1 by omega)
  unfold product
  omega

/-- Each of the two alternating lanes receives at most half a block,
rounded up. The last odd term is assigned to the first lane. -/
theorem lane_size {n : Nat} (hn : n ≤ 2^22) :
    (n + 1) / 2 ≤ 2^21 ∧ n / 2 ≤ 2^21 := by omega

theorem sum_bound (xs : List Term) :
    (xs.map product).sum ≤ xs.length * (2^106 - 1) := by
  induction xs with
  | nil => simp
  | cons p xs ih =>
    have hp := product_lt p
    rw [List.map_cons, List.sum_cons, List.length_cons, Nat.succ_mul]
    omega

theorem bin_lt (xs : List Term) (h : xs.length ≤ 2^21) :
    (xs.map product).sum < 2^127 := by
  have a := sum_bound xs
  have b := Nat.mul_le_mul_right (2^106 - 1) h
  omega

/-- Shift before or after reducing a bin gives the same fixed-point integer. -/
theorem fold_exact (xs : List Term) (shift : Nat) :
    (xs.map product).sum * 2^shift =
    (xs.map (fun p => product p * 2^shift)).sum := by
  induction xs with
  | nil => simp
  | cons p xs ih =>
    simp only [List.map_cons, List.sum_cons, Nat.add_mul, ih]

/-- The 136 32-bit words also cover all partial sums in either sign buffer
for 64-bit lengths. The largest finite product has shift at most 4092. -/
def scaled (p : Term × Fin 4093) : Nat := product p.1 * 2^p.2.val

theorem limb_capacity (xs : List (Term × Fin 4093)) (h : xs.length < 2^64) :
    (xs.map scaled).sum < 2^(136 * 32) := by
  have est : ∀ ys : List (Term × Fin 4093),
      (ys.map scaled).sum ≤ ys.length * 2^4198 := by
    intro ys
    induction ys with
    | nil => exact Nat.zero_le _
    | cons p ys ih =>
      have e : p.2.val ≤ 4092 := by omega
      have hp : scaled p ≤ 2^4198 := by
        have prod := Nat.mul_le_mul (Nat.le_of_lt (product_lt p.1))
          (Nat.pow_le_pow_right (show 0 < 2 by decide) e)
        exact Nat.le_trans prod (Nat.le_of_eq (Nat.pow_add 2 106 4092).symm)
      rw [List.map_cons, List.sum_cons, List.length_cons, Nat.succ_mul, Nat.add_comm]
      exact Nat.add_le_add ih hp
  have ht := Nat.le_trans (est xs) (Nat.mul_le_mul_right (2^4198) (Nat.le_of_lt h))
  rw [← Nat.pow_add] at ht
  exact Nat.lt_of_le_of_lt ht (Nat.pow_lt_pow_right (by decide) (by decide))

end BalansisFormal.ExactBins
