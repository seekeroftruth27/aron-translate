// The microphone's audio, handed to the page 2048 samples at a time at the context's own rate
// (an AudioWorklet module: listen.js streams it to the server, voice.js captures a clone's).
class PcmTap extends AudioWorkletProcessor{
  constructor(){ super(); this.b=new Float32Array(2048); this.n=0; }
  process(i){
    const c=i[0]&&i[0][0];
    if(c){ for(let k=0;k<c.length;k++){ this.b[this.n++]=c[k];
      if(this.n===this.b.length){ this.port.postMessage(this.b.slice(0)); this.n=0; } } }
    return true;
  }
}
registerProcessor('pcm-tap',PcmTap);
