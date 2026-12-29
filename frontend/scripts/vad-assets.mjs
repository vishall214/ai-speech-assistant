import { mkdirSync, copyFileSync } from 'node:fs'
const dir = 'public/relay-vad/'
mkdirSync(dir, { recursive: true })
for (const file of ['silero_vad_v5.onnx', 'vad.worklet.bundle.min.js'])
  copyFileSync('node_modules/@ricky0123/vad-web/dist/' + file, dir + file)
for (const ext of ['wasm', 'mjs']) {
  const name = 'ort-wasm-simd-threaded.' + ext
  copyFileSync('node_modules/onnxruntime-web/dist/' + name, dir + name)
}
