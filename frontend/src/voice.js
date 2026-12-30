// Silero v5 delivers consecutive 512-sample float frames at 16 kHz.
function option(key, fallback, min, max) {
  const n = Number(import.meta.env['VITE_VAD_' + key])
  return n >= min && n <= max ? n : fallback
}

export async function capture(events) {
  const assets = import.meta.env.BASE_URL + 'relay-vad/'
  const ms = 32
  const calibration = option('CALIBRATION_MS',1800,320,5000)
  const silence = option('SILENCE_MS',450,192,1600)
  const lead = option('PREROLL_MS',300,96,800)
  const minimum = option('MIN_SPEECH_MS',250,96,700)
  const start = option('START_CONFIRM_MS',160,64,500)
  const barge = option('INTERRUPT_CONFIRM_MS',180,64,500)
  const speech = option('SPEECH_THRESHOLD',.70,.1,.95)
  const interrupt = option('INTERRUPT_THRESHOLD',.80,.1,.98)
  const samples=[], buffer=[]
  let stream,vad,closed=false,active=false,noise=0,hits=0,quiet=0,duration=0,ticks=0
  function stop(flush=true){
    if(closed)return
    closed=true
    if(active && flush)events.end(quiet)
    stream?.getTracks().forEach(t=>t.stop())
    void vad?.destroy().catch(()=>{})
  }
  function frame({isSpeech:p}, data){
    if(closed)return
    let sum=0
    for(const x of data)sum+=x*x
    const rms=Math.sqrt(sum/data.length)
    if(samples.length*ms<calibration){
      samples.push(rms)
      if(samples.length*ms>=calibration){
        samples.sort((a,b)=>a-b)
        noise=samples[Math.floor(samples.length/2)]
        events.calibrate(false)
        events.diagnostics({noiseFloor:noise})
      }
      return
    }
    if(++ticks%5===0)events.diagnostics({speechProbability:p,noiseFloor:noise})
    const pcm=Int16Array.from(data,x=>Math.max(-1,Math.min(1,x))*32767)
    const shift={low:.1,balanced:0,high:-.1}[events.preset()] || 0
    if(!active){
      const playing=events.playing()
      const confirm=Math.max(minimum,playing?barge:start)
      buffer.push(pcm)
      if(buffer.length>Math.ceil((lead+confirm)/ms))buffer.shift()
      if(p<.1 && !playing)noise=.97*noise+.03*rms
      const threshold=Math.min(.98,(playing?interrupt:speech)+shift)
      hits=p>=threshold && rms>=Math.max(.0015,Math.min(.018,noise*1.3))?hits+ms:0
      if(hits<confirm)return
      active=true
      events.start()
      buffer.forEach(events.chunk)
      duration=buffer.length*ms
      buffer.length=0
      hits=quiet=0
      return
    }
    events.chunk(pcm)
    duration+=ms
    quiet=p<Math.max(.15,speech+shift-.22)?quiet+ms:0
    if(quiet>=(events.longPauses() ? Math.max(silence, 850) : silence) || duration>=59000){
      active=false
      events.end(quiet)
      quiet=0
    }
  }
  try{
    events.calibrate(true)
    stream=await navigator.mediaDevices.getUserMedia({audio:{
      echoCancellation:true,noiseSuppression:true,channelCount:1,
      autoGainControl:import.meta.env.VITE_MIC_AUTO_GAIN==='true'
    }})
    stream.getAudioTracks()[0].onended=()=>{if(!closed)events.lost()}
    const {MicVAD}=await import('@ricky0123/vad-web')
    vad=await MicVAD.new({model:'v5',baseAssetPath:assets,onnxWASMBasePath:assets,
      startOnLoad:true,getStream:async()=>stream,onFrameProcessed:frame})
    if(!vad.listening)throw Error('Silero could not start')
    events.diagnostics({vadReady:true})
    return {stop,stream}
  }catch(error){
    stop(false)
    throw error
  }
}
// Schedule each short WAV on one clock. Reveal its caption at the output boundary.
export class Player {
  sources = new Set()
  timers = new Set()
  epoch = 0
  chain = Promise.resolve()
  get busy() {
    return this.sources.size > 0
  }
  unlock() {
    if (!this.ctx || this.ctx.state === 'closed') {
      this.ctx = new AudioContext()
      this.meter = this.ctx.createAnalyser()
    }
    return this.ctx.resume()
  }
  clear() {
    this.epoch++
    for (const s of this.sources) {
      s.onended = null
      s.stop()
    }
    for (const id of this.timers) clearTimeout(id)
    this.timers.clear()
    this.sources.clear()
    this.next = 0
    this.chain = Promise.resolve()
  }
  close() {
    this.clear()
    if (this.ctx && this.ctx.state !== 'closed') void this.ctx.close()
  }
  enqueue(packet, show, fail) {
    const epoch = this.epoch
    this.chain = this.chain
      .then(async () => {
        if (epoch !== this.epoch) return
        const ctx = this.ctx
        if (!ctx || ctx.state !== 'running') throw Error('Playback unavailable')
        const data = Uint8Array.from(atob(packet.audio), (c) => c.charCodeAt(0))
        const buffer = await ctx.decodeAudioData(data.buffer)
        if (epoch !== this.epoch) return
        const source = ctx.createBufferSource()
        source.buffer = buffer
        source.connect(ctx.destination)
        source.connect(this.meter)
        const start = Math.max(ctx.currentTime + 0.012, this.next || 0)
        source.onended = () => this.sources.delete(source)
        source.start(start)
        this.sources.add(source)
        this.next = start + buffer.duration
        if (packet.caption) {
          const reveal = () => {
            this.timers.delete(timer)
            if (epoch !== this.epoch) return
            if (ctx.state !== 'running') {
              fail()
              return
            }
            const wait = start + (ctx.outputLatency || 0) - ctx.currentTime
            if (wait > 0) {
              timer = setTimeout(reveal, Math.max(4, wait * 1000))
              this.timers.add(timer)
            } else show(packet.caption)
          }
          let timer
          reveal()
        }
      })
      .catch(() => {
        if (epoch === this.epoch) fail()
      })
  }
  async drained(callback) {
    const epoch = this.epoch
    await this.chain
    const check = () => {
      this.timers.delete(id)
      if (epoch !== this.epoch) return
      if (!this.busy && !this.timers.size) callback()
      else {
        id = setTimeout(check, 35)
        this.timers.add(id)
      }
    }
    let id
    check()
  }
}
