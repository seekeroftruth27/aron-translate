// What the operator may set (aron/lite.py, OFFERED). The server keeps it, and every window shows it.
// The microphone, its Gain and the voice's output are this computer's own: this browser keeps those.
import {chan} from '../shared/chan.js';
import {log} from '../shared/record.js';

export let caps={}, values={langs:'en,es'}, plan={}, menu={languages:[]};
export const pair=()=>values.langs.split(',');
export const nameOf=code=>(caps.languages||{})[code]||code;

const readers=[];
/** fn() runs at every change. */
export function onSettings(fn){ readers.push(fn); }
const tell=()=>{ for(const fn of readers) fn(); };
function take(s){
  if(!s || !s.values) return;
  values=s.values; menu=s.menu||menu; plan=s.plan||plan;
  tell();
}
export async function loadCaps(){
  try{ caps=await (await fetch('/caps?view=operator')).json(); }
  catch(e){ log('warn','the server did not answer: '+e.message); }
  take(caps.initial_settings);
}
chan.on('snapshot:settings',take);
chan.on('settings.changed',d=>take({values:{...values,...d.changes},menu:d.menu,plan:d.plan}));
/** The server has the last word: refused, or not answered, the controls go back to what it holds. */
export async function set(changes){
  try{ await chan.cmd('settings.set',{changes}); return true; }
  catch(e){ log('warn','settings: '+e.message); tell(); return false; }
}

const KEPT='ct_lite';
const kept=(()=>{ try{ return JSON.parse(localStorage.getItem(KEPT))||{}; }catch{ return {}; } })();
export const here=k=>kept[k];
export function keep(k,v){ kept[k]=v; try{ localStorage.setItem(KEPT,JSON.stringify(kept)); }catch{} }
