// The input on the operator page (shared/devices.js), and the outputs this computer has, each by its name:
// the table in Settings › Voice says which language is spoken on which (places.js).
import {deviceSel} from './dom.js';
import {DeviceMenu, page, plain} from '../shared/devices.js';
import {oldOutput, renderStrip, saveSettings} from './settings.js';
import {renderPlaces} from './places.js';

export {askNames, named, refreshDevices} from '../shared/devices.js';

export const mics=new DeviceMenu(deviceSel,'Default device','Input',()=>saveSettings());

// `usual`: the one that this computer's own choice stands for now, where the browser says so.
export let outputs=[], usual='';
// The makes of which two have been here at once: for those only the very name will do. Kept in this browser.
const TWO='ct_outputs_alike';
const alike=new Set((()=>{ try{ return JSON.parse(localStorage.getItem(TWO))||[]; }catch{ return []; } })());
export function takeOutputs(list){
  const named=list.filter(d=>d.label && d.deviceId), own=named.find(d=>d.deviceId==='default'), n={};
  const real=named.filter(d=>d.deviceId!=='default' && d.deviceId!=='communications');
  outputs=real.map(d=>{ n[d.label]=(n[d.label]||0)+1; return {id:d.deviceId, name:d.label+(n[d.label]>1?' ('+n[d.label]+')':'')}; });
  usual=(own && real.find(d=>own.label.endsWith(d.label))?.label) || '';
  const makes=real.map(d=>plain(d.label)), before=alike.size;
  for(const m of makes) if(makes.indexOf(m)!==makes.lastIndexOf(m)) alike.add(m);
  if(alike.size>before) try{ localStorage.setItem(TWO,JSON.stringify([...alike])); }catch{}
}
/** The output of this name: at another USB port Windows puts a number in it, and it is taken for the same one
 *  unless two of that make have been here. */
export function outputOf(name){
  const same=outputs.filter(o=>plain(o.name)===plain(name));
  return outputs.find(o=>o.name===name) || (same.length===1 && !alike.has(plain(name)) ? same[0] : undefined);
}
/** Its id for the browser: '' for this computer's own choice, null while it is not plugged in. */
export function idOf(name){ return name ? outputOf(name)?.id??null : ''; }

Object.assign(page,{mics, outputs:takeOutputs, filled(){ oldOutput(); renderStrip(); renderPlaces(); }});
