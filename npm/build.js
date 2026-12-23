// Writes `module.js`: the WebAssembly build as text, so that nothing has to be read from the disk.
import { execFileSync } from 'node:child_process'
import { mkdtempSync, readFileSync, rmSync, writeFileSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import { brotliCompressSync } from 'node:zlib'

const directory = mkdtempSync(join(tmpdir(), 'clok-'))
try {
  const path = join(directory, 'clok.wasm')
  const target = ['--target', 'wasm32-unknown-unknown', '--emit', 'cdylib']
  // `--strip-blame` leaves out where in the source a check failed, which nobody could look up here.
  const size = ['--opt', 'z', '--strip-blame']
  execFileSync('blood', ['build', 'clok.wasm', ...target, ...size, '-o', path], {
    cwd: new URL('..', import.meta.url),
    stdio: 'inherit',
  })
  const wasm = readFileSync(path)
  // Compressed before it becomes base64, because afterwards npm finds little left to compress.
  const text = brotliCompressSync(wasm).toString('base64url')
  writeFileSync(new URL('./module.js', import.meta.url), `export const wasmBrotliBase64 = '${text}'\n`)
  console.log(`module.js: ${text.length} bytes, for ${wasm.length} bytes of WebAssembly`)
} finally {
  rmSync(directory, { recursive: true })
}
