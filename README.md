<img src="assets/icon.svg" width="64" height="64" alt="">

# clok

Created in [T3 Code](https://t3.codes).

A formatter for [clingo](https://potassco.org/clingo/) programs (`.lp`), written in
[Blood](https://blood-lang.org/) with no dependencies. A linter will be built on the same parser.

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

## Use

```sh
clok format                     # check every .lp file below here, show a diff
clok format --write src a.lp    # format in place
clok format - < a.lp            # stdin to stdout
clok format --stdin-file-path src/a.lp < src/a.lp    # for editors
```

| Exit code | Meaning |
| --- | --- |
| 0 | Everything is formatted (or `--write` made it so) |
| 1 | A file needs formatting, does not parse, or cannot be read |
| 2 | The command line or the configuration is wrong |

Directory searches skip hidden directories, `node_modules` and symbolic links.

## Configure

The nearest `clok.json`, from the working directory upwards. Flags win over it. These are the defaults:

```json
{
  "formatter": {
    "lineWidth": 80,
    "indentWidth": 2,
    "indentStyle": "space"
  }
}
```

## Leave code alone

```prolog
% clok-ignore format: the columns line up
grid(1,1,  0;  1,2, 10).

% clok-ignore-start format: a table
cost(a,   1).
cost(bcd, 20).
% clok-ignore-end format
```

`% clok-ignore-all format: reason` skips the whole file. `clok-ignore` covers the next statement.

## What it promises

- **Only whitespace changes.** Every token and comment is kept, in order. `;` stays `;`, `==` stays `==`.
  Each result is parsed again and compared before it is written; on a mismatch the file is left alone.
- **Formatting twice changes nothing more.**
- **Syntax errors are reported, never guessed around.** A file that does not parse is not touched.

Two differences from clingo's own grammar: terms nest at most 256 levels deep, and L2BEAT template
placeholders (`&key`, `&$key:raw|quote|orNil`) are accepted wherever a term may start.

## Develop

```sh
curl -fsSL https://blood-lang.org/install.sh | sh    # Blood 0.0.19
blood build                                          # writes ./clok
blood test --release
blood check
blood lint
```

Tests need `--release`: with GNU ld, Blood 0.0.19 cannot link a development test build.

| Directory | Holds |
| --- | --- |
| `src/syntax` | Tokenizer, parser and the syntax tree. Knows nothing about formatting |
| `src/diagnostic` | Diagnostics with severity, category, hint and code frame |
| `src/pretty` | Wadler-style documents and the printer. Knows nothing about clingo |
| `src/format` | Turns the tree into a document, places comments, checks the result |
| `src/cli` | Options, configuration, files, diffs |

The tree keeps every token and comment with its position. A lint rule is one loop over
`clok.syntax.Walk`, which visits nodes and tokens in source order, and reports a `Diagnostic`.
`% clok-ignore` comments already name what they silence, so rules can use the same syntax.
