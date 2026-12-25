// Writes the WebAssembly builds as text, so that nothing has to be read from the disk.
import { execFileSync } from 'node:child_process'
import { mkdtempSync, readFileSync, rmSync, writeFileSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import { brotliCompressSync } from 'node:zlib'

const directory = mkdtempSync(join(tmpdir(), 'clingore-'))
try {
  build('clingore.wasm', 'module.js', 'z')
  // For speed, which matters more here than a sixth of the size.
  build('clingore_runner', 'runner-module.js', '2')
} finally {
  rmSync(directory, { recursive: true })
}

function build(entry, fileName, optimization) {
  const path = join(directory, `${entry}.wasm`)
  const target = ['--target', 'wasm32-unknown-unknown', '--emit', 'cdylib']
  // `--strip-blame` leaves out where in the source a check failed, which nobody could look up here.
  const flags = ['--opt', optimization, '--strip-blame']
  execFileSync('blood', ['build', entry, ...target, ...flags, '-o', path], {
    cwd: new URL('..', import.meta.url),
    stdio: 'inherit',
  })
  const wasm = readFileSync(path)
  // Compressed before it becomes base64, because afterwards npm finds little left to compress.
  const text = brotliCompressSync(wasm).toString('base64url')
  writeFileSync(new URL(`./${fileName}`, import.meta.url), `export const wasmBrotliBase64 = '${text}'\n`)
  console.log(`${fileName}: ${text.length} bytes, for ${wasm.length} bytes of WebAssembly`)
}
