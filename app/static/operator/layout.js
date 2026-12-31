// The page's look: light or dark, and fitting the header and the ribbon to the window.
import {themeToggleBtn} from './dom.js';

// ---- light / dark theme ----------------------------------------------------
const THEME_KEY='ct_theme';
function applyTheme(t){
  document.documentElement.dataset.theme = t==='light' ? 'light' : '';
  themeToggleBtn.title = t==='light' ? 'Switch to dark mode' : 'Switch to light mode';
  themeToggleBtn.setAttribute('aria-label', themeToggleBtn.title);
}
export function loadTheme(){
  let t=localStorage.getItem(THEME_KEY);
  if(t==='slate') t='dark'; else if(['dusk','fog','sage','parchment'].includes(t)) t='light';   // migrate old multi-theme keys
  if(!t) t=(window.matchMedia && window.matchMedia('(prefers-color-scheme: light)').matches) ? 'light' : 'dark';
  applyTheme(t);
}
themeToggleBtn.addEventListener('click',()=>{
  const next=document.documentElement.dataset.theme==='light' ? 'dark' : 'light';
  localStorage.setItem(THEME_KEY,next);
  applyTheme(next);
});

// ---- fitting the header and the ribbon to the window -----------------------
// Half a screen is a normal place for this page, so neither row may break
// unevenly. fitRibbon folds the ribbon one step at a time (f1-f4, see the CSS)
// until it fits in one line with FIT_SLACK to spare, and only with every step in
// does it let the groups wrap. fitHeader gives the lights a line of their own
// when they would not fit beside the name, and smaller pills if they need them. Both measure the real buttons, so a
// longer language, an extra light or another font cannot catch them out.
// A window resize fits from scratch; a change inside (Stop for Start, the Voice
// light, a verse pill) can only fold further, so nothing flips between its long
// and short form mid-service.
const FIT_SLACK=24;
const ribbonEl=document.querySelector('.ribbon'), topEl=document.querySelector('.top');
const RIB_STEPS=['f1','f2','f3','f4'];
// The children's widths in one line, gaps included. Only while .measuring is on:
// no wrapping and no shrinking, so each child shows the width it wants.
function rowNeed(el){
  const kids=[...el.children].filter(c=>c.getClientRects().length);
  const gap=parseFloat(getComputedStyle(el).columnGap)||0;
  return kids.reduce((w,c)=>w+c.getBoundingClientRect().width,0)+gap*Math.max(0,kids.length-1);
}
function rowRoom(el){
  const cs=getComputedStyle(el);
  return el.clientWidth-parseFloat(cs.paddingLeft)-parseFloat(cs.paddingRight)-FIT_SLACK;
}
function fitRibbon(fresh){
  const cl=ribbonEl.classList;
  if(fresh) cl.remove(...RIB_STEPS);
  cl.add('measuring');
  const room=rowRoom(ribbonEl);
  let k=RIB_STEPS.filter(s=>cl.contains(s)).length;
  while(k<RIB_STEPS.length && rowNeed(ribbonEl)>room) cl.add(RIB_STEPS[k++]);
  cl.remove('measuring');
}
const lightsEl=document.querySelector('.lights');
function fitHeader(fresh){
  const cl=topEl.classList;
  if(fresh) cl.remove('lrow','lsm');
  if(cl.contains('lsm')) return;
  cl.add('measuring');
  if(!cl.contains('lrow')){
    if(rowNeed(topEl)<=rowRoom(topEl)){ cl.remove('measuring'); return; }
    cl.add('lrow');
  }
  // On their own line: the pills' widths (#mtHealth's live inside it, unboxed).
  const pills=[...lightsEl.querySelectorAll('.pill')].filter(c=>c.getClientRects().length);
  const gap=parseFloat(getComputedStyle(lightsEl).columnGap)||0;
  const need=pills.reduce((w,c)=>w+c.getBoundingClientRect().width,0)+gap*Math.max(0,pills.length-1);
  cl.remove('measuring');
  if(need>topEl.clientWidth-FIT_SLACK) cl.add('lsm');
}
export function fitAll(fresh){ fitHeader(fresh); fitRibbon(fresh); }
let fitFrame=0, fitWidth=0;
export function fitToWindow(){ fitWidth=innerWidth; fitAll(true); }
window.addEventListener('resize',()=>{
  if(innerWidth===fitWidth) return;
  fitWidth=innerWidth;
  cancelAnimationFrame(fitFrame);
  fitFrame=requestAnimationFrame(()=>{ fitFrame=0; fitAll(true); });
});
// Changes inside either row. The live clock is left out: it ticks every second
// and its digits keep one width.
const fitWatch=new MutationObserver(recs=>{
  if(recs.every(r=>r.target===ribbonEl || r.target===topEl || r.target.parentElement?.id==='liveClock' || r.target.id==='liveClock')) return;
  if(!fitFrame) fitFrame=requestAnimationFrame(()=>{ fitFrame=0; fitAll(false); });
});
for(const el of [topEl,ribbonEl]) fitWatch.observe(el,{subtree:true,childList:true,characterData:true,
  attributes:true,attributeFilter:['class','hidden','style']});
