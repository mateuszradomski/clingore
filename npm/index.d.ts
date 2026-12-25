export type RuleLevel = 'off' | 'warn' | 'error'

export interface FormatOptions {
  /** Names the source in messages. Default: `<source>`. */
  path?: string
  /** Default: 80. */
  lineWidth?: number
  /** Default: 2. */
  indentWidth?: number
  /** Default: `space`. */
  indentStyle?: 'space' | 'tab'
}

export interface LintOptions {
  /** Names the source in messages. Default: `<source>`. */
  path?: string
  /** Levels by the name of the rule, as in `clingore.json`: `{ unusedVariable: 'off' }`. */
  rules?: Record<string, RuleLevel>
  /**
   * The source is everything that clingo will get, so predicates that it does not define are
   * missing. Leave it out for a part of a program. Default: false.
   */
  isWholeProgram?: boolean
}

export interface Diagnostic {
  severity: 'error' | 'warning'
  /** `lint/` and the name of the rule, `parse` or `suppression`. */
  category: string
  message: string
  /** How to mend it. */
  hint: string | null
  /** Counted from 1. */
  line: number
  /** Counted from 1, in columns of a terminal. */
  column: number
  /** All of the above with the lines around it, the way `clingore lint` prints it. */
  text: string
}

export interface LintResult {
  /** In the order of the source. Syntax errors are among them. */
  diagnostics: Diagnostic[]
  /**
   * With `isWholeProgram`, why the rules about whole programs had to stay silent, say because of a
   * `#script`. `null` when they did not.
   */
  programObstacle: string | null
}

/** Wrong options, or for `format` a source that does not parse. */
export class ClingoreError extends Error {
  /** The syntax errors. Empty when the options are wrong. */
  diagnostics: Diagnostic[]
}

/** The formatted source. Throws a `ClingoreError` when it does not parse. */
export function format(source: string, options?: FormatOptions): string

/** What is wrong with the source. Only throws for wrong options. */
export function lint(source: string, options?: LintOptions): LintResult
