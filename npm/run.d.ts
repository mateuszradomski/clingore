export interface SolveOptions {
  /** Of `clingore run`, most of which are those of clingo: `['0', '-c', 'n=3', '--time-limit=10']`. Default: none. */
  arguments?: string[]
  /**
   * What `#include` finds, by path: the one in the program, or else the same relative to the including file.
   * Nothing is read from the disk.
   */
  files?: Record<string, string | Uint8Array>
}

export interface Answer {
  /** What `#show` lets through, in no particular order. */
  atoms: string[]
  /** One for each priority, the highest first. Empty without `#minimize`, `#maximize` and weak constraints. */
  costs: number[]
}

export interface SolveResult {
  /** `null` when a limit was reached before this was known. */
  isSatisfiable: boolean | null
  /**
   * Nothing was left to search. If not, there may be more answers, and with costs there may be better ones.
   */
  isComplete: boolean
  /** In the order they were found. With costs each is better than the one before, so the last one is the best. */
  answers: Answer[]
  /** Warnings, for humans. */
  messages: string
}

/**
 * Looks for answer sets, for one unless `arguments` has another number (`'0'`: all). Blocks until it is done, so give
 * a `--time-limit`, or call it in a worker, when a program may take long. Throws a `ClingoreError` with the messages
 * when the program or the arguments are wrong.
 */
export function solve(source: string, options?: SolveOptions): SolveResult

export interface RunOptions {
  /** What is read for the file `-`, or without a file. Default: nothing. */
  input?: string | Uint8Array
  /** The files that there are, by path. Nothing is read from the disk. */
  files?: Record<string, string | Uint8Array>
}

export interface RunResult {
  /** 10: there is an answer, 20: nothing is left to search, 30: both, 1: a limit was reached, 65: an error. */
  exitStatus: number
  output: string
  /** Errors and warnings. */
  messages: string
}

/** The command `clingore run` with these arguments. Wrong arguments only show in the result. */
export function run(args: string[], options?: RunOptions): RunResult
