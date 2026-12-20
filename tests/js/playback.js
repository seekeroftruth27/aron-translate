// A plan received from the engine, used by the audio-clock tests.
import {plan} from '../../app/static/operator/settings.js';
export function playback(clauses=true){
  plan.voice={clauses,delay_s:12,styled:false};
  plan.playback={rate_steps:[[4,1.1],[10,1.25],[16,1.4]],drop_at:25,drop_to:12,
    soft:6,hard:10,cap:1.1,far:12,far2:18,maximum:1.2,step:0.02,late:30,continuation:10,safety:45};
  return plan.voice;
}
