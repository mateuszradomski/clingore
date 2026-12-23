import { brotliDecompressSync } from 'node:zlib'
import { wasmBrotliBase64 } from './module.js'

/** Blood wants a power of two. Bytes would do with 1. */
const ALIGNMENT = 16
/** Most answers fit, and those that do not are asked for again. */
const ANSWER_BYTES_MIN = 64 * 1024
/** Stands for a number that is not given. */
const NONE = 0xffff_ffff
const PATH_DEFAULT = '<source>'

const encoder = new TextEncoder()
const decoder = new TextDecoder('utf-8', { fatal: true, ignoreBOM: true })

/** Compiled when it is first needed. */
let wasmModule
/** Made when it is needed, and again after a crash, because that leaves its memory in any state. */
let exports

export class ClokError extends Error {
  name = 'ClokError'

  constructor(message, diagnostics) {
    super([message, ...diagnostics.map((diagnostic) => diagnostic.text)].join('\n\n'))
    this.diagnostics = diagnostics
  }
}

export function format(source, options = {}) {
  const { path, lineWidth, indentWidth, indentStyle, ...unknown } = options
  refuseOptions(unknown)
  const widths = [numberOf('lineWidth', lineWidth), numberOf('indentWidth', indentWidth)]
  return ask('clok_format', source, `${path ?? PATH_DEFAULT}`, ...widths, `${indentStyle ?? ''}`).result
}

export function lint(source, options = {}) {
  const { path, rules, isWholeProgram = false, ...unknown } = options
  refuseOptions(unknown)
  if (typeof isWholeProgram !== 'boolean') refuse('`isWholeProgram` must be true or false.')
  const levels = Object.entries(rules ?? {}).filter(([, level]) => level !== undefined && level !== null)
  const lines = levels.map(([name, level]) => `${name}=${level}\n`).join('')
  const answer = ask('clok_lint', source, `${path ?? PATH_DEFAULT}`, lines, Number(isWholeProgram))
  return { diagnostics: answer.diagnostics, programObstacle: answer.result || null }
}

function refuse(text) {
  throw new ClokError(`clok: ${text}`, [])
}

function refuseOptions(unknown) {
  const [name] = Object.keys(unknown)
  if (name !== undefined) refuse(`there is no option \`${name}\`.`)
}

function numberOf(name, value) {
  if (value === undefined || value === null) return NONE
  if (!Number.isInteger(value) || value < 0 || value >= NONE) refuse(`\`${name}\` must be a whole number, not \`${value}\`.`)
  return value
}

/** Texts and numbers go to the function as they are listed. */
function ask(name, source, ...settings) {
  if (typeof source !== 'string') throw new TypeError('clok: the source has to be a string.')
  // Encoding would replace half a surrogate pair, and so change the program.
  if (!source.isWellFormed()) throw new TypeError('clok: the source is not well-formed Unicode.')
  wasmModule ??= new WebAssembly.Module(brotliDecompressSync(Buffer.from(wasmBrotliBase64, 'base64url')))
  exports ??= new WebAssembly.Instance(wasmModule, {}).exports
  let texts
  try {
    texts = callWith(exports[name], [source, ...settings])
  } catch (error) {
    exports = undefined
    throw error
  }
  const [error, result, ...rest] = texts
  const diagnostics = diagnosticsOf(rest)
  if (error !== '') throw new ClokError(error, diagnostics)
  return { result, diagnostics }
}

function callWith(call, values) {
  const passed = []
  const parameters = values.flatMap((value) => {
    if (typeof value === 'number') return [value]
    const bytes = encoder.encode(value)
    const at = allocate(bytes.length)
    new Uint8Array(exports.memory.buffer, at, bytes.length).set(bytes)
    passed.push([at, bytes.length])
    return [at, bytes.length]
  })
  let capacity = Math.max(ANSWER_BYTES_MIN, values[0].length * 2)
  while (true) {
    const answerAt = allocate(capacity)
    const length = call(...parameters, answerAt, capacity) >>> 0
    // Only now, because memory that grows gets another buffer.
    const texts = length <= capacity ? textsOf(new Uint8Array(exports.memory.buffer, answerAt, length)) : undefined
    exports.blood_free(answerAt, capacity)
    if (texts !== undefined) {
      for (const [at, size] of passed) if (size > 0) exports.blood_free(at, size)
      return texts
    }
    capacity = length
  }
}

function allocate(length) {
  if (length === 0) return 0
  const at = exports.blood_alloc(length, ALIGNMENT) >>> 0
  if (at === 0) throw new RangeError(`clok: no memory for ${length} bytes.`)
  return at
}

/** `src/wasm/api.blood` says what an answer is made of. */
function textsOf(answer) {
  const view = new DataView(answer.buffer, answer.byteOffset, answer.byteLength)
  const texts = []
  let at = 0
  while (at < answer.length) {
    const start = at + 4
    at = start + view.getUint32(at, true)
    texts.push(decoder.decode(answer.subarray(start, at)))
  }
  return texts
}

function diagnosticsOf(texts) {
  const diagnostics = []
  for (let at = 0; at < texts.length; at += 7) {
    const [severity, category, message, hint, line, column, text] = texts.slice(at, at + 7)
    diagnostics.push({
      severity,
      category,
      message,
      hint: hint || null,
      line: Number(line),
      column: Number(column),
      text: text.replace(/\n+$/, ''),
    })
  }
  return diagnostics
}
