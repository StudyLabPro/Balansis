import Std

/-!
A fixed pair of binary prototypes. Equal coordinates never affect their
distance difference. On a differing coordinate exactly one side wins.
An unknown vote can be completed either way without spending the flip budget.
A visible vote can only change at cost one. No independence or probabilities
are assumed for the votes themselves. All completions are allowed.
-/
namespace BalansisFormal.Decision

abbrev Votes := List (Option Bool)

def support : Votes → Nat
  | [] => 0
  | some true :: xs => support xs + 1
  | _ :: xs => support xs

/-- Realisable count of left votes after completion with at most e flips. -/
inductive Reach : Votes → Nat → Nat → Prop where
  | nil (e) : Reach [] e 0
  | hideL : Reach xs e n → Reach (none :: xs) e (n+1)
  | hideR : Reach xs e n → Reach (none :: xs) e n
  | keepL : Reach xs e n → Reach (some true :: xs) e (n+1)
  | keepR : Reach xs e n → Reach (some false :: xs) e n
  | flipL : Reach xs e n → Reach (some true :: xs) (e+1) n
  | flipR : Reach xs e n → Reach (some false :: xs) (e+1) (n+1)

theorem lower (r : Reach xs e n) : support xs - e ≤ n := by
  induction r <;> simp only [support] <;> omega

theorem attain (xs : Votes) (e : Nat) : Reach xs e (support xs - e) := by
  induction xs generalizing e with
  | nil => simpa [support] using Reach.nil e
  | cons x xs ih =>
    match x, e with
    | none, e => exact .hideR (ih e)
    | some false, e => exact .keepR (ih e)
    | some true, 0 => exact .keepL (ih 0)
    | some true, e+1 =>
      rw [support, Nat.add_sub_add_right]
      exact .flipL (ih e)

/-- Strict victory over this rival for every allowed input, including ties
    as an obstruction. A nonpositive margin always has a counterexample. -/
theorem certificate (xs : Votes) (e : Nat) :
    (∀ n, Reach xs e n → xs.length < 2 * n) ↔
    xs.length / 2 + e < support xs := by
  constructor
  · intro all
    have worst := all _ (attain xs e)
    omega
  · intro gate n h
    have bound := lower h
    omega

/-- Quantify over every rival. Failure against just one defeats uniqueness. -/
theorem bank (pairs : List Votes) (e : Nat) :
    (∀ xs ∈ pairs, ∀ n, Reach xs e n → xs.length < 2 * n) ↔
    (∀ xs ∈ pairs, xs.length / 2 + e < support xs) := by
  simp only [certificate]

structure Cell where
  left : Bool
  right : Bool
  value : Bool
  known : Bool

def project (c : Cell) (xs : Votes) : Votes :=
  if c.left == c.right then xs
  else (if c.known then some (c.left == c.value) else none) :: xs

def bit (c : Cell) : Bool :=
  (!(c.value ^^ c.left)) && c.known && (c.left ^^ c.right)

def pop (cells : List Cell) (mask : Cell → Bool) : Nat :=
  (cells.filter mask).length

theorem masks (cells : List Cell) :
    support (cells.foldr project []) = pop cells bit ∧
    (cells.foldr project []).length = pop cells (fun c => c.left ^^ c.right) := by
  induction cells with
  | nil => simp [support, pop]
  | cons c cs ih =>
    unfold pop at *
    obtain ⟨a,b⟩ := ih
    rcases c with ⟨l,r,v,k⟩
    cases l <;> cases r <;> cases v <;> cases k <;>
      simp [project, bit, support, a, b]

theorem masked_certificate (cells : List Cell) (e : Nat) :
    (∀ n, Reach (cells.foldr project []) e n →
      (cells.foldr project []).length < 2 * n) ↔
    pop cells (fun c => c.left ^^ c.right) / 2 + e < pop cells bit := by
  rw [certificate, (masks cells).1, (masks cells).2]

end BalansisFormal.Decision
