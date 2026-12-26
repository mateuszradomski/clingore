# The engine behind `clingore run`

Grounding and solving of clingo programs, designed from published algorithms and from what clingo 5.8.0 answers when it is
run. clingo specifies the input and the results. How the engine works, and every constant in it, is ours. Constants below are
*starting values* with a reason; "measure" names the experiment that may change them.

    sources ─ syntax (exists) ─ grounder ─ Step ─ solver ─ answers ─ runner ─ text / JSON
                                   └────────── names of shown terms ────┘

Rules for all parts: no recursion, no threads, no clock, no files; work comes in portions (`advance(work_max)`), so that the
runner alone deals with signals and time, and WebAssembly stays possible. Same input and options, same output. Nothing
iterates over a `Map` whose order matters.

## 1. Semantics

An *interpretation pair* `(H, T)` has `H ⊆ T`. **T is an answer when every rule holds at `(T, T)` and there is no proper subset
H for which every rule holds at `(H, T)`.** What holds at `(H, T)`:

| Construct | Holds at `(H, T)` when |
|---|---|
| `a` | `a ∈ H` |
| `not L`, `not not L` | `L` fails / holds at `(T, T)`; also for aggregates |
| `a : c` in a body | (`c` implies `a`) at `(H, T)` and at `(T, T)` |
| aggregate in a body | the relation is true for the tuples whose conditions hold at `(H, T)`, **and** for those at `(T, T)` |
| rule | (body implies head) at `(H, T)` and at `(T, T)` |
| `a` in `{a : c}`, or in a head aggregate | `c` implies (`a ∈ H` or `a ∉ T`): as the rule `{a} :- body, c` |
| bounds of a head aggregate or a choice | at `(T, T)` only: they are a constraint, and support nothing |
| disjunct `a : c` | `a` and `c` hold at `(T, T)`, and (`c` implies `a`) at `(H, T)` |

`tests/semantics/stable_by_definition.py` is this table by brute force. Against clingo, on random ground programs over four
atoms with recursion through everything: 2,500 programs with extended bodies, no difference; 12,500 with extended heads,
4. The differences found so far are defects of clingo, which we do not copy:
- Its equivalence preprocessing can add an answer: `0{b}1 :- b; #min{1,1:not not b; 3,2:b; 1,0:b}=1. 1{c; b:not c}1.` also has
  `{b,c}`, but not with `--eq=0`.
- Order of grounding: `{c}. c:c;d :- c.` loses the disjunct `c:c`; a rule can be lost if it looks at `not a` before `a` is derived.

### Answers of the oracle that surprise
| Topic | clingo 5.8.0 |
|---|---|
| Integers | 32 bits and wrap, literals too: `9999999999` is `1410065407`, `2147483647+1` is `-2147483648`, `2**32` is 0, `3**40` is 689956897 |
| Division | truncates: `(-7)/2` is -3, `(-7)\2` is -1. `-2147483648/(-1)` and `\` kill clingo (exit 136); we give the wrapped value and 0 |
| Powers | `0**0` is 1; `2**(-1)`, `1**(-1)`, `(-1)**(-3)` are 0; `0**(-1)` is undefined. `**` groups to the right |
| Precedence | minus binds tighter than any other operator, also `**`: `-2**2` is 4, and so is `-Y**2` with Y=2. `1^2&3?4` is 7. Check the parser's tree for each pair of operators against the oracle |
| Undefined | `a+1`, `1/0`, `-"x"`, `-#inf`, `\|a\|`, `~a`, `1..a`: the instance is dropped with an info, **also under `not`, and for `1/0 != 1`** |
| Minus on symbols | `-a`, `-f(1)` and even `-(1,2)`, `-()` are symbols; `-(-a)` is `a`. Constants and functions carry a sign, strings do not |
| Names | `f()` is `f`; `(1)` is 1; `(1,)` is a tuple; `()` is the empty tuple |
| Order | `#inf` < numbers < `()` < constants by bytes (`_x` < `a` < `aB` < `aa`) < negated constants < strings by bytes < functions < `#sup`. Functions: positive before negated, then arity, name, arguments from the left; tuples have the empty name |
| Pools | `r(1;2,3)` is `r(1)` and `r(2,3)`; `q(;1)` is `q` and `q(1)` |
| Intervals, pools in comparisons | "for some value", also under `not`: `not 1=1..3` and `-2 != 1..3` are true |
| `not p(_)` | there is no `p` at all: `_` is projected out before the negation. In positive literals `_` is a fresh variable |
| Assigning arithmetic | solves for **one** variable in a linear term with constant coefficients: `p(2*X+1)`, `p(3-X)`, `p(-X)`. `p(X/2)`, `p(X*X)`, `p(0*X)`, and `p(X+Y)` even with `Y=1`, bind nothing |
| Comparison chains | `1<X<3` binds X as an interval. `X<3` alone does not |
| Tuples | a set per aggregate: `#sum{1:a; 1:b}` is at most 1. Same for all `#minimize`, `#maximize`, `:~` together, by (weight, priority, tuple) |
| Weights that are no number | the tuple is ignored with an info. `#sum+` ignores negative weights, `#count{:a}` counts the empty tuple, `#sum{:a}` ignores it |
| Empty aggregates | `#min{}` is `#sup`, `#max{}` is `#inf`, the others 0 |
| `X = #sum{..}` | X takes every value the possible tuples can sum up to, also with the aggregate's own atoms recursive |
| `#minimize{0@7}` | makes a priority: costs have an entry 0 for it |
| `#show` | `#show.` or any `#show p/n` hides all other atoms; a shown term hides nothing. An atom that is shown as atom **and** as term appears twice; two terms with equal names are one, shown when either condition holds, also over several steps. Only brave and cautious consequences, and `--project=show`, still count each step's condition for itself: with the terms of a later step standing for "now, and not already before", brave can list a term twice, and cautious misses one that holds for changing reasons |
| `#external` | `[true]`, `[false]`, `[free]` or a term; anything else drops it. The last statement about an atom counts. A rule for the atom, in the same step or later, ends its being external |
| `#const` | `-c` beats `[default]`; `[override]` against `-c`, two defaults, and cycles are errors (65). `#const w=1/0` is not an error until used |
| Theory atoms | an atom without a rule for it is free: `a :- &x{1}.` has two answers. In the head it is a fact or follows its body. Unknown atoms or wrong places are errors |
| Cycles through steps | positive loops over atoms of different steps are **not** checked in clingo. Neither do we |
| Overflow of sums | clingo stops with an error (65) when the weights of a rule, or those of one literal in an objective, add up to more than 31 bits. We count in 64 bits and go on; costs above 32 bits are fine in both |
| Duplicate answers | answers are distinct on all atoms, not on what is shown: `{a;b}. #show a/0.` prints four |

## 2. The seams

`src/program`: `Step` (see `step.blood`) is all the grounder says and the solver hears. `src/aspif` reads and writes it. Contracts
that types cannot express:
- Atoms are dense from 1. All rules for an atom are in one step, unless it is external up to then. Without rules it is false,
  except external atoms and theory atoms.
- Weights in rules are not negative; bounds may be anything. The grounder removes `#min`, `#max`, upper bounds and negative weights (§4.6).
- **Every auxiliary atom of the grounder is determined by the atoms of the program**, else answers would repeat.
- Outputs are numbered over all steps. The solver answers with these numbers, the runner turns them into text through `Names`,
  and only then is a symbol written out. An answer of 100,000 atoms that `-q` hides costs nothing.
- A step after which no other comes, searched once and with options that are known, goes in through `Solver.extend_only`: only then may the solver leave
  out what the search does not need (§3.2). `Solver.extend` promises nothing and leaves out nothing.
- `solver/solver.blood`, `grounder/grounder.blood`: call order at the top of each file, asserted by a phase.

Size: a rule is 40 bytes plus 4 per literal. The largest program of `corpus/bench.txt` that has bodies (640,000 rules, 1.1 million
literals, 27 MB of `aspif`) is 30 MB as a `Step`, read once in a few milliseconds: not worth compressing.

## 3. Solver

What to be fast at, from clingo's own numbers on `corpus/bench.txt`: (a) small, hard problems, 100 to 5,000 variables and up to
180,000 conflicts, where clingo makes 150,000 conflicts per second: **6 µs per conflict** is the target; (b) large easy ones, 600,000
rules and ten conflicts, where only loading counts: **below 0.3 µs per rule**, so two passes over memory and no allocation per rule.

### 3.1 Data
Variable `v`, literal `2v+sign`, `u32`. All per-literal and per-variable tables are flat arrays.

| Table | Per | Bytes | Read in the hot loop |
|---|---|---|---|
| `value` | literal | 1 (open, true, false) | always. By literal, so no sign arithmetic and no branch |
| `reason`, `level` | variable | 4 + 4, one struct | on implication and analysis |
| `pairs`, `watch` list heads | literal | 12 each (start, length, capacity), each with a pool | once per propagated literal |
| pair | entry | 4: the other literal of a clause of two | sequentially |
| watch | entry | 8: other literal of the clause (*blocker*), clause reference | sequentially |
| clause | arena `Vec<u32>` | header 8 (size, tier, used mark, LBD) + 4 per literal | only when the blocker is not true |

- Clauses of two literals are only in `pairs`, half the size of a watch, and never move. For each literal of the trail they come first. After completion
  60 to 80 % of all clauses are such, so most propagation never touches the arena. Lists of their own: 7 % less time per propagation than among the watches.
- `reason` has two tag bits: clause, binary (holds the other literal), sum constraint, or component of the unfounded-set check.
- One arena, compacted when a quarter is waste. References are offsets, so 32 bits are 16 GB of clauses.
- Watch pool: lists double in place at the end of the pool; the holes are removed together with the arena. `Vec<Vec<..>>`
  would take 24 bytes per literal and one allocation each: 48 MB and 2 million allocations for a million variables.

Estimate for (a): 6 µs are 24,000 cycles. A conflict there means some 300 propagations, each about 8 watch entries, 2 clause
visits: 300 × (8 × 1 ns + 2 × 3 ns) ≈ 4 µs with everything in the second-level cache (a problem of 5,000 variables and 50,000
clauses is about 2 MB). Analysis and heap get the rest. So: bytes per watch and branches per entry decide, not the heuristic's cost.

Blood checks bounds. `propagate` is a leaf function on slices with an asserted relation between their lengths; look at the
remaining checks with `blood profile --static` before anything else.

### 3.2 From rules to constraints
In one pass over a step, then one over its atoms:
1. **Facts and dead bodies**: queue-based unit propagation on rules, both ways: a head whose bodies are all false is false.
2. **Bodies**: sort each body's literals, drop repeats, hash; equal bodies share a variable. A body of one literal *is* that
   literal. A body `B = l1..ln` gets `B → li` (binary) and `l1..ln → B`.
3. **Support** (Clark's completion): `a → B1 ∨ .. ∨ Bk`, and `Bi → a` for rules that are no choice. An atom with one such body
   that is no choice *is* that body's variable. This removes about half of all variables of ground programs and must happen before clauses exist.
4. **Constraints** `:- B` become the clause itself, without a variable for B unless something else shares it.
5. **Sums** stay native: `B ↔ Σ w·l ≥ k`. All weights equal: count. `k` = 1 or `k` = total: a clause or a body. Weights are cut to `k`.
   Sums over the same literals with different bounds (from `=` and `l..u`) share one record of literals and one counter.
6. **External** atom `e`: a variable without a support clause; its value is an assumption. If `e` gets rules later, its support clause comes
   then; if it is released, `¬e`. Both only add constraints, so learnt clauses survive and no guard is needed.
7. **Small counts** become clauses, one per subset, when 60 or fewer do (`small_counts.blood`). Without this ten hard
   programs with three seeds each take 1.14 times as long, and `hard_0028` 1.6 times: a watch list prunes more cheaply than a counter, and learnt clauses go through
   single clauses instead of the whole count. 600 instead of 60: no gain.

What does not have to be there is not. That is worth more than any trick in the search: `wfcgargle.lp` has 6,000 variables and not 280,000.
8. **Folded bodies** (`fold.blood`): a body that only one atom refers to, outside of components, gets no variable; the clauses of the atom name its literals, as long
   as that makes no more clauses. `h ← x,y` and `h ← z` become `¬h ∨ x ∨ z`, `¬h ∨ y ∨ z`, and one clause per rule. Frame axioms are like that: the asprilo program has
   31,000 variables and not 91,000. 26 programs with four seeds, geometric mean: 0.67 instead of 0.79 s.
9. **Excluded atoms**: with `:- a.` the rules for `a` are constraints themselves.

And if the step is the only one (`extend_only`, `derived.blood`):

10. **Derived atoms**: what no constraint, choice, cost or option looks at is no part of the search. Its rules say what it is once there is an answer; only those that outputs
    depend on are kept, and from the second answer on only those are looked at again whose sources have changed (`derived_changes.blood`).
11. **Upper atoms**: of an atom that only constraints look at, and only without `not`, it is enough that it is not false when a rule derives it. So it gets one direction
    of its rules, no support, and no loop clauses. The search may then find one answer several times, with different upper atoms, so this needs a search for one
    answer, for better and better ones, or for consequences. Answers show such atoms by their rules, too.

Eliminating variables by resolution (Eén & Biere 2005) finds next to nothing after that: 0 to 14 % more variables, 30 % in one program, measured on eleven of `bench.txt`.

Reason for doing sums natively and not by translation to clauses: a sum over 1,000 literals with bound 500 needs 10^5 to 10^6
clauses, or a 12 KB record.

### 3.3 Sum constraints
Record: literals and weights by falling weight; `max` = weight of what is not false, `sum` = weight of what is true. Occurrence
list per literal: (constraint, weight), 8 bytes. On assigning `l`: adjust; if `B` is true and `max − k < w` for the largest open
weight, those literals are implied; if `sum ≥ k` or `max < k`, B is. A cursor into the sorted weights avoids scans. Undo on
backtracking goes through the same occurrence lists.
Counters cost a memory write per occurrence and assignment; watching sums (enough literals to cover `k + largest weight`) pays when `k` is far below the
total. Start with counters: grounded sums have few literals (sudoku, queens: 9 to 30). Then for `at most one` over many literals add the
watched form if `hard.txt` shows it. Reasons are computed on demand from the trail position: true (or false) literals before the
implication, largest weight first, until they suffice; that gives short clauses.

Bounds that are decided on level 0 make most of this needless (`trim_sums.blood`). A sum that must not reach its bound only looks at literals that become true, one that must
reach it only at those that become false; of all decided bounds only the highest that holds and the lowest that is refused stay. If a refused bound leaves room for
one literal, that literal alone is the reason, kept like that of a clause of two. A new bound brings everything back. A conflict of the magic square in `bench.txt` costs
15 µs instead of 23.

### 3.4 Search
CDCL (Marques-Silva & Sakallah; Eén & Sörensson 2003): first unique implication point, clause minimization with an explicit stack,
literal block distance (Audemard & Simon 2009).

- **Shorter clauses** (`shrink.blood`): all literals that a learnt clause has of one level give way to the one that implies them, if what else that takes follows from the clause
  (Fleury & Biere 2021). Clauses of `ae-fire.lp` have 230 literals instead of 930, those of `sudoku.lp` 14 instead of 25.

- **Decision**: exponential VSIDS in a heap with four children of (score `f64`, variable), decay 0.9; 0.95 left one more program unsolved. ASP programs have decisions
  that matter (choices) and many derived atoms; scores find them, a static preference is not needed.
- **Phase**: true at first. A true atom of a choice implies more than a false one, and with false ones twice as many of the
  satisfiable programs stayed unsolved. Objective literals: the cheap sign. Then the *target* (Biere & Fleury 2020): the longest assignment
  without a conflict since the phases were last set anew, and saved phases for what it lacks. In both modes: 0.76 instead of 1.26 s on 26 programs with four seeds; in the stable
  mode only, as the authors have it, 0.98. When the mode changes, all phases are set anew every second time,
  to false and to true in turn, because the saved ones may keep the search in a region without answers.
- **Two modes in turns** (Oh 2015): *focused*, restarts when the short average of LBD (32 conflicts) is above 1.1 times the long one (8,192), and
  *stable*, restarts by reluctant doubling with unit 1,024. One finds refutations, the other answers. Turns are measured in
  *work units*, not conflicts: 20 million at first, then doubled after each pair, so each mode gets half the time whatever the instance. That is our portfolio on one thread:
  same clauses, same memory, no second copy. Two complete solvers in turns would halve speed and fill the cache twice; rejected.
- **Restarts** keep the decisions that would be taken again (van der Tak, Ramos & Heule 2011).
- **Clause database**: LBD ≤ 2 stay for good; LBD ≤ 4 stay while used since the last reduction; of the rest the worse two thirds go
  (by LBD, then size, then age). Reductions come after 1,800, 2,100, 2,400, .. more conflicts: the database then grows with the square root of the number of conflicts, as does the
  time per conflict.
- **Watches**: a clause of more than a few literals remembers in its header where its last search for a new literal ended. A search that finds a
  *true* literal moves nothing and only makes it the blocker: 8 % less time per conflict.
- **Determinism**: ties by index; `Options.seed` only changes the first scores by less than one step. Seeds from `SEED_HURRIED` (1,000,000) on make cores,
  reductions and vivification happen almost at once, so that tests with small programs reach them.

Work unit: one watch entry or one occurrence. `advance` checks the budget once per decision and per conflict, never inside `propagate`.

**Heuristic directives**: `(level, score)` is the heap key; `level`, `sign`, `factor`, `init`, `true`, `false` follow the guide, and act while their condition holds. The heap
compares levels only if the program has such directives (one flag, two instances of the compare function).

**Inprocessing**: vivification of learnt clauses with LBD ≤ 4 after each reduction, with 10 % of the work (`vivify.blood`), and dropping what
level 0 has decided. No probing, and no elimination of variables (§3.2).

**What it amounts to**, whole programs, one core, against clingo, geometric mean: 8.1 times as fast on the 23 programs of `bench.txt` (seed 0), and 4.2 times on the 33 of
`hard_quick.txt`, where all are done within 10 s and clingo leaves 11 undone. The solver alone, 24 programs with eight seeds: 0.57 s.
Seeds matter: with seeds 0 to 3 the solver's part of the gain on `bench.txt` over the version before was 1.40, 1.35, 1.62 and 2.01.
Tried without gain since clauses are short and phases aim at a target: any other pace of restarts, turns or reductions, more or less vivification, LBD 3 for good, clauses of two
literals in the minimization, reason-side bumping, a new target after each answer or every 4,096 conflicts, false as the first phase; `--opt 3`, `--lto full` and `--pgo` (1 %).
Not built: chronological backtracking (Nadel & Ryvchin 2018). Jumps over more than 50 levels undo 5 to 40 % of all literals in programs with long trails and many conflicts,
up to 74 % in some with few, so it may pay there; but then levels on the trail are out of order, which sums, sources and explanations rely on.
What stays: `hard_0028`, a long proof, takes 6 to 27 s over four seeds, clingo 13; `GHZ_d4_n4_0.lp` about 20 against 13; satisfiable programs like `sudoku.lp` with a magic square,
`graceful-graphs-0044.lp` and `ae-fire.lp` vary several times with the seed.

### 3.5 Unfounded sets
Only positive cycles need more than completion. Tarjan's algorithm (iterative) over atoms → positive body atoms; programs
without a cyclic component skip all of this at no cost. For cyclic components keep a compact graph: atoms, bodies, edges inside the component as flat
arrays with `u32` offsets. A step's components never reach into other steps (§1).

*Source pointers* (Simons, Niemelä & Soininen 2002): every atom that is not false has one body as its source, chosen so that sources have no
cycle. For a body, count the component's atoms that still lack a source; for a sum body, the weight that is outside or already
founded has to reach `k`. When a source body becomes false: atoms that depended on it lose theirs, in a worklist; each looks for
another body whose count is 0; what remains is unfounded.
Per assignment the hot loop reads one array: `is_source[body]`. Only a false *source* body costs more.

An unfounded set U gives, for a ∈ U, the clause `¬a ∨ (external bodies of U)` (Lin & Zhao 2004; Gebser, Kaufmann & Schaub 2012).
Learn it for the first atom that is true, else imply the atoms one by one with a lazily built reason; the external
bodies are stored once per U. The check runs after propagation has reached its fixpoint, before any decision, because an unfounded
atom found late costs a whole subtree. The 22,000-node components of `1-1_1-2.lp` show why the check must be incremental: a full pass
per decision would be 13,000 × 22,000 × 2 ns ≈ 0.6 s.

### 3.6 Disjunction
Head-cycle-free components (no two head atoms of a rule in one component; Ben-Eliyahu & Dechter 1994): *shifting*, `a|b :- B` gets a support variable per
head atom, `B ∧ ¬b`. Then all of the above holds.

Other components stay in the shifted form too, and there the source pointers treat a disjunctive body as one node for all its heads (a *joint* node), so
that they never call founded atoms unfounded. What they miss needs a minimality check, which is a search of its own (the problem is one level up in the polynomial hierarchy).
For a component C and a total assignment T of it, ask a second solver for a non-empty `U ⊆ T ∩ C` that is unfounded: a variable `u_a` per atom; for every rule with head atoms in C and
its body true: some `u` of the head → another head atom is true outside of U, or a positive body atom is in U; sum bodies as
native sums over `not u`. T is passed as **assumptions** over the checker's copy of the literals, so that the checker is built once and keeps what it learns. If it finds U, its loop
clause goes into the main solver; if not, T is an answer. (Leone, Rullo & Scarcello 1997; Koch, Leone & Pfeifer 2003.)
Run it on total assignments only, after source pointers over the shifted program found nothing. Partial checks are sound but cost a search each; add them if corpus programs
show more than ten rejected candidates per answer. The checker is a `Solver` value without unfounded sets, so no recursion arises.

### 3.7 Optimization
Costs: per priority a sum over literals, made non-negative by flipping literals and an offset, `i64`. Lexicographic: highest priority first.

- **Descending**: each answer tightens `cost < best`, one native constraint over all priorities, compared lexicographically. It
  gives answers at any time and is best with few or diverse weights.
- **Core-guided**: assume all objective literals of the current priority cheap; every core raises the lower bound; relax it
  with a counting constraint that is extended on demand (OLL; Andres et al. 2012, Morgado et al. 2014), heavy literals first
  (stratification). Best with many equal weights, where descending ends in a pigeonhole proof.

Neither wins in general, so **both take turns** in one solver, on equal work: 4 million units at first, half as many again after each pair. Descending gives upper bounds,
cores lower ones, equality ends the search. Sharing clauses is sound because what cores assume are only *assumptions* and their counters
definitions, while the upper bound is a constraint under an activation literal that stays assumed until the optimum is known.
Several answers of one cost never appear: with `-n 0`, each printed answer is better than the one before.

- All costs are assumed avoided *at once*, on one level, and not by one decision each: a program can have 100,000 of them.
- The sums of new cores wait until no core has been found for a quarter of a turn: cores that share no literal come first, and each pays off alone.
- Weights at least half as large as the largest one left are assumed together (stratification by size, not by value).
- A core is assumed again, last literal of the trail first, for as long as it gets smaller that way.
- When a priority is done, "it costs no more than that" is assumed for the following ones.

- `AllOptimal`: after the proof, fix `cost ≤ optimum`, drop the activation literal, enumerate. `WithinBounds`: only the fixed bound. `Ignore`: no objective.
- Default number of answers: 1 without objective, all (that is, until the optimum) with one. Without the proof, exit 10, not 30.

### 3.8 Enumeration, projection, consequences
- **Enumeration without memory**: after an answer, flip the last decision and mark its level as a floor; backjumps stop at the floor, and a literal that would be
  asserted below it is implied at it. 10^6 answers leave no trace (Gebser et al. 2007). Restarts only above the floor.
- **Projection** (Gebser, Kaufmann & Schaub 2009): after an answer, go back to the assumptions and decide the projected atoms as the answer has them, and nothing else; then floor
  and flip among these. The search for the next answer is an ordinary one below that floor, without any order of decisions. For
  `Outputs`, the projected variables are the conditions of outputs; a condition of several literals gets a body variable. Only on demand: without the option, answers
  that look alike are printed as often as there are, like clingo's.
- **Brave**: after an answer, require some output not seen so far (one clause with an activation literal, replaced each time).
  **Cautious**: require some output of the current set to be false. Unsatisfiable means done; so at most as many answers as outputs. Each event reports the whole set and how many outputs are still open. Decisions prefer the
  sign that changes the set. With an objective, `AllOptimal` finds the optimum first and then collects over optimal answers; `Optimum` reports the last answer, as clingo does with a warning.

### 3.9 Assumptions and steps
Assumptions are the first decisions, one level each. The very first one is the literal that is always true: so there is a level under the first real
decision, and enumeration can turn that one over without making it a fact. A conflict that involves only them ends the call as unsatisfiable, not the program. External
values, activation literals, and `Step.assumptions` are assumptions. So **nothing learnt is ever invalid** and an incremental search starts with all it knew:
learnt clauses, scores, phases. Adding a step: backtrack to level 0, extend all tables, convert the step alone.

## 4. Grounder

A program passes through these forms; each has a type of its own, so that later parts cannot meet what earlier ones removed:

    tree ─ lower ─ SourceRule ─ normalize ─ NormalRule ─ plan ─ RulePlan ─ instantiate ─ Step
                   as written,   no pools, _,  operations   rows of relations   finish: outputs, costs,
                   sorted out    intervals, chains  over registers              externals, projection

### 4.1 Symbols and tables
A symbol is a `u32`: small numbers are *in* it, everything else is an index into a table where equal terms are one entry. So equality and
hashing look at one word, and the order (§1) is walked only for `<`, `#min` and `#max`, with a stack of its own. Texts are interned once
and written out on output only.

A *relation* is the table of the possible atoms of a predicate, row by row, with a hash table against repetitions. Rows are only added, so
*old*, *new* and *all* of semi-naive evaluation are three row numbers, and an index is
extended when a plan needs it. It is made for one list of *places*, which are columns or arguments within the terms of a column: for `at(pos(X,Y),T)` with
X known, the index is on the first argument of `pos`. Each group of rows with equal values knows its first and its last row, so that a search for new rows
ends at once where there are none. An atom is a fact, or has a number for the solver; facts get none, since rules leave them out.

### 4.2 From tree to normal rules
Lowering reads the flat tree in a loop. Then, in this order: constants are replaced; pools multiply rules, or elements within a set;
intervals become variables with a `range` goal; arithmetic in positive literals becomes an equation, solved when it is linear in one variable
and occurs with one factor; chains become single comparisons. Rules of clingo that are easy to miss, all with a case in `tests/grounder`:
- A variable is global if it was so before pools were taken apart (`NormalRule.shared`).
- `{a(X) : c(X)} :- B` with one element is `{a(X)} :- B, c(X)`. Its X then meets an X in a set of B by accident; we do the same
  (`restrict_sets_to_moved`). Choices whose conditions depend on what they choose are split into one rule for each element, too.
- Bounds of a choice support nothing: they are a constraint of their own (`NormalHead.Bounds`), over all elements.
- A term that can never have a value drops its rule before safety is checked, but not the rules of other pool alternatives.

**Projection**: `not p(X,_)` looks at an internal predicate `p` without that column, whose rule is ground whenever some rule needs it. Positive
atoms with `_` use it as well when the body joins several atoms or the head has a set: `:- p(_,D1), p(_,D2), D1<D2` has as many instances as
there are pairs of D, not of atoms. One atom alone would only get more rules. Not in incremental programs: it is filled anew in each step.

**Safety** is planning: what cannot be ordered is unsafe. Comparisons leave ranges to variables (`bounds.blood`): linear inequalities are
propagated until nothing changes, and a contradiction makes all of their variables safe, as in clingo.

### 4.3 Components
Tarjan's algorithm without recursion, over predicates with positive and negative edges, then again over positive ones. Rules run component by component. For
`not p(t)` with `p` complete, a missing atom makes it true and a fact false. While `p` is open, the atom gets a number in advance and stays in
the rule; if it is never derived it has no rule, which means the same.

### 4.4 Plans and frames
A plan is a list of operations over registers (`scan`, `probe`, `lookup`, `compare`, `calculate`, `range`, `unpack` ..), and a frame runs it in
one loop: enter an operation, or step back and ask for its next match. That needs no recursion, allocates nothing per row, and can stop
between any two rows. Planning happens when a component starts, when all sizes below it are known. In a recursive
component each rule has one plan for each goal that may be the new one. What keeps the number of rows small:
- **Order** (`order_goals`, `search_order`): the next goal is the one with the fewest expected matches (rows divided by the distinct values at the bound
  places), tests as soon as their inputs are bound. If that looks at 2,000 rows or more, other orders are tried by branch and bound, with a limit
  that grows with the rows at stake; another order is taken only if it promises 30 % less, because the numbers are estimates.
- **Equations** (`patterns`): from `S = f(X,Y)` the goals that contain S know its shape, and are found by X or Y before S is known. `Z = X2-X1` with
  two of the three known gives the third, if an atom or an interval confirms it. The *safety* check does not know these ways, so what is unsafe stays so.
- **Known terms** (`Planner.recall`): a term that a goal has matched is in a register already, and is not built again.

### 4.5 Sets, conditions, and rules that wait
An aggregate or a conditional literal is a `special` operation: the frame stops, and the `Evaluator` runs the plans of the elements for the
current values, collects tuples (`Collector`), and answers with literals, one solution for each value if the aggregate assigns.
- **Equal values, one set** (`remembered.blood`): matches that agree on all that the set depends on share its solutions. Without this,
  `:- p(X,Y), #count{Z : p(X,Z)} > 1` is quadratic in time and size. It gives up after 64 values without a repetition.
- **Assigned sums** (`reach.blood`): the values found so far as a sorted list, merged with its copy shifted by each weight, and as one bit for each
  number once that is smaller. n equal weights take log n shifts. The rules for a value are written when it is its turn, because there can be millions.
- **Sets that depend on the head's component** cannot be written while the component grows. Such a rule runs without the set and
  remembers its matches. After each round the sets are only asked whether they *can* hold (`Certainty.Growing`), which derives atoms but
  writes nothing; when nothing is new, all matches are written (`Certainty.Recursive`). From the second time on, a match is asked only if a new row
  has the values of the match in an atom of the set (`matches.blood`): the new rows are looked up in an index of the matches. The other way round,
  asking each match for new rows, costs as much as it saves.

**Portions**: rows, tuples and the items of sums count as work. Within one rule, collecting a set, the head's set, finding the values
of a sum and writing them can be left and entered again. Not interruptible: reading and planning, one disjunction or conditional literal, the outputs at the end of a step.

### 4.6 What the solver receives
| Program | Step |
|---|---|
| tuple with several conditions | an auxiliary atom with one rule per condition |
| `Σ ≤ u` | `not (Σ ≥ u+1)` when the aggregate is not recursive |
| `Σ ≠ k` | two rules for an auxiliary atom, `≥ k+1` and `≤ k−1` |
| negative weight, not recursive | `−w·l` as `w·(not l)`, bound + w |
| `#min`, `#max` | disjunction or conjunction of tuple atoms, by value |
| recursive and not monotone | monotone sums with a complement `b̄` for each such atom `b`, which behaves like `not b` once the aggregate `x` is true in T: `b̄ :- not b.  b̄ :- x.  b ∨ b̄ :- not not x.` (Alviano, Faber & Gebser 2015) |
| `{a:c} = n :- B` | choice rule per atom with `B, c`; constraint on the bounds |
| disjunct `a : c` | auxiliary `d` in the head; `d :- a, c.  a :- c, d.  :- not c, d.` Instances with the same atoms share one `d` |
| `X : c` shown | output with condition, an auxiliary atom if there are several |

Conjunctions, disjunctions and sums that were written once in a step are used again. The rows for heads, disjuncts and complements are checked by the test of §1.

### 4.7 Steps, theories, text
A term that an earlier step shows gets a new output for "the new condition, and none of the earlier ones" (`Ground.output_terms`).
`begin(parts)` grounds instances of `#program` parts; relations stay, and a step may not add rules to atoms of an earlier one, except external ones.
Theory atoms are checked against their `#theory`, operators are ordered by its priorities, and terms, elements and atoms are shared by hash.
**`--text`** is written from the finished step: atoms that only stand for a condition or a sum are put back where they are used, others get a name.
Its text is not clingo's, but means the same.

### 4.8 Known differences from clingo
- Its defects with recursion are not copied: rules lost because a condition in a head, or an aggregate, was looked at before its atoms were
  derived, as in `2 {r : p; p}.`, where it finds `p` too few before it looks at `r : p`, and misses the answer `p r`; `r ; p(1;X) : d(X)`, where only the first instance has both atoms; "redefinition of atom" in steps for what is not a new rule.
- `s(X+Y); s :- Y = 3..1.` is unsafe in clingo. Here the empty range binds X, because the calculation of a head with several atoms stands in the body.
- A `:~` whose body turns out to be false while we ground makes no priority, so we say `SATISFIABLE` in some programs where clingo says `OPTIMUM FOUND`
  with costs of 0.
- `4 < {a;b}` in a head can never hold: clingo then derives none of its atoms, we derive them and forbid the body. The answers are the
  same, but recursion through such a rule may end only in clingo.

## 5. Runner

- **Options**: number of models, `-c`, `--outf=0..3`, `-q`, `-V`, `--stats`, `--time-limit`, `--opt-mode` with bounds, `-e`, `--project`, `--text`, `--mode`, `-W`, `--help`, `--version`. A known option that only tunes clasp's search: ignored, said once
  on stderr. Unknown options, bad values, repeated single options: exit 1. Input with `asp 1 0 0` at its start is `aspif`, whatever the mode (`--mode=clasp`).
  Outputs of one text are then one, as in clingo; with `--mode=clasp`, and in incremental `aspif`, which clingo only reads in that mode, each is shown for itself.
- **Loop**: ground, extend, begin, advance in portions of 10^6 units (some ms); between portions look at the signal flag and the clock. Answers are written as they come, value by value, through one buffer, flushed before
  every wait for more than a portion.
- **Text**: `Answer: n (Time: ..)`, atoms on one line, `Optimization: ..`, `Consequences: [sure;open]`; at the end the verdict, `Models : n+` (with `+` unless exhausted), `Optimum`, `Optimal`, `Optimization`, `Calls`, times. **JSON**: keys as in clingo, `Costs`,
  `Consequences: {True, Open}`; messages never go into it (clingo mixes them in when stderr is the same file).
  With `--opt-mode=optN` the optimum is printed when proven and again as the first of the optimal answers; `Models` counts both, `Optimal` does not.
- **Exit**: 10 found, 20 none, 30 found and exhausted, or optimum proven; +1 when interrupted (1 without an answer, 11 with one); 65 errors in the program; 1 bad usage. `--text` and `--mode=gringo`: 0.
- **Signal, time limit**: `Solver.stop`, then the summary with `INTERRUPTED : 1` or `TIME LIMIT : 1`, last answer included.
- **WebAssembly**: `npm/runner` calls `run_alone` with layers made of functions of JavaScript for files, streams and clock. It is a package of its own, because these functions are undefined symbols. `npm/compare.js LIST..` compares the module with
  the native program: all output has to be the same, but for times.
- **Incremental mode**, from the guide: step 0 grounds `base` and `check(0)`, step t `step(t)` and `check(t)`, with `query(t)` true and `query(t−1)` released; solve after each; stop after `imax` calls, or after at least `imin` calls when the result is `istop` (`"SAT"` by default). All steps go
  into one solver. Learnt clauses stay valid (§3.9), and in planning problems most of them speak about early time points, so keeping them is the point of the mode.

## 6. Testing

1. **By definition**: `stable_by_definition.py`, today against clingo, from S2 on against `clingore run` (`aspif` through clingo's grounder first, whole programs from G3 on). 10,000 programs per change of solver or translation.
2. **In Blood** with `verify.property`: random `Step`s, all answers of the solver against a loop over all subsets with the table of §1 (up to 10 atoms); costs, projections, consequences computed from that same list. Shrinks to a small program.
3. **Invariants on demand**: a checker called by tests after each `advance`: watches, counters against recomputation, sources without cycle, every learnt clause implied (for small programs, by enumeration), every answer again checked rule by rule.
   `random_programs.py` (options, exit codes) and `random_steps.py` (incremental programs) in `tests/semantics` compare with clingo, `CLINGO=path`;
   where the two differ in an incremental program, the definition decides. `random_joins.py ORACLE BINARY SEED COUNT` grounds joins with equations, nested terms and
   comparisons; the oracle may be an older clingore, because clingo calls some programs unsafe that we accept (§4.8).
4. **Independence**: same answers as a set for any portion size, seed, order of rules, and names; `verify.spec` for the phases: extend, begin, advance, stop in any legal order equals solving from scratch.
5. **Grounder**: `tests/grounder/answers.txt` has what clingo answers to 330 programs of one line, one for each thing that surprised us; `cases.py` asks
   it again. Random programs against themselves with every rule written out for all values, in other orders and portions, through `--text`, and in steps.
6. **Corpus**: `tools/compare.py` on `unit.txt` (`--all`), `examples.txt`, `public_dev_900.txt`; speed on `bench.txt` and `hard.txt`. No test looks at an order.
7. **aspif**: `tests/corpus/ground.py`, then `CLINGORE_ASPIF=dir blood test --release tests/aspif_tests.blood`: all 1,068 programs of `unit.txt` that clingo grounds come back unchanged.

## 7. Modules

| Directory | Files | Lines | Owner |
|---|---|---|---|
| `src/program` | `step` `builder` `literal` `codes` `theory` `names` `merge_outputs` | 560 (done) | architect; change only by agreement of both |
| `src/aspif` | `reader` `writer` | 500 (done) | architect |
| `src/solver` | `solver` `options` (seam) `drive` (main loop) `pace` (when to restart, reduce, change the mode) | 630 | solver |
| | `search` `lists` `clauses` `propagate` `analyze` `minimize` `shrink` `order` `target` `vivify` | 1,690 | solver |
| | `program` `truths` `bodies` `body_table` `complete` `fold` `small_counts` `derived` `derived_changes` | 1,730 | solver |
| | `sums` `trim_sums` `explain_sums` | 560 | solver |
| | `components` `build_founded` `founded` `unfounded` (sources, loop clauses) | 740 | solver |
| | `minimality` (disjunction) | 300 | solver |
| | `costs` `cores` | 460 | solver |
| | `enumerate` `consequences` `hints` `acyclic` | 580 | solver |
| `src/grounder` | `grounder` `files` (seam) | 260 | grounder |
| | `symbols` `arithmetic` `symbol_text` `slots` `collector` `relation` `index` | 1,030 | grounder |
| | `read` `program` `rules` `lower_terms` `lower_rules` `lower_statements` `constants` | 1,480 | grounder |
| | `normal` `normalize` `normalize_terms` `normalize_heads` `check` | 1,270 | grounder |
| | `components` `plan` `planner` `order_goals` `search_order` `patterns` `bounds` `rule_plan` | 2,020 | grounder |
| | `frame` `ground` `instantiation` `matches` `evaluator` `remembered` `conclude` `finish` | 2,070 | grounder |
| | `emitter` `weights` `measure` `reach` | 880 | grounder |
| | `theory` `theory_rules` `theory_atoms` `text` | 1,300 | grounder |
| `src/run` | `run` `options` `text` `json` `incremental` `signals` | 900 | runner |

About 15,000 lines; binary below 2 MB.

## 8. Work packages

Each ends with `blood check`, `lint`, `test --release` clean and its criterion met. S and G are independent; `aspif` stands between them until R1.

| | Package | Accepted when |
|---|---|---|
| S1 | assignment, clauses, propagation, analysis, order, restarts; completion of normal rules, choices, constraints; enumeration | tight programs of test 2 agree; every tight `unit.txt` program without sums agrees with `--all`; 100,000 conflicts/s on `sudoku.lp` |
| S2 | sums, unfounded sets | test 1 without disjunction: no difference in 10,000; `1-1_1-2.lp` solves in 0.1 s after loading |
| S3 | descending, `--opt-mode`, projection, consequences | costs and sets as clingo on `examples.txt`; test 2 for each mode |
| S4 | disjunction: shifting, then minimality | test 1 complete: no difference but those of §1 |
| S5 | steps, externals, assumptions, heuristics, edges | test 4; incremental `aspif` of the examples |
| S6 | cores and taking turns; clause tiers, modes, vivification, each kept only if it wins on `hard.txt` | no slower than clingo in the geometric mean over `bench.txt` and `hard.txt`, one thread |
| G1 | symbols, lowering of terms and rules, constants, safety, plans, execution; facts and normal rules | `--text` facts of stratified programs as clingo's; the verdict (error or not) as clingo's on all of `unit.txt` |
| G2 | negation, recursion, choices, pools, intervals, `#show`, simplification | through `clingore run --mode=gringo` into clingo: the same answers on `unit.txt` programs without aggregates |
| G3 | aggregates, conditions, `#minimize`, head aggregates, disjunction | test 1 with whole programs; `unit.txt` complete but for theories |
| G4 | theories, externals, parts, incremental mode, `--text` | `examples.txt` |
| G5 | speed: join order, indices, memory | grounding time at most clingo's in the geometric mean over `bench.txt` |
| R1 | options, text, exit codes; as soon as S1 and G1 are there | `compare.py` runs; option tests against the oracle |
| R2 | JSON, limits, signals, incremental loop, statistics | `compare.py` on `examples.txt` and `public_dev_900.txt`: no difference left unexplained |

## 9. Risks

1. **Pigeonhole-like proofs** in optimization: one bound per priority is weak. The answer is S6, not a faster loop.
2. **Order inside a component** (4.3): clingo itself is order-dependent there. We decide late; that keeps more rules, never fewer answers.
3. **Assigning aggregates** with many distinct weights have exponentially many sums, in clingo too. Work portions keep it interruptible; memory needs a limit with a clear error.
4. **Complements in recursive aggregates** may make components that are not head-cycle-free, which S4 must solve before G3 can be accepted in full.
5. **Bounds checks** in `propagate` might cost 10 to 20 %. Measure at S1, before the design of data is fixed.
