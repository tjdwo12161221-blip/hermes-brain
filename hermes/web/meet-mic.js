// 회의 녹음 소리 받기 (1.6.3): 화면이 바빠도 소리가 안 빠지게 소리 전용 줄에서 4096 개씩 모아 넘김 (device.js meetMic).
class MeetMic extends AudioWorkletProcessor {
  constructor() { super(); this.b = new Float32Array(4096); this.n = 0 }
  process(inputs) {
    const x = inputs[0] && inputs[0][0]; if (!x) return true;
    for (let i = 0; i < x.length; i++) {
      this.b[this.n++] = x[i];
      if (this.n === this.b.length) { this.port.postMessage(this.b, [this.b.buffer]); this.b = new Float32Array(4096); this.n = 0 }
    }
    return true;
  }
}
registerProcessor("meet-mic", MeetMic)
