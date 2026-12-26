// Áron Lite's page (app/lite.html), by id. It imports nothing.
export const $=id=>document.getElementById(id);
export function el(tag,cls,text){
  const e=document.createElement(tag);
  if(cls) e.className=cls;
  if(text!=null) e.textContent=text;
  return e;
}
/** The line under the controls: what is wrong with the microphone or the captions. '' takes it away. */
export function say(text){ $('status').textContent=text||''; $('status').hidden=!text; }
export const saying=()=>$('status').textContent;
/** A word about what was just pressed, over the foot of the page. It goes by itself, or at a click. */
let tipTimer=0;
export function tip(text){
  clearTimeout(tipTimer); $('tip').textContent=text; $('tip').hidden=!text;
  if(text) tipTimer=setTimeout(()=>tip(''),12000);
}
$('tip').addEventListener('click',()=>tip(''));
