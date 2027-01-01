// A plan received from the engine, used by the audio-clock tests.
import {plan} from '../../app/static/operator/settings.js';
export function playback(clauses=true){
  plan.voice={clauses,delay_s:12,styled:false};
  plan.playback={rate_steps:[[4,1.1],[10,1.25],[16,1.4]],drop_at:25,drop_to:12,safety:45};
  return plan.voice;
}
