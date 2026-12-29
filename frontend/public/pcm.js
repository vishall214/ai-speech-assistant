// Run at the capture context's 16 kHz. Transfer exactly 20 ms per message.
class Capture extends AudioWorkletProcessor {
  constructor() {
    super()
    this.frame = new Int16Array(320)
    this.index = 0
  }
  process(inputs) {
    for (const sample of inputs[0]?.[0] || []) {
      this.frame[this.index++] = Math.max(-1, Math.min(1, sample)) * 32767
      if (this.index === 320) {
        this.port.postMessage(this.frame, [this.frame.buffer])
        this.frame = new Int16Array(320)
        this.index = 0
      }
    }
    return true
  }
}
registerProcessor('relay-capture', Capture)
