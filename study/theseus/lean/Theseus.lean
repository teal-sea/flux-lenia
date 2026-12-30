import Std

/-!
# Counting material that makes every stop

A finite set of cells holds amounts of material. Each frame moves material by
fixed nonnegative integer shares (every row adds to one positive denominator),
then inspects a set of cells. Two calculations are compared.

* `count` forgets the past. It holds one number per cell, moves it, and erases
  whatever is outside the inspected set.
* `passingHistories` lists every possible sequence of cells, multiplies the
  shares along it, and adds up the sequences that met every inspection.

`count_eq_histories` and `total_count_eq_histories` prove they agree exactly.
All amounts are exact numerators. Dividing by `scale` and by the starting
total gives the fraction. Nothing here is about floating point.
-/

namespace Theseus

/-! ## Finite sums -/

/-- Add `f a` over the entries of a list. -/
def sumOver {A : Type} : List A → (A → Nat) → Nat
  | [], _ => 0
  | a :: l, f => f a + sumOver l f

theorem sumOver_add {A : Type} (l : List A) (f g : A → Nat) :
    sumOver l (fun a => f a + g a) = sumOver l f + sumOver l g := by
  induction l with
  | nil => rfl
  | cons a l ih => simp only [sumOver, ih]; omega

theorem sumOver_mul_left {A : Type} (l : List A) (c : Nat) (f : A → Nat) :
    sumOver l (fun a => c * f a) = c * sumOver l f := by
  induction l with
  | nil => rfl
  | cons a l ih => simp only [sumOver, ih, Nat.mul_add]

theorem sumOver_mul_right {A : Type} (l : List A) (c : Nat) (f : A → Nat) :
    sumOver l (fun a => f a * c) = sumOver l f * c := by
  induction l with
  | nil => simp only [sumOver, Nat.zero_mul]
  | cons a l ih => simp only [sumOver, ih, Nat.add_mul]

theorem sumOver_zero {A : Type} (l : List A) : sumOver l (fun _ => 0) = 0 := by
  induction l with
  | nil => rfl
  | cons a l ih => simp only [sumOver, ih]

theorem sumOver_comm {A B : Type} (l : List A) (m : List B) (f : A → B → Nat) :
    sumOver l (fun a => sumOver m (fun b => f a b)) =
      sumOver m (fun b => sumOver l (fun a => f a b)) := by
  induction l with
  | nil => exact (sumOver_zero m).symm
  | cons a l ih => simp only [sumOver, ih, sumOver_add]

theorem sumOver_le {A : Type} (l : List A) (f g : A → Nat) (h : ∀ a, f a ≤ g a) :
    sumOver l f ≤ sumOver l g := by
  induction l with
  | nil => exact Nat.le_refl 0
  | cons a l ih => exact Nat.add_le_add (h a) ih

theorem sumOver_append {A : Type} (l m : List A) (f : A → Nat) :
    sumOver (l ++ m) f = sumOver l f + sumOver m f := by
  induction l with
  | nil => exact (Nat.zero_add _).symm
  | cons a l ih => simp only [List.cons_append, sumOver, ih, Nat.add_assoc]

theorem sumOver_map {A B : Type} (l : List A) (k : A → B) (f : B → Nat) :
    sumOver (l.map k) f = sumOver l (fun a => f (k a)) := by
  induction l with
  | nil => rfl
  | cons a l ih => simp only [List.map_cons, sumOver, ih]

theorem sumOver_flatMap {A B : Type} (l : List A) (k : A → List B) (f : B → Nat) :
    sumOver (l.flatMap k) f = sumOver l (fun a => sumOver (k a) f) := by
  induction l with
  | nil => rfl
  | cons a l ih => simp only [List.flatMap_cons, sumOver_append, sumOver, ih]

theorem sumOver_absent {A : Type} [DecidableEq A] (l : List A) (x : A) (f : A → Nat)
    (h : x ∉ l) : sumOver l (fun a => if a = x then f a else 0) = 0 := by
  induction l with
  | nil => rfl
  | cons a l ih =>
    have ha : a ≠ x := fun e => h (e ▸ List.mem_cons_self)
    have hl : x ∉ l := fun e => h (List.mem_cons_of_mem a e)
    simp only [sumOver, ite_eq_right ha, ih hl]

theorem sumOver_pick {A : Type} [DecidableEq A] (l : List A) (x : A) (f : A → Nat)
    (hn : l.Nodup) (hx : x ∈ l) :
    sumOver l (fun a => if a = x then f a else 0) = f x := by
  induction l with
  | nil => cases hx
  | cons a l ih =>
    have hc := List.nodup_cons.mp hn
    by_cases ha : a = x
    · subst ha
      simp only [sumOver, ite_true, sumOver_absent l a f hc.1, Nat.add_zero]
    · have hl : x ∈ l := by
        cases List.mem_cons.mp hx with
        | inl e => exact absurd e.symm ha
        | inr e => exact e
      simp only [sumOver, ite_eq_right ha, ih hc.2 hl, Nat.zero_add]

/-! ## The system -/

/-- An amount in each of `n` cells. A cell may stand for a place in one body
channel or a place in food. -/
abbrev Field (n : Nat) := Fin n → Nat

/-- The amount in all cells together. -/
def total {n : Nat} (f : Field n) : Nat := sumOver (List.finRange n) f

/-- One transport step and one inspection. `move i j / denom` is the share of
cell `i` sent to cell `j`. The rule may differ from frame to frame. -/
structure Frame (n : Nat) where
  move : Fin n → Fin n → Nat
  denom : Nat
  denom_pos : 0 < denom
  row : ∀ i, total (move i) = denom
  seen : Fin n → Bool

/-- Transport only. Amounts arriving in one cell merge and lose their origin. -/
def step {n : Nat} (F : Frame n) (f : Field n) : Field n :=
  fun j => total (fun i => f i * F.move i j)

/-- Erase everything outside the inspected cells. -/
def keep {n : Nat} (F : Frame n) (f : Field n) : Field n :=
  fun j => if F.seen j then f j else 0

/-- The memoryless counter: move, erase, forget, repeat. -/
def count {n : Nat} : List (Frame n) → Field n → Field n
  | [], f => f
  | F :: Fs, f => count Fs (keep F (step F f))

/-- The same transport with no erasing. -/
def free {n : Nat} : List (Frame n) → Field n → Field n
  | [], f => f
  | F :: Fs, f => free Fs (step F f)

/-- Product of the denominators. -/
def scale {n : Nat} : List (Frame n) → Nat
  | [] => 1
  | F :: Fs => F.denom * scale Fs

/-! ## Full histories -/

/-- Every sequence of exactly `k` cells. -/
def histories (n : Nat) : Nat → List (List (Fin n))
  | 0 => [[]]
  | k + 1 => (List.finRange n).flatMap (fun i => (histories n k).map (fun h => i :: h))

/-- Product of the shares along the moves after cell `i`. -/
def legs {n : Nat} : List (Frame n) → Fin n → List (Fin n) → Nat
  | [], _, [] => 1
  | F :: Fs, i, j :: js => F.move i j * legs Fs j js
  | _, _, _ => 0

/-- Weight of a history: starting amount times all its shares. -/
def weight {n : Nat} (P : Field n) (Fs : List (Frame n)) : List (Fin n) → Nat
  | [] => 0
  | i :: js => P i * legs Fs i js

/-- Each arrival is in the set inspected at that time. -/
def meetsAll {n : Nat} : List (Frame n) → List (Fin n) → Bool
  | [], [] => true
  | F :: Fs, j :: js => F.seen j && meetsAll Fs js
  | _, _ => false

/-- A history passes if every cell after its starting cell meets its test. -/
def passes {n : Nat} (Fs : List (Frame n)) : List (Fin n) → Bool
  | [] => false
  | _ :: js => meetsAll Fs js

/-- Sum of the weights of the histories that met every inspection in order. -/
def passingHistories {n : Nat} (Fs : List (Frame n)) (P : Field n) : Nat :=
  sumOver (histories n (Fs.length + 1))
    (fun h => if passes Fs h = true then weight P Fs h else 0)

/-- The enumeration contains exactly the sequences of the stated length. -/
theorem mem_histories {n : Nat} (k : Nat) (h : List (Fin n)) :
    h ∈ histories n k ↔ h.length = k := by
  induction k generalizing h with
  | zero => simp only [histories, List.mem_singleton, List.length_eq_zero_iff]
  | succ k ih =>
    cases h with
    | nil => simp [histories]
    | cons i js => simp [histories, ih]

/-- No history is listed twice. -/
theorem histories_nodup (n k : Nat) : (histories n k).Nodup := by
  induction k with
  | zero => simp [histories]
  | succ k ih =>
    unfold histories List.Nodup
    rw [List.pairwise_flatMap]
    constructor
    · intro i _
      rw [List.pairwise_map]
      exact List.Pairwise.imp (fun hne e => hne (List.cons.inj e).2) ih
    · refine List.Pairwise.imp ?_ (List.nodup_finRange n)
      intro a b hab x hx y hy e
      obtain ⟨u, _, rfl⟩ := List.mem_map.mp hx
      obtain ⟨v, _, rfl⟩ := List.mem_map.mp hy
      exact hab (List.cons.inj e).1

/-- The recursive test says what it should: right length, and at every time
the cell occupied then is in the set inspected then. -/
theorem meetsAll_iff {n : Nat} (Fs : List (Frame n)) (js : List (Fin n)) :
    meetsAll Fs js = true ↔ js.length = Fs.length ∧
      ∀ (t : Nat) (F : Frame n), Fs[t]? = some F → ∃ x, js[t]? = some x ∧ F.seen x = true := by
  induction Fs generalizing js with
  | nil => cases js <;> simp [meetsAll]
  | cons F Fs ih =>
    cases js with
    | nil => simp [meetsAll]
    | cons j js =>
      simp only [meetsAll, Bool.and_eq_true, ih, List.length_cons, Nat.add_right_cancel_iff]
      constructor
      · intro ⟨hj, hl, hr⟩
        refine ⟨hl, ?_⟩
        intro t G hG
        cases t with
        | zero =>
          simp only [List.getElem?_cons_zero, Option.some.injEq] at hG
          subst hG
          exact ⟨j, by simp, hj⟩
        | succ t =>
          simp only [List.getElem?_cons_succ] at hG ⊢
          exact hr t G hG
      · intro ⟨hl, hr⟩
        refine ⟨?_, hl, ?_⟩
        · obtain ⟨x, hx, hs⟩ := hr 0 F (by simp)
          simp only [List.getElem?_cons_zero, Option.some.injEq] at hx
          exact hx ▸ hs
        · intro t G hG
          have h := hr (t + 1) G (by simpa using hG)
          simpa using h

/-! ## The two calculations agree -/

/-- Last cell of a history that starts at `i`. -/
def finish {n : Nat} : Fin n → List (Fin n) → Fin n
  | i, [] => i
  | _, j :: js => finish j js

theorem finish_last {n : Nat} (i : Fin n) (js : List (Fin n)) :
    (i :: js).getLast? = some (finish i js) := by
  induction js generalizing i with
  | nil => rfl
  | cons j js ih => rw [List.getLast?_cons_cons, ih]; rfl

/-- Proof device: future value from cell `i`, with value `g` at the end. -/
def ahead {n : Nat} (g : Field n) : List (Frame n) → Fin n → Nat
  | [], i => g i
  | F :: Fs, i => total (fun j => F.move i j * (if F.seen j then ahead g Fs j else 0))

theorem count_ahead {n : Nat} (g : Field n) (Fs : List (Frame n)) (P : Field n) :
    total (fun x => count Fs P x * g x) = total (fun i => P i * ahead g Fs i) := by
  induction Fs generalizing P with
  | nil => rfl
  | cons F Fs ih =>
    have e1 : (fun j => keep F (step F P) j * ahead g Fs j) =
        fun j => total (fun i => P i * (F.move i j * (if F.seen j then ahead g Fs j else 0))) := by
      funext j
      unfold keep step total
      by_cases hs : F.seen j = true
      · simp only [ite_eq_left hs, ← sumOver_mul_right, Nat.mul_assoc]
      · simp only [ite_eq_right hs, Nat.mul_zero, Nat.zero_mul, sumOver_zero]
    show total (fun x => count Fs (keep F (step F P)) x * g x) = _
    rw [ih, e1]
    unfold total
    rw [sumOver_comm]
    simp only [sumOver_mul_left, ahead, total]

theorem tails_ahead {n : Nat} (g : Field n) (Fs : List (Frame n)) (i : Fin n) :
    sumOver (histories n Fs.length)
      (fun js => if meetsAll Fs js = true then legs Fs i js * g (finish i js) else 0)
      = ahead g Fs i := by
  induction Fs generalizing i with
  | nil => simp [histories, sumOver, meetsAll, legs, finish, ahead]
  | cons F Fs ih =>
    simp only [List.length_cons, histories, sumOver_flatMap, sumOver_map, ahead, total]
    congr 1
    funext j
    rw [← ih j]
    by_cases hs : F.seen j = true
    · rw [ite_eq_left hs, ← sumOver_mul_left]
      congr 1
      funext js
      by_cases hm : meetsAll Fs js = true
      · simp [meetsAll, legs, finish, hs, hm, Nat.mul_assoc]
      · simp [meetsAll, hm]
    · simp [meetsAll, hs, sumOver_zero]

theorem count_histories_value {n : Nat} (g : Field n) (Fs : List (Frame n)) (P : Field n) :
    total (fun x => count Fs P x * g x) =
      sumOver (List.finRange n) (fun i => sumOver (histories n Fs.length)
        (fun js => if meetsAll Fs js = true then P i * legs Fs i js * g (finish i js) else 0)) := by
  rw [count_ahead]
  unfold total
  congr 1
  funext i
  rw [← tails_ahead, ← sumOver_mul_left]
  congr 1
  funext js
  by_cases hm : meetsAll Fs js = true
  · simp only [ite_eq_left hm, Nat.mul_assoc]
  · simp only [ite_eq_right hm, Nat.mul_zero]

/-- MAIN, cell by cell. The memoryless amount in cell `x` equals the summed
weight of all histories that met every inspection and are now at `x`. -/
theorem count_eq_histories {n : Nat} (Fs : List (Frame n)) (P : Field n) (x : Fin n) :
    count Fs P x = sumOver (histories n (Fs.length + 1))
      (fun h => if passes Fs h = true ∧ h.getLast? = some x then weight P Fs h else 0) := by
  have h := count_histories_value (fun y => if y = x then 1 else 0) Fs P
  have hl : total (fun y => count Fs P y * (if y = x then 1 else 0)) = count Fs P x := by
    have e : (fun y => count Fs P y * (if y = x then 1 else 0)) =
        fun y => if y = x then count Fs P y else 0 := by
      funext y
      by_cases hy : y = x
      · simp only [ite_eq_left hy, Nat.mul_one]
      · simp only [ite_eq_right hy, Nat.mul_zero]
    rw [e]
    exact sumOver_pick _ x _ (List.nodup_finRange n) (List.mem_finRange x)
  rw [← hl, h]
  simp only [histories, sumOver_flatMap, sumOver_map, passes, weight, finish_last,
    Option.some.injEq]
  congr 1
  funext i
  congr 1
  funext js
  by_cases hm : meetsAll Fs js = true
  · by_cases hf : finish i js = x
    · simp [hm, hf]
    · simp [hm, hf]
  · simp [hm]

/-- MAIN, summed. The counter's total equals the full history sum. -/
theorem total_count_eq_histories {n : Nat} (Fs : List (Frame n)) (P : Field n) :
    total (count Fs P) = passingHistories Fs P := by
  have h := count_histories_value (fun _ => 1) Fs P
  simp only [Nat.mul_one] at h
  unfold passingHistories
  simp only [histories, sumOver_flatMap, sumOver_map, passes, weight]
  exact h

/-! ## Adding, scaling and comparing crowds

`count` receives only the frames and one crowd, so two crowds in one dish use
the same rule and cannot affect each other. -/

theorem step_add {n : Nat} (F : Frame n) (f g : Field n) :
    step F (fun i => f i + g i) = fun j => step F f j + step F g j := by
  funext j
  simp only [step, total, Nat.add_mul, sumOver_add]

theorem keep_add {n : Nat} (F : Frame n) (f g : Field n) :
    keep F (fun i => f i + g i) = fun j => keep F f j + keep F g j := by
  funext j
  unfold keep
  by_cases hs : F.seen j = true
  · simp only [ite_eq_left hs]
  · simp only [ite_eq_right hs]

/-- Counting two crowds together is the same as counting each and adding. -/
theorem count_add {n : Nat} (Fs : List (Frame n)) (P Q : Field n) :
    count Fs (fun i => P i + Q i) = fun x => count Fs P x + count Fs Q x := by
  induction Fs generalizing P Q with
  | nil => rfl
  | cons F Fs ih => simp only [count, step_add, keep_add, ih]

theorem free_add {n : Nat} (Fs : List (Frame n)) (P Q : Field n) :
    free Fs (fun i => P i + Q i) = fun x => free Fs P x + free Fs Q x := by
  induction Fs generalizing P Q with
  | nil => rfl
  | cons F Fs ih => simp only [free, step_add, ih]

theorem step_scale {n : Nat} (F : Frame n) (c : Nat) (f : Field n) :
    step F (fun i => c * f i) = fun j => c * step F f j := by
  funext j
  simp only [step, total, Nat.mul_assoc, sumOver_mul_left]

theorem keep_scale {n : Nat} (F : Frame n) (c : Nat) (f : Field n) :
    keep F (fun i => c * f i) = fun j => c * keep F f j := by
  funext j
  unfold keep
  by_cases hs : F.seen j = true
  · simp only [ite_eq_left hs]
  · simp only [ite_eq_right hs, Nat.mul_zero]

theorem count_scale {n : Nat} (Fs : List (Frame n)) (c : Nat) (P : Field n) :
    count Fs (fun i => c * P i) = fun x => c * count Fs P x := by
  induction Fs generalizing P with
  | nil => rfl
  | cons F Fs ih => simp only [count, step_scale, keep_scale, ih]

theorem free_scale {n : Nat} (Fs : List (Frame n)) (c : Nat) (P : Field n) :
    free Fs (fun i => c * P i) = fun x => c * free Fs P x := by
  induction Fs generalizing P with
  | nil => rfl
  | cons F Fs ih => simp only [free, step_scale, ih]

theorem total_add {n : Nat} (f g : Field n) :
    total (fun i => f i + g i) = total f + total g := sumOver_add _ f g

theorem total_scale {n : Nat} (c : Nat) (f : Field n) :
    total (fun i => c * f i) = c * total f := sumOver_mul_left _ c f

theorem total_le {n : Nat} (f g : Field n) (h : ∀ i, f i ≤ g i) : total f ≤ total g :=
  sumOver_le _ f g h

theorem step_le {n : Nat} (F : Frame n) (f g : Field n) (h : ∀ i, f i ≤ g i) (j : Fin n) :
    step F f j ≤ step F g j :=
  total_le _ _ (fun i => Nat.mul_le_mul_right (F.move i j) (h i))

theorem keep_le {n : Nat} (F : Frame n) (f g : Field n) (h : ∀ i, f i ≤ g i) (j : Fin n) :
    keep F f j ≤ keep F g j := by
  unfold keep
  by_cases hs : F.seen j = true
  · simp only [ite_eq_left hs]; exact h j
  · simp only [ite_eq_right hs]; exact Nat.le_refl 0

theorem keep_le_self {n : Nat} (F : Frame n) (f : Field n) (j : Fin n) : keep F f j ≤ f j := by
  unfold keep
  by_cases hs : F.seen j = true
  · simp only [ite_eq_left hs]; exact Nat.le_refl _
  · simp only [ite_eq_right hs]; exact Nat.zero_le _

theorem free_le {n : Nat} (Fs : List (Frame n)) (f g : Field n) (h : ∀ i, f i ≤ g i)
    (x : Fin n) : free Fs f x ≤ free Fs g x := by
  induction Fs generalizing f g with
  | nil => exact h x
  | cons F Fs ih => exact ih _ _ (step_le F f g h)

/-- In every cell the counter holds no more than the unfiltered material. -/
theorem count_le_free {n : Nat} (Fs : List (Frame n)) (P : Field n) (x : Fin n) :
    count Fs P x ≤ free Fs P x := by
  induction Fs generalizing P with
  | nil => exact Nat.le_refl _
  | cons F Fs ih =>
    exact Nat.le_trans (ih _) (free_le Fs _ _ (keep_le_self F (step F P)) x)

/-! ## Conservation and capacity -/

theorem total_step {n : Nat} (F : Frame n) (f : Field n) :
    total (step F f) = F.denom * total f := by
  unfold step
  unfold total
  rw [sumOver_comm]
  simp only [sumOver_mul_left]
  have h : ∀ i, sumOver (List.finRange n) (fun j => F.move i j) = F.denom := F.row
  simp only [h, sumOver_mul_right]
  exact Nat.mul_comm _ _

/-- Transport without erasing loses nothing, after the common scale. -/
theorem total_free {n : Nat} (Fs : List (Frame n)) (P : Field n) :
    total (free Fs P) = scale Fs * total P := by
  induction Fs generalizing P with
  | nil => exact (Nat.one_mul _).symm
  | cons F Fs ih =>
    simp only [free, scale, ih, total_step]
    rw [← Nat.mul_assoc, Nat.mul_comm (scale Fs)]

/-- All histories from one cell, passing or not, carry the whole scale. -/
theorem all_legs {n : Nat} (Fs : List (Frame n)) (i : Fin n) :
    sumOver (histories n Fs.length) (legs Fs i) = scale Fs := by
  induction Fs generalizing i with
  | nil => rfl
  | cons F Fs ih =>
    have h : sumOver (List.finRange n) (fun j => F.move i j) = F.denom := F.row i
    simp only [List.length_cons, histories, sumOver_flatMap, sumOver_map, legs,
      sumOver_mul_left, ih, sumOver_mul_right, h, scale]

/-- The history weights account for all starting material exactly once. -/
theorem all_histories_weight {n : Nat} (Fs : List (Frame n)) (P : Field n) :
    sumOver (histories n (Fs.length + 1)) (weight P Fs) = scale Fs * total P := by
  have h : ∀ i, sumOver (histories n Fs.length) (fun js => legs Fs i js) = scale Fs :=
    all_legs Fs
  simp only [histories, sumOver_flatMap, sumOver_map, weight, sumOver_mul_left, h,
    sumOver_mul_right]
  exact Nat.mul_comm _ _

theorem scale_pos {n : Nat} (Fs : List (Frame n)) : 0 < scale Fs := by
  induction Fs with
  | nil => exact Nat.one_pos
  | cons F Fs ih => exact Nat.mul_pos F.denom_pos ih

/-- The passing fraction is at most one. -/
theorem total_count_le {n : Nat} (Fs : List (Frame n)) (P : Field n) :
    total (count Fs P) ≤ scale Fs * total P := by
  rw [← total_free]
  exact total_le _ _ (count_le_free Fs P)

theorem count_append {n : Nat} (A B : List (Frame n)) (P : Field n) :
    count (A ++ B) P = count B (count A P) := by
  induction A generalizing P with
  | nil => rfl
  | cons F A ih => exact ih _

theorem free_append {n : Nat} (A B : List (Frame n)) (P : Field n) :
    free (A ++ B) P = free B (free A P) := by
  induction A generalizing P with
  | nil => rfl
  | cons F A ih => exact ih _

theorem scale_append {n : Nat} (A B : List (Frame n)) :
    scale (A ++ B) = scale A * scale B := by
  induction A with
  | nil => exact (Nat.one_mul _).symm
  | cons F A ih => simp only [List.cons_append, scale, ih, Nat.mul_assoc]

/-- Asking for more inspections can never raise the passing fraction. -/
theorem more_stops_le {n : Nat} (A B : List (Frame n)) (P : Field n) :
    total (count (A ++ B) P) ≤ scale B * total (count A P) := by
  rw [count_append]
  exact total_count_le B _

/-- Amount seen at the inspection of `F`, after frames `A`, with no erasing. -/
def visit {n : Nat} (A : List (Frame n)) (F : Frame n) (P : Field n) : Nat :=
  total (keep F (free (A ++ [F]) P))

/-- Capacity bound. If the marked crowd `P` is part of the matter `M`, the
fraction meeting all stops is at most the matter seen at any one stop. -/
theorem capacity_bound {n : Nat} (A : List (Frame n)) (F : Frame n) (B : List (Frame n))
    (P M : Field n) (h : ∀ i, P i ≤ M i) :
    total (count (A ++ F :: B) P) ≤ scale B * visit A F M := by
  rw [count_append]
  refine Nat.le_trans (total_count_le B (keep F (step F (count A P)))) ?_
  refine Nat.mul_le_mul_left _ (total_le _ _ (keep_le F _ _ ?_))
  intro j
  rw [free_append]
  exact step_le F _ _ (fun i => Nat.le_trans (count_le_free A P i) (free_le A P M h i)) j

/-- The joint amount is at most the crowd's own visit to any one stop. -/
theorem joint_le_visit {n : Nat} (A : List (Frame n)) (F : Frame n) (B : List (Frame n))
    (P : Field n) : total (count (A ++ F :: B) P) ≤ scale B * visit A F P :=
  capacity_bound A F B P P (fun _ => Nat.le_refl _)

/-- Two transports in a row written as one composite leg. -/
def compose {n : Nat} (F G : Frame n) : Frame n where
  move := fun i k => total (fun j => F.move i j * G.move j k)
  denom := F.denom * G.denom
  denom_pos := Nat.mul_pos F.denom_pos G.denom_pos
  row := by
    intro i
    have h := total_step G (F.move i)
    rw [F.row i, Nat.mul_comm] at h
    exact h
  seen := G.seen

/-- If the first inspection is empty (everything is allowed), two small steps
and their composite leg give the same count. -/
theorem compose_count {n : Nat} (F G : Frame n) (h : ∀ j, F.seen j = true) (P : Field n) :
    count [compose F G] P = count [F, G] P := by
  have hk : keep F (step F P) = step F P := by
    funext j
    exact ite_eq_left (h j)
  have hs : step (compose F G) P = step G (step F P) := by
    funext k
    simp only [step, compose, total, ← sumOver_mul_left, ← sumOver_mul_right, Nat.mul_assoc]
    exact sumOver_comm _ _ _
  simp only [count, hk, hs]
  rfl

/-! ## What mixing makes impossible -/

/-- Absolute difference of two natural numbers. -/
def gap (a b : Nat) : Nat := (a - b) + (b - a)

/-- Sum of absolute differences, which is twice the total variation. -/
def l1 {n : Nat} (P Q : Field n) : Nat := total (fun i => gap (P i) (Q i))

/-- Transport can only bring two crowds closer. -/
theorem l1_step_le {n : Nat} (F : Frame n) (P Q : Field n) :
    l1 (step F P) (step F Q) ≤ F.denom * l1 P Q := by
  have e : (fun i => P i + (Q i - P i)) = fun i => Q i + (P i - Q i) := by
    funext i; omega
  have hs := congrArg (step F) e
  rw [step_add, step_add] at hs
  unfold l1
  rw [← total_step]
  refine total_le _ _ ?_
  intro j
  have hj := congrFun hs j
  have ha := congrFun (step_add F (fun i => P i - Q i) (fun i => Q i - P i)) j
  simp only [gap] at hj ha ⊢
  omega

/-- The distance between two crowds, after the common scale, never grows. -/
theorem l1_free_le {n : Nat} (Fs : List (Frame n)) (P Q : Field n) :
    l1 (free Fs P) (free Fs Q) ≤ scale Fs * l1 P Q := by
  induction Fs generalizing P Q with
  | nil => exact Nat.le_of_eq (Nat.one_mul _).symm
  | cons F Fs ih =>
    refine Nat.le_trans (ih _ _) ?_
    show _ ≤ F.denom * scale Fs * l1 P Q
    rw [Nat.mul_comm F.denom, Nat.mul_assoc]
    exact Nat.mul_le_mul_left _ (l1_step_le F P Q)

/-- Mixing limit. For equal starting totals, twice the difference in passing
amounts is at most the starting L1 distance, for every list of inspections. -/
theorem mixing_limit {n : Nat} (Fs : List (Frame n)) (P Q : Field n)
    (h : total P = total Q) :
    2 * gap (total (count Fs P)) (total (count Fs Q)) ≤ scale Fs * l1 P Q := by
  have e : (fun i => P i + (Q i - P i)) = fun i => Q i + (P i - Q i) := by
    funext i; omega
  have ht := congrArg total e
  rw [total_add, total_add] at ht
  have hc := congrArg (fun f => total (count Fs f)) e
  simp only [count_add, total_add] at hc
  have ha := total_count_le Fs (fun i => P i - Q i)
  have hb := total_count_le Fs (fun i => Q i - P i)
  have hl : l1 P Q = total (fun i => P i - Q i) + total (fun i => Q i - P i) :=
    total_add _ _
  have hd : total (fun i => Q i - P i) = total (fun i => P i - Q i) := by omega
  rw [hd] at hb
  rw [hl, hd, Nat.mul_add]
  unfold gap
  omega

/-- The same limit for any two starting totals, compared per unit. Divide by
`scale Fs * total P * total Q` to read it as fractions. -/
theorem mixing_limit_rates {n : Nat} (Fs : List (Frame n)) (P Q : Field n) :
    2 * gap (total Q * total (count Fs P)) (total P * total (count Fs Q)) ≤
      scale Fs * l1 (fun i => total Q * P i) (fun i => total P * Q i) := by
  have h := mixing_limit Fs (fun i => total Q * P i) (fun i => total P * Q i)
    (by rw [total_scale, total_scale, Nat.mul_comm])
  simpa only [count_scale, total_scale] using h

/-- Frames that inspect nothing leave the counter equal to free transport. -/
theorem count_open {n : Nat} (A : List (Frame n)) (P : Field n)
    (h : ∀ F ∈ A, ∀ x, F.seen x = true) : count A P = free A P := by
  induction A generalizing P with
  | nil => rfl
  | cons F A ih =>
    have hk : keep F (step F P) = step F P := by
      funext j
      exact ite_eq_left (h F List.mem_cons_self j)
    simp only [count, free, hk]
    exact ih _ (fun G hG => h G (List.mem_cons_of_mem F hG))

/-- The distance just before the first real inspection limits every later
sequence of inspections. The frames in `A` must inspect nothing. -/
theorem mixing_limit_before_first_stop {n : Nat} (A Fs : List (Frame n)) (P Q : Field n)
    (hA : ∀ F ∈ A, ∀ x, F.seen x = true) :
    2 * gap (total Q * total (count (A ++ Fs) P)) (total P * total (count (A ++ Fs) Q)) ≤
      scale Fs * l1 (fun i => total Q * free A P i) (fun i => total P * free A Q i) := by
  have h := mixing_limit Fs (fun i => total Q * free A P i) (fun i => total P * free A Q i)
    (by rw [total_scale, total_scale, total_free, total_free, Nat.mul_left_comm,
          Nat.mul_comm (total Q), Nat.mul_left_comm (scale A)])
  simpa only [count_append, count_open A _ hA, count_scale, total_scale] using h

/-- Even mixture, no contrast. If both crowds have the same share in every cell
before the first real inspection, their passing fractions are equal. -/
theorem mixed_no_contrast {n : Nat} (A Fs : List (Frame n)) (P Q : Field n)
    (hA : ∀ F ∈ A, ∀ x, F.seen x = true)
    (hm : ∀ i, total Q * free A P i = total P * free A Q i) :
    total Q * total (count (A ++ Fs) P) = total P * total (count (A ++ Fs) Q) := by
  have h := congrArg (fun f => total (count Fs f)) (funext hm)
  simpa only [count_append, count_open A _ hA, count_scale, total_scale] using h

/-! ## Worked examples -/

/-- Every cell sends everything to one cell. -/
def carry {n : Nat} (to : Fin n → Fin n) (seen : Fin n → Bool) : Frame n where
  move := fun i j => if j = to i then 1 else 0
  denom := 1
  denom_pos := Nat.one_pos
  row := fun i => sumOver_pick _ (to i) (fun _ => 1) (List.nodup_finRange n)
    (List.mem_finRange (to i))
  seen := seen

/-- One unit in every one of four cells. -/
def crowd : Field 4 := fun _ => 1

/-- One unit in cell 0 only. -/
def patch : Field 4 := fun i => if i = 0 then 1 else 0

/-- Four stops 1, 2, 3, 0. Everything moves on by one cell each time. -/
def riding : List (Frame 4) :=
  [carry (· + 1) (· == 1), carry (· + 1) (· == 2), carry (· + 1) (· == 3), carry (· + 1) (· == 0)]

/-- The same four stops. Nothing moves. -/
def standing : List (Frame 4) :=
  [carry id (· == 1), carry id (· == 2), carry id (· == 3), carry id (· == 0)]

/-- The amount seen at each stop with no erasing. -/
def visits {n : Nat} : List (Frame n) → Field n → List Nat
  | [], _ => []
  | F :: Fs, P => total (keep F (step F P)) :: visits Fs (step F P)

theorem visits_get {n : Nat} (A : List (Frame n)) (F : Frame n) (B : List (Frame n))
    (P : Field n) : (visits (A ++ F :: B) P)[A.length]? = some (visit A F P) := by
  induction A generalizing P with
  | nil => rfl
  | cons G A ih => exact ih (step G P)

/-- The two films look the same: one unit in every cell at every time. -/
theorem same_film : ∀ (t : Fin 5) (x : Fin 4),
    free (riding.take t) crowd x = 1 ∧ free (standing.take t) crowd x = 1 := by decide

/-- The two films also have the same amount at each of the four stops. -/
theorem same_visits :
    visits riding crowd = [1, 1, 1, 1] ∧ visits standing crowd = [1, 1, 1, 1] := by decide

/-- But one unit makes all four stops when the crowd rides. -/
theorem riding_joint : total (count riding crowd) = 1 := by decide

/-- And none does when it stands. Four different units were seen. -/
theorem standing_joint : total (count standing crowd) = 0 := by decide

/-- The history sums differ in the same way. -/
theorem films_differ_in_histories :
    passingHistories riding crowd = 1 ∧ passingHistories standing crowd = 0 := by
  rw [← total_count_eq_histories, ← total_count_eq_histories]
  exact ⟨riding_joint, standing_joint⟩

/-- The rider's actual history. -/
theorem rider_history :
    passes riding [0, 1, 2, 3, 0] = true ∧ weight crowd riding [0, 1, 2, 3, 0] = 1 := by decide

/-- Three quarters moves on by one cell, one quarter stays. -/
def slip (seen : Fin 4 → Bool) : Frame 4 where
  move := fun i j => if j = i + 1 then 3 else if j = i then 1 else 0
  denom := 4
  denom_pos := by decide
  row := by decide
  seen := seen

def slipping : List (Frame 4) := [slip (· == 1), slip (· == 2), slip (· == 3), slip (· == 0)]

/-- A leaky positive case: 81 of 256 parts of the patch make all four stops. -/
theorem slipping_joint :
    total (count slipping patch) = 81 ∧ scale slipping * total patch = 256 := by decide

theorem slipping_histories : passingHistories slipping patch = 81 := by
  rw [← total_count_eq_histories]
  exact slipping_joint.1

/-- Cell 0 splits evenly between cell 1 (say body) and cell 2 (say food). -/
def splitting : Frame 4 where
  move := fun i j => if i = 0 then (if j = 1 ∨ j = 2 then 1 else 0) else (if j = i then 2 else 0)
  denom := 2
  denom_pos := by decide
  row := by decide
  seen := fun _ => true

/-- Split with no inspection, then meet again in inspected cell 3. -/
def reunion : List (Frame 4) := [splitting, carry (fun _ => 3) (· == 3)]

/-- Both routes are counted although the merged cell forgets which was taken.
Here the full list of 64 histories is summed directly. -/
theorem reunion_joint : total (count reunion patch) = 2 ∧ passingHistories reunion patch = 2 ∧
    scale reunion * total patch = 2 := by decide

theorem reunion_routes :
    (histories 4 3).filter (fun h => passes reunion h && decide (0 < weight patch reunion h)) =
      [[0, 1, 3], [0, 2, 3]] := by decide

/-- Inspect cell 0 without moving, then mix two cells completely. -/
def lateMixing : List (Frame 2) :=
  [carry id (· == 0), ⟨fun _ _ => 1, 2, by decide, by decide, fun _ => true⟩]

def left : Field 2 := fun i => if i = 0 then 1 else 0
def right : Field 2 := fun i => if i = 1 then 1 else 0

/-- Mixing after an inspection does not undo it. The two crowds end evenly
mixed, yet all of one and none of the other passed the earlier inspection. -/
theorem late_mixing_is_too_late :
    (∀ x, free lateMixing left x = free lateMixing right x) ∧
      total (count lateMixing left) = 2 ∧ total (count lateMixing right) = 0 := by decide

/-- The mixing limit cannot be improved in general: here it is an equality. -/
theorem mixing_limit_tight :
    2 * gap (total (count [carry id (· == 0)] left)) (total (count [carry id (· == 0)] right)) =
      scale [carry (n := 2) id (· == 0)] * l1 left right := by decide

/-- Uneven amounts, even mixture, a real nonzero count: 3 units and 1 unit are
spread evenly over two cells, and the fraction passing cell 0 is one half each. -/
theorem even_mixture_example :
    total (count [carry id (· == 0)] (fun _ : Fin 2 => 3)) = 3 ∧ total (fun _ : Fin 2 => 3) = 6 ∧
    total (count [carry id (· == 0)] (fun _ : Fin 2 => 1)) = 1 ∧ total (fun _ : Fin 2 => 1) = 2 := by
  decide

/-! ## Axiom report -/

#print axioms sumOver_add
#print axioms sumOver_mul_left
#print axioms sumOver_mul_right
#print axioms sumOver_zero
#print axioms sumOver_comm
#print axioms sumOver_le
#print axioms sumOver_append
#print axioms sumOver_map
#print axioms sumOver_flatMap
#print axioms sumOver_absent
#print axioms sumOver_pick
#print axioms mem_histories
#print axioms histories_nodup
#print axioms meetsAll_iff
#print axioms finish_last
#print axioms count_ahead
#print axioms tails_ahead
#print axioms count_histories_value
#print axioms count_eq_histories
#print axioms total_count_eq_histories
#print axioms step_add
#print axioms keep_add
#print axioms count_add
#print axioms free_add
#print axioms step_scale
#print axioms keep_scale
#print axioms count_scale
#print axioms free_scale
#print axioms total_add
#print axioms total_scale
#print axioms total_le
#print axioms step_le
#print axioms keep_le
#print axioms keep_le_self
#print axioms free_le
#print axioms count_le_free
#print axioms total_step
#print axioms total_free
#print axioms all_legs
#print axioms all_histories_weight
#print axioms scale_pos
#print axioms total_count_le
#print axioms count_append
#print axioms free_append
#print axioms scale_append
#print axioms more_stops_le
#print axioms capacity_bound
#print axioms joint_le_visit
#print axioms compose_count
#print axioms l1_step_le
#print axioms l1_free_le
#print axioms mixing_limit
#print axioms mixing_limit_rates
#print axioms count_open
#print axioms mixing_limit_before_first_stop
#print axioms mixed_no_contrast
#print axioms visits_get
#print axioms same_film
#print axioms same_visits
#print axioms riding_joint
#print axioms standing_joint
#print axioms films_differ_in_histories
#print axioms rider_history
#print axioms slipping_joint
#print axioms slipping_histories
#print axioms reunion_joint
#print axioms reunion_routes
#print axioms late_mixing_is_too_late
#print axioms mixing_limit_tight
#print axioms even_mixture_example

end Theseus
