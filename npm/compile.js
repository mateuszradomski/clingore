import { brotliDecompressSync } from 'node:zlib'

/** From the text that `build.js` made of it. */
export function compile(wasmBrotliBase64) {
  return new WebAssembly.Module(brotliDecompressSync(Buffer.from(wasmBrotliBase64, 'base64url')))
}
