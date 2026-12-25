import { compile } from './compile.js'
import { ClingoreError } from './index.js'
import { wasmBrotliBase64 } from './runner-module.js'

const EXIT_SATISFIABLE = 10
const EXIT_EXHAUSTED = 20
const STATUS_BITS = 1 | EXIT_SATISFIABLE | EXIT_EXHAUSTED

const encoder = new TextEncoder()

/** Compiled when it is first needed. */
let wasmModule

export function run(args, options = {}) {
  const { input = '', files = {}, ...unknown } = options
  refuseOptions(unknown)
  const commandLine = args.map(argumentOf).join('')
  const output = []
  const messages = []
  wasmModule ??= compile(wasmBrotliBase64)
  // Memory of WebAssembly only grows, so each run gets its own, which goes when the run is over.
  const { exports } = new WebAssembly.Instance(wasmModule, {
    env: {
      clingore_now: () => performance.now(),
      ...reading(bytesOf(input, 'input'), files, () => exports.memory.buffer),
      clingore_write_output: (at, length) => output.push(copyOf(exports.memory.buffer, at, length)),
      clingore_write_messages: (at, length) => messages.push(copyOf(exports.memory.buffer, at, length)),
    },
  })
  const bytes = encoder.encode(commandLine)
  const at = bytes.length === 0 ? 0 : exports.blood_alloc(bytes.length, 16) >>> 0
  new Uint8Array(exports.memory.buffer, at, bytes.length).set(bytes)
  return { exitStatus: callRun(exports, at, bytes.length), output: textOf(output), messages: textOf(messages) }
}

export function solve(source, options = {}) {
  const { arguments: args = [], files, ...unknown } = options
  refuseOptions(unknown)
  if (typeof source !== 'string') throw new TypeError('clingore: the source has to be a string.')
  const { exitStatus, output, messages } = run(['-', ...args, '--outf=2'], { input: source, files })
  const isReport = output.startsWith('{')
  // Errors have a bit of their own, even when they come after an answer. Only wrong arguments do not.
  if (!isReport || (exitStatus & ~STATUS_BITS) !== 0) {
    throw new ClingoreError(messages.trimEnd() || 'clingore: with these arguments there is nothing to solve.', [])
  }
  const report = JSON.parse(output)
  const witnesses = report.Call.flatMap((call) => call.Witnesses ?? [])
  return {
    isSatisfiable: { SATISFIABLE: true, 'OPTIMUM FOUND': true, UNSATISFIABLE: false, UNKNOWN: null }[report.Result],
    isComplete: (exitStatus & EXIT_EXHAUSTED) === EXIT_EXHAUSTED,
    answers: witnesses.map(({ Value: atoms = [], Costs: costs = [] }) => ({ atoms, costs })),
    messages,
  }
}

function callRun(exports, at, length) {
  try {
    return exports.clingore_run(at, length)
  } catch (cause) {
    if (!(cause instanceof WebAssembly.RuntimeError)) throw cause
    throw new RangeError('clingore: the run broke off, most likely because it needs more than the 4 GB that WebAssembly has.', { cause })
  }
}

/** With the zero byte that ends it. */
function argumentOf(value) {
  const argument = `${value}`
  if (argument.includes('\0')) throw new TypeError('clingore: an argument has a zero byte.')
  return `${argument}\0`
}

function refuseOptions(unknown) {
  const [name] = Object.keys(unknown)
  if (name !== undefined) throw new ClingoreError(`clingore: there is no option \`${name}\`.`, [])
}

/** The functions with which the program reads. `memory` gives the current one, because it is replaced as it grows. */
function reading(input, files, memory) {
  let inputAt = 0
  const encoded = new Map()
  const find = (at, length) => {
    const path = textOf([copyOf(memory(), at, length)])
    if (!encoded.has(path) && Object.hasOwn(files, path)) encoded.set(path, bytesOf(files[path], path))
    return encoded.get(path)
  }
  return {
    clingore_file_size: (at, length) => find(at, length)?.length ?? -1,
    clingore_read_file: (at, length, outAt, outLength) => new Uint8Array(memory(), outAt, outLength).set(find(at, length)),
    clingore_read_input: (outAt, outLength) => {
      const chunk = input.subarray(inputAt, inputAt + outLength)
      new Uint8Array(memory(), outAt, outLength).set(chunk)
      inputAt += chunk.length
      return chunk.length
    },
  }
}

function bytesOf(content, name) {
  if (content instanceof Uint8Array) return content
  if (typeof content === 'string') return encoder.encode(content)
  throw new TypeError(`clingore: \`${name}\` has to be a string or bytes.`)
}

function copyOf(memory, at, length) {
  return new Uint8Array(memory, at, length).slice()
}

function textOf(chunks) {
  return Buffer.concat(chunks).toString('utf8')
}
