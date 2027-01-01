// This computer's microphones and outputs, and the Gain. This browser keeps what is picked.
import {$, tip} from './dom.js';
import {here, keep} from './settings.js';
import {askNames, DeviceMenu, page, refreshDevices} from '../shared/devices.js';
import {SINK_OK, sinkWhy} from '../shared/player.js';

export {refreshDevices};
export const mics=new DeviceMenu($('device'),'Default microphone','Microphone',()=>keep('mic',mics.pick)),
             outs=new DeviceMenu($('ttsOut'),'This computer’s usual output','Output',()=>keep('out',outs.pick));
if(here('mic')) mics.pick=here('mic');
if(here('out')) outs.pick=here('out');
// The browser lists the computer's own choice as a device too: the first line has it.
Object.assign(page,{mics, outputs:list=>outs.fill(list), lists:d=>d.deviceId!=='default' && d.deviceId!=='communications'});
for(const on of ['mousedown','keydown']) mics.sel.addEventListener(on,e=>askNames(e,tip));

const gain=$('gain');
function showGain(){ const v=+gain.value; $('gainV').textContent=(v>0?'+':'')+v+' dB'; }
gain.value=String(here('gain')||0); showGain();
gain.addEventListener('input',()=>{ showGain(); keep('gain',+gain.value); });

outs.sel.disabled=!SINK_OK; if(!SINK_OK) $('outHelp').textContent=sinkWhy;

const optText=sel=>sel.selectedOptions[0]?.textContent||'';
/** For the session record. */
export const devices=()=>({'Input device':optText(mics.sel),'Gain':gain.value+' dB','Voice output':optText(outs.sel)});
