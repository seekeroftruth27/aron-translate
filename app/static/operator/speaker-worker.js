// The voiceprint model, off the page's main thread (speaker.js): a run takes a few hundred
// milliseconds on a slow computer, every 4 s, and on the main thread that would hold up the
// voice's playback and the microphone's frames. The same onnxruntime-web the page loads.
//   {load: model url, wasm: its runtime's folder}  ->  {ready} | {loadError}
//   {id, run: Float32Array of 16 kHz samples}      ->  {id, print, ms} | {id, error}
importScripts('/vad/ort.wasm.min.js');
let session=null;
onmessage=async e=>{
  const m=e.data;
  if(m.load){
    try{
      ort.env.wasm.wasmPaths=m.wasm; ort.env.wasm.numThreads=1;
      session=await ort.InferenceSession.create(m.load);
      postMessage({ready:true});
    }catch(err){ postMessage({loadError:String(err&&err.message||err)}); }
    return;
  }
  try{
    const t0=performance.now();
    const out=await session.run({[session.inputNames[0]]:new ort.Tensor('float32',m.run,[1,m.run.length])});
    const p=Float32Array.from(out[session.outputNames[0]].data);
    postMessage({id:m.id, print:p, ms:performance.now()-t0},[p.buffer]);
  }catch(err){ postMessage({id:m.id, error:String(err&&err.message||err)}); }
};
