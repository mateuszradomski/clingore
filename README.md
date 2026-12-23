<h1>
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="assets/logo-dark.svg">
    <img src="assets/logo-light.svg" width="240" height="64" alt="clok">
  </picture>
</h1>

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
  Each result is compared with its source before it is written; on a mismatch the file is left alone.
- **Formatting twice changes nothing more.**
- **Syntax errors are reported, never guessed around.** A file that does not parse is not touched.

Two differences from clingo's own grammar: terms nest at most 256 levels deep, and L2BEAT template
placeholders (`&key`, `&$key:raw|quote|orNil`) are accepted wherever a term may start.

## Speed

On one core of a Ryzen 5 5600H, from stdin to `/dev/null`, process start and the comparison with
the source included:

| Input | Throughput |
| --- | --- |
| Real programs, three quarters of them generated facts | 105 MB/s |
| The same, already formatted | 116 MB/s |
| Only rule-heavy encodings | 65 MB/s |

Files are formatted in parallel, one thread per hardware thread; `BLOOD_THREADS=1` turns that
off. Reports still come in the order of the paths. `--write` waits until each file is safely on the disk, which takes
longer than formatting it.

What makes the difference:

- One statement at a time. Tokens are scanned in runs of 64 and forgotten once they are compared,
  so memory does not grow with the tree of the whole file.
- Spaces between tokens come from a table. Statements that fit on a line, and rules whose literals
  each fit on one, are written without building a document. A test checks that a document agrees.
- The comparison reads source and output 16 bytes at a time and steps over blanks. Only where that
  cannot tell for sure is the output parsed again.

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
| `src/format` | Lays statements out in lines or as a document, places comments, checks the result |
| `src/cli` | Options, configuration, files, diffs |

`Parser.next_statement` adds one statement to the tree, which keeps every token and comment with its
position; `clok.syntax.parse` reads a whole program. A lint rule is one loop over
`clok.syntax.Walk`, which visits nodes and tokens in source order, and reports a `Diagnostic`.
`% clok-ignore` comments already name what they silence, so rules can use the same syntax.
