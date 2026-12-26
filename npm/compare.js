// Compares `run` with the native program built from the same sources: status, output and messages have to be the same,
// but for times. Usage: node compare.js LIST.. , where each line of a list is the path of a program.
import { execFileSync, spawnSync } from 'node:child_process'
import { mkdtempSync, readFileSync, rmSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join, resolve } from 'node:path'
import { fileURLToPath } from 'node:url'
import { isMainThread, parentPort, Worker, workerData } from 'node:worker_threads'

const WORKERS = 2
const VARIANTS = [['--stats'], ['--outf=2', '100']]
// Whatever takes the native program longer is left out, to be done in about a minute.
const NATIVE_MS_MAX = 1000
const NATIVE_KIB_MAX = 2 << 20
const WASM_MS_MAX = 20_000
const OUTPUT_BYTES_MAX = 256 << 20
/** So that both find an `#include` in the same places. */
const WORKING_DIRECTORY = '/'

if (isMainThread) await main(process.argv.slice(2))
else await work(workerData.native)

async function main(lists) {
  if (lists.length === 0) throw new Error('usage: node compare.js LIST..')
  const paths = lists.flatMap((list) => readFileSync(list, 'utf8').split('\n').filter((line) => line !== ''))
  const directory = mkdtempSync(join(tmpdir(), 'clingore-compare-'))
  const counts = {}
  try {
    const native = join(directory, 'clingore')
    const options = { cwd: new URL('..', import.meta.url), stdio: 'inherit' }
    execFileSync('blood', ['build', '--opt', '2', '--strip-blame', '-o', native], options)
    execFileSync(process.execPath, [fileURLToPath(new URL('./build.js', import.meta.url))], options)
    const jobs = paths.flatMap((path) => VARIANTS.map((args) => [...args, resolve(path)]))
    const count = ({ kind, args, detail }) => {
      counts[kind] = (counts[kind] ?? 0) + 1
      if (detail !== undefined) console.log(`${kind}: ${args.join(' ')}\n${detail}`)
    }
    await Promise.all(Array.from({ length: WORKERS }, () => serve(jobs, native, count)))
  } finally {
    rmSync(directory, { recursive: true })
  }
  console.log(counts)
  if (Object.keys(counts).some((kind) => kind === kind.toUpperCase())) process.exitCode = 1
}

/** Gives jobs to a worker, and replaces it when WebAssembly does not come back. */
async function serve(jobs, native, count) {
  let worker
  while (jobs.length > 0) {
    const args = jobs.shift()
    worker ??= new Worker(new URL(import.meta.url), { workerData: { native } })
    const result = await ask(worker, args)
    if (result.kind === 'SLOW') {
      await worker.terminate()
      worker = undefined
    }
    count({ ...result, args })
  }
  await worker?.terminate()
}

function ask(worker, args) {
  return new Promise((done, failed) => {
    const timer = setTimeout(() => finish({ kind: 'SLOW', detail: `over ${WASM_MS_MAX} ms` }), NATIVE_MS_MAX + WASM_MS_MAX)
    const finish = (result) => {
      clearTimeout(timer)
      worker.off('message', finish)
      worker.off('error', failed)
      done(result)
    }
    worker.once('message', finish)
    worker.once('error', failed)
    worker.postMessage(args)
  })
}

async function work(native) {
  const { run } = await import('./run.js')
  parentPort.on('message', (args) => parentPort.postMessage(compare(run, native, args)))
}

function compare(run, native, args) {
  const expected = runNative(native, args)
  if (expected.isTooHeavy) return { kind: 'left out', detail: `native: over ${NATIVE_MS_MAX} ms, or too much memory or output` }
  let actual
  try {
    actual = run(args, { files: disk })
  } catch (error) {
    if (!(error instanceof RangeError)) throw error
    actual = { hasTrapped: true, reason: `${error.message} ${error.cause}` }
  }
  if (expected.hasTrapped && actual.hasTrapped) return { kind: 'both trap' }
  if (expected.hasTrapped) return { kind: 'TRAP NATIVE', detail: expected.messages.slice(0, 300) }
  if (actual.hasTrapped) return { kind: 'TRAP WASM', detail: actual.reason }
  for (const part of ['exitStatus', 'messages', 'output']) {
    const [left, right] = [expected[part], actual[part]].map((value) => withoutTimes(`${value}`))
    if (left !== right) return { kind: 'DIFFERENT', detail: `${part}: ${firstDifference(left, right)}` }
  }
  return { kind: `same, exit status ${expected.exitStatus}` }
}

function runNative(native, args) {
  const { status, signal, error, stdout, stderr } = spawnSync(
    'bash', ['-c', `ulimit -v ${NATIVE_KIB_MAX}; exec "$@"`, 'bash', native, 'run', ...args],
    { cwd: WORKING_DIRECTORY, timeout: NATIVE_MS_MAX, killSignal: 'SIGKILL', maxBuffer: OUTPUT_BYTES_MAX, stdio: ['ignore', 'pipe', 'pipe'] },
  )
  const messages = `${stderr}`
  const isTooHeavy = error !== undefined || signal === 'SIGKILL' || messages.includes('out of memory')
  return { isTooHeavy, hasTrapped: signal !== null || status > 128, exitStatus: status, output: `${stdout}`, messages }
}

/** All files of the disk, by path, for `run`, which only asks for a property at a time. */
const disk = new Proxy({}, {
  get: (_, path) => readIfThere(path),
  getOwnPropertyDescriptor: (_, path) => {
    const value = readIfThere(path)
    return value && { value, configurable: true, enumerable: true }
  },
})

function readIfThere(path) {
  try {
    return readFileSync(resolve(WORKING_DIRECTORY, path))
  } catch {
    return undefined
  }
}

function withoutTimes(text) {
  return text
    .replace(/^(Answer: \d+ \(Time: )[\d.]+s/gm, '$1')
    .replace(/^((?:CPU )?Time +: ).*$/gm, '$1')
    .replace(/^( *"(?:Time|Start|Stop|Total|Solve|Model|Unsat|CPU)": )[\d.]+/gm, '$1')
}

function firstDifference(left, right) {
  let at = 0
  while (left[at] === right[at]) at += 1
  const start = Math.max(0, at - 40)
  return `at ${at}\n  native ${JSON.stringify(left.slice(start, at + 80))}\n  wasm   ${JSON.stringify(right.slice(start, at + 80))}`
}
