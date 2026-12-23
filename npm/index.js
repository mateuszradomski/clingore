import { readFileSync } from 'node:fs'

/** Blood wants a power of two. Bytes would do with 1. */
const ALIGNMENT = 16
/** Most answers fit, and those that do not are asked for again. */
const ANSWER_BYTES_MIN = 64 * 1024

const wasmModule = new WebAssembly.Module(readFileSync(new URL('./clok.wasm', import.meta.url)))
const encoder = new TextEncoder()
const decoder = new TextDecoder('utf-8', { fatal: true })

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
  const { path, ...formatter } = options
  const answer = ask('clok_format', source, { path, formatter })
  if (answer.error !== null) throw new ClokError(answer.error, answer.diagnostics)
  return answer.formatted
}

export function lint(source, options = {}) {
  const { error, ...result } = ask('clok_lint', source, options)
  if (error !== null) throw new ClokError(error, [])
  return result
}

function ask(name, source, request) {
  if (typeof source !== 'string') throw new TypeError('clok: the source has to be a string.')
  // Encoding would replace half a surrogate pair, and so change the program.
  if (!source.isWellFormed()) throw new TypeError('clok: the source is not well-formed Unicode.')
  exports ??= new WebAssembly.Instance(wasmModule, {}).exports
  try {
    const sourceBytes = encoder.encode(source)
    const requestBytes = encoder.encode(JSON.stringify(request))
    return JSON.parse(callWith(exports[name], sourceBytes, requestBytes))
  } catch (error) {
    exports = undefined
    throw error
  }
}

function callWith(call, source, request) {
  const sourceAt = copyIn(source)
  const requestAt = copyIn(request)
  let capacity = Math.max(ANSWER_BYTES_MIN, source.length * 2)
  while (true) {
    const answerAt = allocate(capacity)
    const length = call(sourceAt, source.length, requestAt, request.length, answerAt, capacity) >>> 0
    if (length <= capacity) {
      // Only now, because memory that grows gets another buffer.
      const answer = decoder.decode(new Uint8Array(exports.memory.buffer, answerAt, length))
      exports.blood_free(answerAt, capacity)
      exports.blood_free(requestAt, request.length)
      exports.blood_free(sourceAt, source.length)
      return answer
    }
    exports.blood_free(answerAt, capacity)
    capacity = length
  }
}

function copyIn(bytes) {
  const at = allocate(bytes.length)
  new Uint8Array(exports.memory.buffer, at, bytes.length).set(bytes)
  return at
}

function allocate(length) {
  if (length === 0) return 0
  const at = exports.blood_alloc(length, ALIGNMENT) >>> 0
  if (at === 0) throw new RangeError(`clok: no memory for ${length} bytes.`)
  return at
}
