// Collects microphone samples and posts one second of mono audio at a time.
class WindowCollector extends AudioWorkletProcessor {
  constructor() {
    super();
    this.windowSize = sampleRate; // one second at the context's sample rate
    this.buffer = new Float32Array(this.windowSize);
    this.filled = 0;
  }
  process(inputs) {
    const channel = inputs[0] && inputs[0][0];
    if (!channel) return true;
    let offset = 0;
    while (offset < channel.length) {
      const take = Math.min(channel.length - offset, this.windowSize - this.filled);
      this.buffer.set(channel.subarray(offset, offset + take), this.filled);
      this.filled += take;
      offset += take;
      if (this.filled === this.windowSize) {
        this.port.postMessage(this.buffer.slice(0));
        this.filled = 0;
      }
    }
    return true;
  }
}
registerProcessor("window-collector", WindowCollector);
