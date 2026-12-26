// This computer's microphones and outputs: the page's menus of them, and the sound going where they say.
//
// What was picked stays picked while it is not plugged in, and the menu and the light say so. Another
// in its place could put the voice in the room, or what is said beside the computer on the wall, and
// nobody chose that. Plugged in again, it is taken up again (capture.js swapMic, player.js route).
import {absent, listening, openMic, swapMic} from './capture.js';
import {clearLocal, localIssue} from './health.js';
import {rerouteAll, SINK_OK} from './player.js';

// What the page lends it: its menu of microphones, what it does with the outputs there are, which of the
// browser's entries they list, and what it does once it has them.
export const page={mics:null, outputs(list){}, lists:()=>true, filled(){}};

// "Microphone (2- USB Audio)": Windows numbers a device that it meets at another port.
export const plain=name=>name.replace(/\(\d+- ?/,'(');

export class DeviceMenu{
  /** first: what it says for the computer's own choice. what: what a device without a name is called.
   *  keep(): `pick` has changed, for the page to keep in this browser. */
  constructor(sel,first,what,keep){
    Object.assign(this,{sel,first,what,keep,pick:{id:'',name:''},others:null});
    sel.addEventListener('change',()=>{ this.took(); swapMic(); refreshDevices(); });
  }
  took(alike){
    const o=this.sel.selectedOptions[0]; this.pick={id:o.value,name:o.dataset.name||'',...(alike&&{alike})};
    this.others?.delete(o.value); this.keep();
  }
  /** Back to the one in use: the one picked did not open. */
  back(id){ this.sel.value=id; this.took(); }
  /** The name of what is picked, while it is not plugged in; else ''. */
  get away(){ return this.sel.selectedOptions[0]?.dataset.away?this.pick.name:''; }
  /** The devices there are now. The one picked is known by its id, or by its name where the id is a
   *  new one: with the browser's data cleared, or at another USB port. One that has been here beside
   *  it, or while it was away (others), is another of the same make, and never taken for it. As the
   *  page opens nobody knows that; where two alike have been seen (alike) only the very name will do. */
  fill(list){
    const {id,name,alike}=this.pick, like=(d,n)=>!!d.label && plain(d.label)===plain(n);
    const byName=()=>this.others ? list.find(d=>like(d,name) && !this.others.has(d.deviceId))
                                 : list.find(d=>d.label===name) || (!alike && list.find(d=>like(d,name)));
    this.sel.replaceChildren(new Option(this.first,''));
    list.forEach((d,i)=>this.add(d.label||this.what+' '+(i+1),d.deviceId,{name:d.label}));
    const there=id && (list.find(d=>d.deviceId===id) || (name && byName()));
    if(there){
      const two=alike || list.some(d=>d!==there && like(d,there.label));
      this.sel.value=there.deviceId;
      if(there.deviceId!==id || (there.label && there.label!==name) || two!==!!alike) this.took(two);
    }else if(id && name && named){ this.add('Not plugged in: '+name,id,{name,away:'1'}); this.sel.value=id; }
    if(named) this.others=new Set([...this.others||[],...list.filter(d=>d!==there).map(d=>d.deviceId)]);
  }
  add(text,value,data){ const o=new Option(text,value); Object.assign(o.dataset,data); this.sel.append(o); }
}

export let named=false;                          // the browser tells their names once it may use a microphone
export async function refreshDevices(){
  let all; try{ all=await navigator.mediaDevices.enumerateDevices(); }catch{ return; }
  if(all.length) named=all.some(d=>d.label);
  const of=kind=>all.filter(d=>d.kind===kind && page.lists(d)), {mics}=page;
  mics.fill(of('audioinput')); if(SINK_OK) page.outputs(of('audiooutput'));
  if(mics.away) localIssue('mic.away','error','The microphone is not plugged in: '+mics.away,
    'Plug it in: a service that is running goes on with it by itself. Or pick another one.');
  else clearLocal('mic.away');
  rerouteAll();
  page.filled();
}
/** Without their names there is nothing to choose by: the first look at a list of devices asks the browser. */
export async function askNames(e,refused){
  if(named || listening || !navigator.mediaDevices || (e.key && !['Enter',' ','ArrowDown','ArrowUp'].includes(e.key))) return;
  e.preventDefault();
  try{ (await openMic('')).getTracks().forEach(t=>t.stop()); }
  catch(err){ return refused(absent(err)?'No microphone is plugged in.':'The browser does not let this page use a microphone: '+err.message+'. Allow it beside the address, and look again.'); }
  await refreshDevices();
}
navigator.mediaDevices?.addEventListener?.('devicechange',async()=>{ await refreshDevices(); swapMic(); });
