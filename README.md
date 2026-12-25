<h1>
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="assets/logo-dark.svg">
    <img src="assets/logo-light.svg" width="423" height="120" alt="clingore">
  </picture>
</h1>

Runs, lints and formats [clingo](https://potassco.org/clingo/) programs (`.lp`). One small binary, written in
[Blood](https://blood-lang.org/) from the grounder up, with no third-party dependencies.

```sh
clingore run queens.lp -c n=8 0     # as clingo would: same options, same output
clingore lint                       # look for mistakes
clingore format --write             # one layout for all files
```

```prolog
% before
{assign(N,C):color(C)}=1:-node(N).
reachable(X,Y):-edge(X,Z),reachable(Z,Y),not blocked(Z,Y),X!=Y,weight(X,Z,W),W<=limit.
#minimize{C@2,N:assign(N,C);W@1,X,Y:edge(X,Y),weight(X,Y,W),assign(X,C),assign(Y,C+1)}.

% after
{ assign(N, C) : color(C) } = 1 :- node(N).
reachable(X, Y) :-
  edge(X, Z),
  reachable(Z, Y),
  not blocked(Z, Y),
  X != Y,
  weight(X, Z, W),
  W <= limit.
#minimize {
  C@2, N : assign(N, C);
  W@1, X, Y : edge(X, Y), weight(X, Y, W), assign(X, C), assign(Y, C + 1)
}.
```

## Run

```sh
clingore run a.lp b.lp              # ground and solve; `-` or no file reads stdin
clingore run --mode=gringo a.lp     # only ground, to aspif; `--text` for people
clingore run --mode=clasp a.aspif   # only solve
clingore run --help
```

`clingore run` is a port of clingo 5.8.0, that is of gringo and clasp, not a wrapper around them. It takes clingo's
options, prints what clingo prints, and ends with its exit codes: 10 with an answer, 20 without one, 30 when all were
found, 65 for an error. It keeps clingo's bugs as well, so that a program does not change its meaning with the tool. See
[Compared to clingo](#compared-to-clingo) for what differs.

## Lint and format

```sh
clingore format                     # check every .lp file below here, show a diff
clingore format --write src a.lp    # format in place
clingore format - < a.lp            # stdin to stdout
clingore format --stdin-file-path src/a.lp < src/a.lp    # for editors
clingore lint                       # look for mistakes in every .lp file below here
clingore lint --stdin-file-path src/a.lp < src/a.lp      # for editors
```

| Exit code | Meaning |
| --- | --- |
| 0 | Everything is formatted (or `--write` made it so), and lint found no errors; warnings are fine |
| 1 | A file needs formatting, has an error, or cannot be read |
| 2 | The command line or the configuration is wrong |

Directory searches skip hidden directories, `node_modules` and symbolic links.

### From JavaScript

`npm/` is a package for Node with clingore as WebAssembly, a download of 0.6 MB. It takes strings and reads no files:

```js
import { format, lint } from '@mradomski/clingore'

format('a:-b,c.') // 'a :- b, c.\n'

// A part of a program, as in a template. What it lacks may be in the other parts, so that is not reported.
lint(template).diagnostics

// All that clingo gets, put together. Also finds predicates that nothing defines or uses.
lint(parts.join('\n'), { isWholeProgram: true }).diagnostics
```

Each diagnostic has `severity`, `category`, `message`, `hint`, `line`, `column`, and `text`, which is what `clingore
lint` prints. `format` throws a `ClingoreError` with `diagnostics` when the source does not parse. When a whole program
cannot be judged, `programObstacle` says why. No `clingore.json` is read; the options have the same names:
`format(source, { lineWidth: 100 })`, `lint(source, { rules: { unusedVariable: 'off' } })`. `path` names the source in
messages. `npm/index.d.ts` has the types.

The solver is a module of its own, and only those who import it load it:

```js
import { run, solve } from '@mradomski/clingore/run'

solve('1 { a(1..n) }. #minimize { X : a(X) }.', { arguments: ['-c', 'n=3', '--time-limit=10'] })
// { isSatisfiable: true, isComplete: true, answers: [..., { atoms: ['a(1)'], costs: [1] }], messages: '' }

// The command line. Files come from `files`, also those that are included.
run(['queens.lp', '0'], { files: { 'queens.lp': source } }) // { exitStatus, output, messages }
```

`solve` looks for one answer unless `arguments` says otherwise (`'0'`: all), and throws a `ClingoreError` with clingo's
messages when the program is wrong. Both block until they are done, so give a `--time-limit` or use a worker. Each run
has up to 4 GB of memory. It prints exactly what the binary prints, only the times are others. `npm/run.d.ts` has the
types.

## Configure

The nearest `clingore.json`, from the working directory upwards. Flags win over it. These are the defaults:

```json
{
  "formatter": {
    "lineWidth": 80,
    "indentWidth": 2,
    "indentStyle": "space"
  },
  "linter": {
    "rules": {
      "unsafeVariable": "error",
      "unusedVariable": "warn",
      "undefinedPredicate": "error",
      "mismatchedArity": "error",
      "unusedPredicate": "warn",
      "unusedDeclaration": "warn",
      "duplicateLiteral": "warn",
      "contradictoryLiteral": "error",
      "selfComparison": "warn",
      "circularRule": "warn",
      "endlessRecursion": "error",
      "duplicateStatement": "warn",
      "unboundedAggregate": "error",
      "globalTuple": "warn",
      "mergedWeight": "warn",
      "impossibleCalculation": "error",
      "emptyInterval": "warn",
      "overflowingNumber": "error",
      "symbolAsNumber": "warn"
    },
    "programs": []
  }
}
```

A rule can be `off`, `warn` or `error`.

### Programs

A predicate can be defined in another file, so clingore only looks for all missing ones where it knows which files
clingo gets together. Each entry of `programs` lists the files of one program:

```json
{ "linter": { "programs": [["rules/main.lp", "templates/**/model.lp"], ["tools"]] } }
```

Entries are files, directories or patterns, relative to `clingore.json`: `*` stands for anything within a name, `**` for
any number of directories. Linting one file of a program reads the others too, but reports only what you asked for.
What a program gets from elsewhere, say from facts that a script generates, is declared with
clingo's own `#defined address/3.`

A program is not judged when some of it cannot be known: a file does not parse, has a `#script`, or
includes a file that is not listed. The output says so.

## Lint rules

| Rule | Finds |
| --- | --- |
| [`unsafeVariable`](#lintunsafevariable) | Variables that clingo refuses as unsafe |
| [`unusedVariable`](#lintunusedvariable) | Variables that occur only once |
| [`undefinedPredicate`](#lintundefinedpredicate) | Predicates that nothing defines |
| [`mismatchedArity`](#lintmismatchedarity) | `p(X)` in a file that only defines `p(X, Y)` |
| [`unusedPredicate`](#lintunusedpredicate) | Predicates that nothing uses or shows |
| [`unusedDeclaration`](#lintunuseddeclaration) | `#defined` for a predicate that nothing uses |
| [`duplicateLiteral`](#lintduplicateliteral) | `a :- p(X), q, p(X).` |
| [`contradictoryLiteral`](#lintcontradictoryliteral) | `a :- p(X), not p(X).` |
| [`selfComparison`](#lintselfcomparison) | `X < X` |
| [`circularRule`](#lintcircularrule) | `p(X) :- q(X), p(X).` |
| [`endlessRecursion`](#lintendlessrecursion) | `p(X + 1) :- p(X).` |
| [`duplicateStatement`](#lintduplicatestatement) | The same rule twice in a file |
| [`unboundedAggregate`](#lintunboundedaggregate) | `:- { p(X) }.` |
| [`globalTuple`](#lintglobaltuple) | `:- p(X), #count { X : p(X) } > 1.` |
| [`mergedWeight`](#lintmergedweight) | `#minimize { W : cost(T, W) }.` |
| [`impossibleCalculation`](#lintimpossiblecalculation) | `"a" + 1`, `X / 0` |
| [`emptyInterval`](#lintemptyinterval) | `5..1` |
| [`overflowingNumber`](#lintoverflowingnumber) | `4294967296`, which clingo reads as 0 |
| [`symbolAsNumber`](#lintsymbolasnumber) | `X > 1` where X can be `nil` |

### `lint/unsafeVariable`

```prolog
owner(X, Y) :- actor(X), not blocked(Y).
```

Nothing gives `Y` a value, so clingo refuses the program. It says so for the first bad program it loads; clingore points
at each such variable in all files, without the other files or `#const`s of the program.

This follows clingo 5.8, down to `X = 1..N`, `N = #count { .. }` and `0 < X, X < 9`. When the answer depends on something
clingore cannot see, it stays silent: theory atoms, pools with variables (`p(X;Y)`), factors that are constants (`n*X`),
negated chains (`not 0 < X < 5`), and arithmetic next to a comparison of constants only (`n > 3`). The other way around
there is one exception: clingo accepts anything in a rule whose numbers can never fit, such as `X > 5, X < 1`, and
clingore may still report it. A variable that is reported here is not also reported as unused.

### `lint/unusedVariable`

```prolog
reachable(X, Y) :- edge(X, Z), reachable(Zz, Y).
```

`Z` and `Zz` occur only once in their statement, so they connect nothing: they are misspelled, or could
be `_`. Names that start with an underscore, such as `_Weight`, are left alone.

### `lint/undefinedPredicate`

```prolog
permission(alice, "act", vault).
stuck(X) :- actor(X), not permission(X, "act", _, _).
```

Nothing defines `permission/4`, so `not permission(..)` always holds. The hint points to `permission/3`. clingo mentions this
too, but as a note that is easy to miss. Name, number of arguments and `-` count, their values do not. Needs `programs`.

### `lint/mismatchedArity`

```prolog
path(X, Y) :- link(X, Y).
path(X, Y) :- link(X, Z), path(Z).
```

The file defines `path/2`, but nothing in it defines `path/1`. This is for files that are in none of the `programs`; in a
program, `undefinedPredicate` finds it, and also looks at the other files. If `path/1` does come from another file, list both
in `programs`, or write `#defined path/1.`

Left alone is a predicate that another one with its name is made from, as in `tile(X) :- tile(X, _, _).`: that must be the
rule that first derives `tile/1`. So are files with an `#include`, a `#script` or a syntax error.

### `lint/unusedPredicate`

A predicate that rules derive but nothing uses or shows. Needs `programs`, and one with `#show p/n.` or `#show.`,
because otherwise everything is shown. Choices, disjunctions, externals, and predicates that also exist with a `-` are
left alone: removing them could change the answer sets.

### `lint/unusedDeclaration`

`#defined p/1.` when nothing uses `p/1`: it is left over, or misspelled. Needs `programs`.

A file can be in several programs. Undefined in one is reported; unused has to hold in all of them. When a program lists
files that never run together, as templates do, a definition in one hides that it is missing for another.

### `lint/duplicateLiteral`

The same literal twice in one body or condition. Often one of them was to have another variable.

### `lint/contradictoryLiteral`

`p(X), not p(X)` never holds, so neither does the body or condition around it. This also goes for comparisons, but not for
`p(1;2)`, `p(1..2)` and `p(@f())`, which stand for several atoms.

### `lint/selfComparison`

`X < X` or `X = X`: the answer is the same for every X.

### `lint/circularRule`

A rule that needs the very atom it derives never adds anything. Choices are left alone. To keep clingo from noting that
nothing defines `p/1`, write `#defined p/1.` instead of `p(X) :- p(X).`

### `lint/endlessRecursion`

```prolog
time(T + 1) :- time(T).
```

Every atom gives another one, so clingo never finishes. Reported only when nothing else in the rule mentions the variable
that changes and all other arguments stay as they are. Recursion through several rules, or one like
`distance(Y, D + 1) :- distance(X, D), edge(X, Y).`, which ends unless there is a cycle, is not found.

### `lint/duplicateStatement`

The same statement twice, whatever the blanks and comments. Each `#program` part counts on its own. Facts are data and
not looked at.

### `lint/unboundedAggregate`

```prolog
:- { assigned(X) }.
```

Without a bound such as `2 { .. }` this always holds, here leaving no answer set at all.

### `lint/globalTuple`

```prolog
:- block(Y), #count { Y : on(X, Y) } > 1.
```

`Y` is the block outside of the aggregate, not every block, so there is one tuple at most and this never holds. Either the
variable needs another name inside, or the tuple should have `X`.

clingo has a note about every variable in a tuple that is also used outside, but most of those are fine: `Y, X : on(X, Y)`
counts the same as `X : on(X, Y)`. clingore reports only a tuple with nothing else in it, and only when the condition
has all its variables, as they are, in atoms that are not negated. `#sum { W : chosen }` is W or 0 on purpose, `#count {
X : p(X + 1) }` asks about a neighbour, and several elements may be meant as one tuple each.

### `lint/mergedWeight`

```prolog
#minimize { W : cost(T, W) }.
```

clingo adds up a set of tuples. Two T with the same W are one tuple, and count once; `W, T : cost(T, W)` counts both. Weights
without a variable are left alone, because `#sum { 1 : p(X) } > 0` is a way to ask whether there is any.

### `lint/impossibleCalculation`

`"a" + 1`, `f(X) * 2`, `1.."b"` and `X / 0` have no value. clingo drops the rule or element around them and mentions it only
in a note. Names are not reported, since `n + 1` may be about a `#const`.

### `lint/emptyInterval`

`5..1` has no numbers in it. Only for plain numbers.

### `lint/overflowingNumber`

```prolog
balance(vault, 20000000000).
```

clingo has 32 bits for a number and drops the rest without a word: this one is read as -1474836480. The largest is
2147483647, also when it is written with `0x`, `0o` or `0b`. `-2147483648` still comes out right. Results of calculations
are not looked at.

### `lint/symbolAsNumber`

```prolog
threshold(safe, 3).
threshold(vault, nil).
shared(A) :- threshold(A, T), T > 1.
```

clingo puts names and strings after all numbers, so `nil > 1` holds and `vault` is shared. `T + 1` has no value for `nil`,
and clingo leaves the rule out with no more than a note. The rule only works for [programs](#programs), because the `nil`
is often in another file. The hint names its place.

clingore follows facts through rules, and reports only a name that it has seen on its way to the variable. It says
nothing when

- the rule excludes it: `T != nil`, `T < 9`, or `T` is also in a predicate that has only numbers;
- the name has a value, from `#const`, or is itself used as a number somewhere, as in `limit + 1`. A name that only `clingo -c`
  gives a value needs a `#const` with a default;
- both sides of a comparison can be names, since that may be about their order;
- a negated atom or something clingore does not follow, such as `@f(X)`, may rule it out.

The placeholder `&key|orNil` counts as `nil`, unless the same rule mentions it again.

## Leave code alone

```prolog
% clingore-ignore format: the columns line up
grid(1,1,  0;  1,2, 10).

% clingore-ignore-start format: a table
cost(a,   1).
cost(bcd, 20).
% clingore-ignore-end format
```

`% clingore-ignore-all format: reason` skips the whole file and goes at its top. `clingore-ignore` covers the
next statement.

Lint rules are silenced the same way, one rule per comment: `% clingore-ignore lint/unusedVariable: reason`.
A comment that silences nothing is reported, so none stay behind.

## What it promises

- **Only whitespace changes.** Every token and comment is kept, in order. `;` stays `;`, `==` stays `==`.
  Each result is compared with its source before it is written; on a mismatch the file is left alone.
- **Formatting twice changes nothing more.**
- **Syntax errors are reported, never guessed around.** A file that does not parse is not touched.

Two differences from clingo's own grammar: terms nest at most 256 levels deep, and L2BEAT template
placeholders (`&key`, `&$key:raw|quote|orNil`) are accepted wherever a term may start. Where a literal starts, `&key`
and `&key { .. }` are theory atoms, as in clingo; `&key = 1` and `&key|orNil` are placeholders.

## Compared to clingo

What a valid program means is the same. This is different:

- **No scripts.** `#script (python)` and `#script (lua)` are errors, as in a clingo that was built without them.
  `#include <incmode>` works.
- **Incremental programs are solved from the start in each step.** The answers are the same, the first one that is found
  can be another one, what was learnt in earlier steps is lost, and `--stats` has other numbers.
- **Long searches get help.** The search begins in the same steps as clingo's. If it has not ended after about 25 ms, up to
  three searches with other strategies join, and the first to finish wins. So the first answer, the
  answers on the way to an optimum and `--stats` can differ from clingo's, but not which answers there are or what the
  optimum is. First means the least work, not the least time, so the same command always prints the same answer. With fewer
  than four threads the searches take turns.
  - `--legacy` searches alone, in the steps of clingo.
  - `--parallel-mode=<n>` sets how many search at once, up to 6. More than 4 seldom help, because they slow each other down.
  - With an option for the strategy, such as `--configuration` or `--heuristic`, there is only that search.
- **Options without effect:** `--share`, `--distribute`, `--integrate`, `--global-restarts`, `--update-mode`, `--parse-ext`,
  `--parse-maxsat`, `--fast-exit` and `--forget-on-step` are accepted with a warning.
- **Refused options:** `--lemma-in`, `--lemma-out`, `--pre` and `--output-debug`.
- **Two bugs of clasp are left out**, where it runs past its own assertion and prints a wrong answer: `--backprop`, also in the
  configurations `handy` and `crafty`, can lose an atom, and `--enum-mode=query` a consequence.
- **Syntax errors** are found in the same places but described in clingore's words.
- `#shows/3.`, which clingo reads as `#show s/3.`, is an error.

Size and speed, against a release build of clingo 5.8.0 without scripts, on a Ryzen 5 5600H with 6 cores. Times are by the
clock:

| | clingo | clingore | `clingore run --legacy` |
| --- | --- | --- | --- |
| Binary, stripped | 4.42 MB, and the C++ runtime; 5.54 MB with it linked in | 2.26 MB, linter and formatter included | |
| Compressed with gzip | 1.83 MB; 2.23 MB | 1.16 MB | |
| A program with one fact | 1.7 ms | 1.0 ms | |
| 23 public programs that take clingo 0.25 to 3 s | 26.4 s | 8.0 s | 18.5 s |
| Times as fast, geometric mean | | 4.8 | 2.3 |

A single program is between 0.53 and 30 times as fast. All that mostly ground are faster, by up to 16 times where an equality picks
from many atoms. Of the searches those with costs gain most. Where the strategy of clingo is the best one, a race is up to
three times as slow as `--legacy`, because the searches share the caches, and with one thread up to about five times. Even with
one it pays off: of 49 other hard programs a race solved 16 within 4 s, and a single search 10.

As WebAssembly in Node, on one thread, the 23 programs take 21.9 s, 2.2 times as fast as native clingo in the mean.

Memory is 1.6 times that of clingo in the mean and up to 4.4 times, because of the searches side by side and of huge pages.
With `--legacy` it is 1.3 and up to 2 times.

## Speed of the formatter and linter

On one core of a Ryzen 5 5600H, from stdin to `/dev/null`, process start and the comparison with
the source included:

| Input | Throughput |
| --- | --- |
| Real programs, three quarters of them generated facts | 105 MB/s |
| The same, already formatted | 116 MB/s |
| Only rule-heavy encodings | 65 MB/s |

`clingore lint` does 69 MB/s on the first input and 18 MB/s on the last with all rules on, except those that need
`programs`. With only `unsafeVariable` and `unusedVariable` it is 135 and 44 MB/s: what no rule asks for is not worked
out. A directory of 713 programs, 5.4 MB, takes 26 ms on all 12 threads.

Directories are searched and files formatted in parallel, one thread per hardware thread; `BLOOD_THREADS=1` turns that
off. Reports still come in the order of the paths. `--write` replaces each file as a whole, so it is
never half written, and keeps its permissions. It does not wait for the disk, which would take longer than formatting:
after a power failure a file may be the old one again.

What makes the difference:

- One statement at a time. Tokens are scanned in runs of up to 64 and forgotten once they are compared,
  so memory does not grow with the tree of the whole file.
- Spaces between tokens come from a table. Statements that fit on a line, and rules whose literals
  each fit on one, are written without building a document. A test checks that a document agrees.
- The comparison reads source and output 16 bytes at a time and steps over blanks. Only where that
  cannot tell for sure are both parsed again, one statement at a time.

## Develop

```sh
curl -fsSL https://blood-lang.org/install.sh | sh    # Blood 0.0.19
blood pkg fetch                                      # Blood's `verify`, only for the tests
blood build --opt 2 --strip-blame                    # writes ./clingore
blood test --release
blood check
blood lint src tests npm/runner/src
blood lint --dead --entry clingore.main --entry clingore.wasm.format_into --entry clingore.wasm.lint_into \
  --entry clingore_runner.run_arguments src npm/runner/src    # what nothing uses
```

`--strip-blame` makes the binary 0.64 MB smaller, but then a crash does not name the function and line. Build without it to
find out where a crash comes from.

The WebAssembly build needs Clang 19 or later and `wasm-ld`, which comes with LLVM's `lld`. `BLOOD_CC` and `BLOOD_WASM_LD` say
where they are when Blood does not find them:

```sh
cd npm
npm run build                                        # writes module.js and runner-module.js
npm test
npm publish                                          # does both again first
```

These have the builds in them as base64, so nothing is read from the disk. They are compressed with Brotli before that; the
other way around the package would be twice as large. For the size of the first also matters what `src/wasm` uses of `std`: to read
settings from JSON took 17 KB of 125.

Tests need `--release`: with GNU ld, Blood 0.0.19 cannot link a development test build.

`tests/stable_model_tests.blood` looks for the answer sets of random programs by brute force, straight from the
definition of a stable model, and `clingore run` has to find the same with any of its options.
`tests/instantiation_tests.blood` does the same for variables. `tests/clingo_tests.blood` has outputs of clingo 5.8.0,
to the byte.

Some tests make up programs from the grammar (`tests/generator_tests.blood`) and check what has to hold for any of them.
They run 8 seeds; after a change to what they test, try more. A failure shows the smallest program found:

```sh
blood test --release tests/property_tests.blood tests/lint_property_tests.blood --seeds 1000:200
```

`tests/suppression_model_tests.blood` has `verify` try every sequence of up to 6 `clingore-ignore`
comments and statements instead.

GitHub runs all of this for every push to main. Once a week, or when started by hand, `deep-test.yml` looks for data
races, memory errors and leaks, and tries more random programs.

| Directory | Holds |
| --- | --- |
| `src/syntax` | Tokenizer, parser and the syntax tree. Knows nothing about formatting |
| `src/diagnostic` | Diagnostics with severity, category, hint and code frame |
| `src/directive` | Reads `% clingore-ignore` comments |
| `src/ground` | The grounder, after gringo: rewrites rules, orders them by dependency, instantiates them |
| `src/program` | Ground programs, and the `aspif` format they are read from and written to |
| `src/solve` | The solver, after clasp: preprocessing, conflict-driven search, unfounded sets, optimization, enumeration |
| `src/run` | `clingore run`: clingo's options and what it prints |
| `src/pretty` | Wadler-style documents and the printer. Knows nothing about clingo |
| `src/format` | Lays statements out in lines or as a document, places comments, checks the result |
| `src/lint` | The rules, their suppressions, and the loop that runs them over a file |
| `src/config` | The settings that `clingore.json` and the WebAssembly build have in common |
| `src/cli` | Options, configuration, files, diffs |
| `src/wasm` | What the WebAssembly build exports; answers in JSON |
| `npm` | The JavaScript around it, with its types and tests |
| `npm/runner` | `clingore run` for WebAssembly, with files, output and clock from JavaScript. A package of its own, because only it may have undefined symbols |

`Parser.next_statement` adds one statement to the tree, which keeps every token and comment with its
position; `clingore.syntax.parse` reads a whole program. Formatter and linter take one statement at a time
and forget it before the next.

### Add a lint rule

A rule is one expression in its own file under `src/lint/rules`. This is all of `unusedPredicate`:

```
pub fn unused_predicate() -> Rule {
    Rule {
        name: "unusedPredicate"
        level: .Warn
        for_each: .DerivedPredicate {
            when: .InEveryProgram({ predicate =>
                !predicate.is_used_or_shown() && !predicate.is_shown_by_default() && !predicate.affects_answer_sets()
            })
            say: { predicate => Problem {
                message: "Nothing in the program uses or shows `${predicate.signature()}`."
                hint: "Remove it, or list it with `#show ${predicate.signature()}.`"
            } }
        }
    }
}
```

1. Write the file. `src/lint/rule.blood` says what a rule can be about, `src/lint/subjects.blood` what it can ask.
2. Add it to the list in `src/lint/rules.blood`. Its level in `clingore.json`, `% clingore-ignore` and the output follow
   from that.
3. Add a test, and a section under [Lint rules](#lint-rules).
