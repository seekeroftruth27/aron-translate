// About this service: what it is, and the names that will be said. The box behind the first button at the top right.
// Soniox, the Router and the Model are told of it (scripts/about_note.py). It is saved as the box closes, whatever
// closes it, and stays until it is changed; the button is lit while something is in it, and its tip says what.
import {$} from './dom.js';
import {log} from './diag.js';
import {saveSettings} from './settings.js';

const btn=$('aboutBtn'), panel=$('aboutPanel'), box=$('aboutText'), count=$('aboutN');
const TIP='About this service: fewer misheard names', MOST=+box.getAttribute('maxlength');
/** What is saved. */
export let about='';
let shown='';                                     // what the box had in it as it was opened, or was last told

function render(){
  btn.classList.toggle('on',!!about);
  btn.title=about ? 'About this service:\n'+about : TIP;
}
function measure(){
  const n=box.value.length;
  count.textContent=n+' / '+MOST;
  count.classList.toggle('full',n>=MOST);
}
/** Saved here before, or changed in another window: not over what is being typed. */
export function takeAbout(v){
  about=v||'';
  if(panel.hidden || box.value===shown){ box.value=shown=about; measure(); }
  render();
}
function open(){
  box.value=shown=about; measure();
  panel.hidden=false; btn.setAttribute('aria-expanded','true');
  box.focus(); box.setSelectionRange(box.value.length,box.value.length);
}
function close(){
  // Hand focus back to the page: the shortcuts ignore a focused control.
  if(panel.contains(document.activeElement)) document.activeElement.blur();
  panel.hidden=true; btn.setAttribute('aria-expanded','false');
  const v=box.value.trim();
  if(v===shown || v===about) return;
  about=v; render(); saveSettings();
  log('info','about this service: '+(v ? v.length+' characters' : 'nothing'));
}
btn.addEventListener('click',()=>{ if(panel.hidden) open(); else close(); });
$('aboutDone').addEventListener('click',close);
box.addEventListener('input',measure);
// Pressed, or tabbed to, elsewhere. The press itself, not the click it becomes: a button such as Start then finds the
// note saved, and marking text past the edge of the box does not close it.
const left=e=>{ if(!panel.hidden && !panel.contains(e.target) && !btn.contains(e.target)) close(); };
document.addEventListener('pointerdown',left,true);
document.addEventListener('focusin',left);
document.addEventListener('keydown',e=>{ if(e.key==='Escape' && !panel.hidden) close(); });
render(); measure();
