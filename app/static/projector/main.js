// The projector's caption strip (app/projector.html, an ES module).
import {Channel} from '../shared/channel.js';

// ---- projector caption strip -----------------------------------------------
// Standalone page: point a ProPresenter web object here, or open it on any
// machine on the LAN (CT_LAN=1 there). It reads the wall from the server's socket,
// and polls /caption-feed whenever the socket is not open, so it works in any web
// object. The two are idempotent: a segment is reconciled by id, so one seen on both
// is applied once.
//
// The wall shows ONE PARAGRAPH, not a stack of packets. Words are appended to
// the running text and fill each line before a new one starts, so a short
// sentence never costs a whole row, nor does a change of language: only one that
// is read from the other side begins a new line (place()). The paragraph is bottom-anchored: the
// reading line is a fixed spot, new lines push the older ones up (one glide),
// and the line that falls past MAX_LINES fades away in place.
//
// What arrives is SEGMENTS: one translated unit each -- appended once and only
// ever corrected (an operator edit, or a delta stream growing into its final).
// The operator casts a growing segment in whole words only, so a word that is
// on the wall does not change under the reader unless the final rewords it.
//
// A correction is a WORD-LEVEL DIFF (align()): words that survive keep their
// very spans, a word that is replaced dissolves into its
// replacement in place, only genuinely new words fade in, and a settled word
// whose neighbour changed width slides the few pixels to its new spot rather
// than jumping. "in the house" becoming "at the house" moves one word.
//
// Motion, then, is limited to:
//   - new words coming up exactly where they will stay, on one even slope from
//     bright to dark that moves along the line at the pace set, through the
//     letters (light()); with catch-up, so a burst can never leave the wall
//     trailing the speaker;
//   - a caption's last mark fading in as the next words come: only they tell
//     whether the sentence is over (fill());
//   - a replaced word dissolving in place, and its neighbours easing along the
//     line by the width that changed;
//   - the one-line upward glide (GLIDE_MS, FLIP) when a line fills;
//   - the top line fading out when it falls past MAX_LINES (it never scrolls:
//     the paragraph is bottom-anchored, so removing it moves nothing);
//   - after 15s of silence the whole strip fades out (3s), and the wall is
//     wiped, so the next words start on a clean strip.
//
// There may be several projectors, each at a port of its own (aron/ports.py), and the server says of
// each caption which of them it is `on`: a page shows its own window's, one language at a time. Opened
// at ?lang=hu it shows Hungarian alone instead, wherever that is, also as it was said.
const cap  = document.getElementById('cap');

// Reading pace. WPS_MIN is the design number and the pace the room actually
// sees: 10 words a second is about conversational speed. Catch-up is NOT
// proportional to the backlog -- only the words beyond WPS_LEAD are hurried
// along, with a time constant, so ordinary speech reads at the floor and only
// a genuine pile-up speeds up.
let WPS_MIN=10, WPS_MAX=48; const WPS_LEAD=10, WPS_DRAIN_MS=1200, AT_ONCE=1e6;     // that fast: the whole sentence at once
const SNAP_MS=500;        // frame gap this long means the tab was suspended
const IDLE_MS=15000;      // silence before the strip fades out
const FADE_MS=3000;       // …how long that fade takes (matches #cap.idle)
const EXIT_MS=560;        // how long a retired line takes to fade away
const SLIDE_MS=220;       // a settled word easing to its new spot (0 = jump)
const GLIDE_MS=400;       // the lines moving up as a new one begins: slower drags, faster jumps
// The slope of the words coming up, in words from the first bright letter to the last dark one: half the
// pace, rounded up. 4 at 8 words a second, 10 at 19, so a letter takes about half a second at any pace.
// Both this and GLIDE_MS were picked by eye, on a page that plays a service's rhythm (2026-12-26).
const slope = wps => Math.ceil(wps/2);
const MORPH_MS=420;       // a replaced word dissolving into its replacement
const WAIT_MS=6000;       // a caption's last mark waits for the next words so long at most (fill()): of 115 an hour
                          // that those take off or change, 3 are then seen to change (2026-12-26)
const ASKED_MS=3000;      // …a question mark: without it there is no question, and who asks one pauses
let MAX_LINES=3;          // lines a single message may fill before its top scrolls off
let BOXED=false;          // a fixed-height box (CT_PROJECTOR_H / CT_PROJECTOR_MAX_H_PX): it may hold fewer
                          // than MAX_LINES, so a line its top edge would cut retires too (clippedLines)
const TOP_SLACK=.25;      // …once more than this much of the font size is cut off its top: the
                          // line box has room above the letters, so a sliver there is unseen
let LATEST_ONLY=false;    // true = show only the message being read, retiring earlier sentences
let OWN_LINE=false;       // true = each language begins a line of its own (Settings › Projector); else they share
let HIGHLIGHT=12;         // how many recent sentences stay bright; older dim (12 = all, the default)
// The operator's Wall knobs, live: words per second (0 = the sentence at
// once), lines, brightness. They arrive on the channel and in the feed,
// and once one has, the .env defaults from /caps no longer apply.
let paced=false;
function setPace(p){
  if(!p) return;
  if(p.wps!=null){ const w=+p.wps||0; WPS_MIN = w>0 ? w : AT_ONCE; WPS_MAX=Math.max(48, WPS_MIN*4); }
  if(p.highlight!=null){ HIGHLIGHT=Math.max(1, +p.highlight||1); strip.relight(); }
  if(p.own_line!=null) OWN_LINE=!!p.own_line;          // from the next words on: what is up stays as it is
  if(p.mark_waits!=null) strip.late(!!p.mark_waits);
  // The Text knobs: a line count or size change re-wraps the wall, so lines
  // past the new MAX_LINES retire at once rather than at the next word.
  let relaid=false;
  if(p.lines!=null && +p.lines>0 && +p.lines!==MAX_LINES){ MAX_LINES=+p.lines; relaid=true; }
  if(p.font!=null && +p.font>0){
    const s=(+p.font/100).toFixed(2);
    if(cap.style.getPropertyValue('--scale')!==s){ cap.style.setProperty('--scale', s); relaid=true; }
  }
  if(relaid && strip.shown()) strip.retireLines();
  strip.pump();
  if(p.wallpaper!=null) showPaper(p.wallpaper);
  if(p.strip!=null) document.body.classList.toggle('striped', !!p.strip);
  layStrip();
  paced=true;
}
// ---- the wallpaper (CT_PROJECTOR_WALLPAPER; aron/wallpaper.py) -----------------------
// The picture's id arrives with the pace; the picture is loaded first and shown once it
// has, so a projector never flashes an empty frame. A page made transparent to lie over
// ProPresenter (CT_PROJECTOR_BG=transparent) keeps no wallpaper of its own.
let paperId='', paperOff=false, paperShown='';
function showPaper(id){
  paperId=(typeof id==='string' && /^[0-9a-f]{0,16}$/.test(id)) ? id : '';
  const want=paperOff ? '' : paperId;
  if(want===paperShown) return;
  if(!want){
    paperShown=''; document.body.classList.remove('papered'); document.body.style.backgroundImage='';
    return;
  }
  const url='/wallpaper?v='+want, img=new Image();
  img.onload=()=>{
    if((paperOff ? '' : paperId)!==want) return;      // another came (or it went) while this loaded
    paperShown=want;
    document.body.style.backgroundImage='url("'+url+'")';
    document.body.classList.add('papered');
    layStrip();
  };
  img.src=url;
}
// The dark strip (CT_PROJECTOR_STRIP, the pace's `strip`) reaches from the bottom of the screen to a little above the highest
// line the wall may hold. It is fixed in size for a given layout, so it never grows and shrinks with the words.
function layStrip(){
  const r=strip.win.getBoundingClientRect(), font=parseFloat(getComputedStyle(strip.win).fontSize)||0;
  const top=strip.win.classList.contains('fill') ? r.top : r.bottom - MAX_LINES*1.3*font;
  const h=cap.getBoundingClientRect().bottom - top + .5*font;
  cap.style.setProperty('--strip', Math.max(0, Math.round(h))+'px');
}
addEventListener('resize', layStrip);
const calm = window.matchMedia && matchMedia('(prefers-reduced-motion: reduce)').matches;
const key = w => { const k=w.toLowerCase().replace(/[^\p{L}\p{N}]+/gu,''); return k||w; };
function toWords(text, seg, lang){
  const out=[], re=/\S+/g; let m;
  while((m=re.exec(text))) out.push({t:m[0], k:key(m[0]), seg, lang, el:null, si:out.length});
  return out;
}

let idleTimer=null, wipeTimer=null;
function poke(){                  // any new text revives the strip
  cap.classList.remove('idle');
  clearTimeout(idleTimer); clearTimeout(wipeTimer);
  idleTimer=setTimeout(()=>{
    cap.classList.add('idle');
    // Once it has faded, wipe: text from before a long silence has been
    // read, and the next words should not fade back in on top of it.
    wipeTimer=setTimeout(()=>strip.wipe(true), FADE_MS+100);
  }, IDLE_MS);
}
// A word is one span and must sit on ONE line. The browser may break inside
// it -- after an em dash or a hyphen ("probably—", "well-known") -- so that
// the word's head ends one line and its tail starts the next. Retirement is
// by line, judged from the head; when that line then leaves the DOM the
// orphaned tail goes with it and the whole next line jumps left by its width.
// A WORD JOINER (U+2060) either side of every dash forbids the break there;
// white-space:nowrap on the span would too, but with the trailing space
// inside the span it also stops the paragraph breaking BETWEEN words.
// Display only: the word's text and key are untouched.
const show = t => t.replace(/[-‐‑‒–—]/g, '⁠$&⁠') + ' ';
// The marks after a word: what the next words may change. (No lookbehind: ProPresenter's page may be an older Safari.)
const MARKS=/[.,;:?!…"“”„«»。，、；：？！「」『』؟،؛।۔][.,;:?!…"“”„«»。，、；：？！「」『』؟،؛।۔'’‘]*$/, ASKED=/[?？؟]/, LETTER=/[\p{L}\p{N}]/u;
// A retired line's spans stay in flow (transparent) while they fade, then
// leave the DOM together, in ONE task. One timer per span put each removal
// in its own task, and the browser may paint between tasks: a frame with the
// line half gone, the words below it pulled up and shoved sideways by the
// width of what remained, then back the next frame -- a one-frame lurch of
// every line on the wall, at every retirement.
function unmountLater(els){
  if(!els.length) return;
  setTimeout(()=>{ for(const el of els) takeOut(el); }, EXIT_MS+120);
}
function takeOut(el){             // and its paragraph (place(), below) with its last word
  const p=el.parentNode; el.remove();
  if(p && !p.firstChild) p.remove();
}

// ---- word-level diff -----------------------------------------------------
// new index -> old index, or -1. Prefix and suffix are free; LCS over the
// middle, walked forward and preferring to skip OLD words on a tie, so a word
// matches the earliest place it can (its own sentence, not a chance repeat of
// the word further on).
function align(oldK, newK){
  const map=new Array(newK.length).fill(-1);
  let p=0; while(p<oldK.length && p<newK.length && oldK[p]===newK[p]){ map[p]=p; p++; }
  let s=0;
  while(s<oldK.length-p && s<newK.length-p &&
        oldK[oldK.length-1-s]===newK[newK.length-1-s]){ map[newK.length-1-s]=oldK.length-1-s; s++; }
  const oi=oldK.slice(p,oldK.length-s), ni=newK.slice(p,newK.length-s);
  const m=oi.length, n=ni.length;
  if(!m || !n || m*n>40000) return map;   // nothing in the middle, or too big to be worth it
  const L=new Uint16Array((m+1)*(n+1));
  for(let i=m-1;i>=0;i--) for(let j=n-1;j>=0;j--)
    L[i*(n+1)+j] = oi[i]===ni[j] ? L[(i+1)*(n+1)+j+1]+1
                 : Math.max(L[(i+1)*(n+1)+j], L[i*(n+1)+j+1]);
  let i=0,j=0;
  while(i<m && j<n){
    if(oi[i]===ni[j]){ map[p+j]=p+i; i++; j++; }
    else if(L[(i+1)*(n+1)+j] >= L[i*(n+1)+j+1]) i++;
    else j++;
  }
  return map;
}
function slideOff(el){ return parseFloat(getComputedStyle(el).left)||0; }

// ---- the strip -----------------------------------------------------------
// win: the zero-height anchor, para: the paragraph in it.
function Strip(win, para){
  // The paragraph, oldest word first. {t: text, k: match key, seg: segment id, lang: its
  // language, el: its span once revealed, si: the word's index in its segment's text
  // (stays right when the front of the run has scrolled off), inked: what
  // reportInk last said of it}.
  const words=[];
  let shown=0;              // words[0..shown) have spans; the rest wait on the typewriter
  let reveal=0;             // fractional typewriter position, >= shown
  const retired=new Set();  // segment ids that have left the wall: late edits are ignored
  let speed=WPS_MIN;        // words a second, as they come up now
  let late=false, waiting=[], waitTimer=0;   // the last marks wait for the words after them, and those that do now
  function runOf(id){
    let s=-1, e=-1;
    for(let i=0;i<words.length;i++) if(words[i].seg===id){ if(s<0) s=i; e=i+1; }
    return s<0 ? null : [s,e];
  }
  // FLIP glide: mutate, then start the paragraph where it visually was and ease
  // it to its new resting place. The paragraph is bottom-anchored, so a height
  // change of dh moves everything above the reading line by exactly dh.
  function glide(mutate){
    const h0=para.offsetHeight;
    mutate();
    const dh=para.offsetHeight-h0;
    if(!dh) return;
    para.style.transition='none';
    para.style.transform='translateY('+dh+'px)';
    para.getBoundingClientRect();                  // flush styles
    para.style.transition='transform '+GLIDE_MS+'ms ease-out';
    para.style.transform='translateY(0)';
  }
  // Languages read from the same side share their lines, with a wider space where one ends and the other
  // begins (apart()). Each had a line of its own until 2027-01-01: with an interpreter, who speaks between the
  // sentences, a line in three was three words or fewer, and half were gone 2 s after their last word. The operator
  // may have it so still (OWN_LINE). One read
  // from the other side begins a new line, in a paragraph of its own: its full stops are at the end of its own
  // words, and nothing moves that is on the wall already. next: the span this one comes before, null at the end.
  function place(span, lang, next){
    const after=next && next.parentNode, dir=RTL.has(lang.split('-')[0]) ? 'rtl' : 'ltr';
    span.lang=lang;
    if(after && after.dir===dir && (!OWN_LINE || next.lang===lang || next.previousElementSibling)) return after.insertBefore(span, next);
    let p=after ? after.previousElementSibling : para.lastElementChild;
    if(!p || p.dir!==dir || OWN_LINE && p.lastChild && p.lastChild.lang!==lang){
      p=document.createElement('div'); p.lang=lang; p.dir=dir;
      para.insertBefore(p, after);                 // null appends
    }
    p.append(span);
  }
  // The space after the last word of a language. It is that word's own, so at the end of a line it takes no room.
  function apart(){
    for(let i=0;i<shown;i++) words[i].el.classList.toggle('turn', i+1<shown && words[i+1].lang!==words[i].lang);
  }
  // The last mark on the wall is a guess: the server sets it right just before the next caption goes up
  // (aron/pipeline/joins.py). Until then it is there, for its place, and not seen, so nothing that was read
  // changes. A mark may be a word of its own, as in French.
  const tail=()=>{ let i=words.length-1; while(i>0 && !LETTER.test(words[i].t)) i--; return Math.max(0,i); };
  function fill(w){                 // its text into its span
    const at=waiting.includes(w) ? w.t.search(MARKS) : -1;
    if(at<0){ w.el.textContent=show(w.t); return; }
    const mark=document.createElement('i'); mark.className='late'; mark.textContent=w.t.slice(at);
    w.el.textContent=show(w.t.slice(0,at)).slice(0,-1); w.el.append(mark, ' ');
  }
  function told(from=Infinity){     // words come after those before words[from]
    waiting=waiting.filter(w=>{
      if(words.indexOf(w)>=from) return true;
      const mark=w.el && w.el.querySelector('i'); if(mark) mark.className='';
      return false;
    });
    if(!waiting.length) clearTimeout(waitTimer);
  }
  function put(rec, i){             // give words[i] its span, in document order
    const s=document.createElement('span'); s.className='w';
    rec.el=s;
    if(late && i>=tail()){
      waiting.push(rec); clearTimeout(waitTimer);
      waitTimer=setTimeout(()=>told(), ASKED.test(rec.t) ? ASKED_MS : WAIT_MS);
    }
    fill(rec);
    let next=null;
    for(let j=i+1;j<words.length;j++) if(words[j].el){ next=words[j].el; break; }
    place(s, rec.lang, next);
    return s;
  }
  // The entrance: start dark, flush, then let the stylesheet's transition carry the word to where it rests.
  // Typed, it is lit from its first letter to its last. A mask slides over it (projector.html, .up), as many
  // words from bright to dark as the slope has, and each word begins where the one before it has got to: so
  // the words make one even slope that moves along the line. Put among others by a correction, or many in
  // one go, words fade in as they stand.
  function light(s, typed){
    if(calm) return;
    if(!typed){ s.style.opacity='0'; s.getBoundingClientRect(); s.style.opacity=''; return; }
    const n=slope(speed), ms=1000*(n+1)/speed;     // its last letter begins as the next word does
    s.classList.add('up'); s.style.setProperty('--n', n); s.style.setProperty('--up', Math.round(ms)+'ms');
    s.style.webkitMaskPosition=s.style.maskPosition=s.parentNode.dir==='rtl' ? '0 0' : '100% 0';
    s.getBoundingClientRect();
    s.style.webkitMaskPosition=s.style.maskPosition='';
    setTimeout(()=>s.classList.remove('up'), ms+100);
  }
  // The sentence being read is bright; everything before it recedes. "Being
  // read" is the LAST run on the wall, the newest segment -- so a segment dims
  // the moment its successor starts.
  function relight(){
    // The last HIGHLIGHT sentences (contiguous runs of one seg id) stay bright; everything before them dims. Walk back from the
    // reading line counting sentence boundaries; once past HIGHLIGHT, the rest is dim.
    let runs=0, brightFrom=0, prev, started=false;
    for(let i=shown-1;i>=0;i--){
      const s=words[i].seg;
      if(!started || s!==prev){ if(++runs>HIGHLIGHT){ brightFrom=i+1; break; } prev=s; started=true; }
    }
    for(let i=0;i<shown;i++) words[i].el.classList.toggle('dim', i<brightFrom);
  }
  // Which line each revealed word sits on, by layout. offsetTop is unaffected by
  // the glide transform, and rises monotonically through wrapped inline text.
  function lineOf(){
    const tops=[], out=[];
    for(let i=0;i<shown;i++){
      const t=Math.round(words[i].el.offsetTop);
      if(!tops.length || t>tops[tops.length-1]+1) tops.push(t);
      out.push(tops.length-1);
    }
    return {lines:tops.length, out};
  }
  // In a fixed-height box the wall can hold fewer lines than MAX_LINES -- a larger
  // Text size, or a band sized for smaller text -- and the box's top edge would
  // slice the oldest line in half. Count the leading lines whose tops it would cut,
  // so they retire like a line past MAX_LINES. By layout: the paragraph sits on the
  // box's bottom, so a line's top within the box is (box - paragraph height) + its
  // offsetTop -- offsetTop, which the glide transform doesn't move. The reading
  // line always stays, however small the box.
  function clippedLines(lines, out){
    const px=v=>parseFloat(v)||0, pad=shown ? px(getComputedStyle(words[0].el).paddingTop) : 0,    // offsetTop counts from above it
          lift=win.clientHeight-para.offsetHeight+pad, slack=TOP_SLACK*px(getComputedStyle(win).fontSize);
    let cut=0;
    for(let i=0;i<shown;i++){
      if(out[i]<cut) continue;                          // a later word on a line already judged
      if(lift+words[i].el.offsetTop >= -slack) break;   // this line fits, so every one below it does
      cut=out[i]+1;
    }
    return Math.min(cut, lines-1);
  }
  // The line(s) past MAX_LINES fall off the TOP. The paragraph is bottom-
  // anchored, so taking them out moves nothing below: the spans just fade, then
  // leave the DOM. Words on a line are always the earliest in the paragraph,
  // and the earliest are always revealed, so this only ever touches words[0..).
  function retireLines(){
    const {lines, out}=lineOf();
    let extra=lines-MAX_LINES;
    if(BOXED) extra=Math.max(extra, clippedLines(lines, out));
    if(extra<=0) return 0;
    let n=0; while(n<shown && out[n]<extra) n++;
    const gone=words.splice(0,n);
    shown-=n; reveal=Math.max(shown, reveal-n);
    const els=[];
    for(const w of gone){
      const el=w.el; w.el=null;
      el.classList.add('exit'); els.push(el);
    }
    unmountLater(els);
    for(const w of gone)
      if(!words.some(x=>x.seg===w.seg)) retired.add(w.seg);
    return n;
  }
  // LATEST_ONLY: retire every sentence before the one being read, so the wall
  // shows just the current message (the last segment) instead of a rolling
  // history. Called when a
  // new segment commits; harmless when the last segment is unchanged.
  function retireToLatest(){
    let lastSeg=null;
    if(words.length) lastSeg=words[words.length-1].seg;
    if(lastSeg===null) return;                 // nothing on the wall yet
    let start=-1;
    for(let i=0;i<words.length;i++) if(words[i].seg===lastSeg){ start=i; break; }
    if(start<=0) return;
    const gone=words.splice(0,start);
    shown=Math.max(0, shown-start); reveal=Math.max(shown, reveal-start);
    const ids=new Set(), els=[];
    for(const w of gone){
      ids.add(w.seg);
      if(w.el){ const el=w.el; w.el=null; el.classList.add('exit'); els.push(el); }
    }
    unmountLater(els);
    for(const id of ids) if(!words.some(x=>x.seg===id)) retired.add(id);
  }
  // Where every revealed word is, for the slide: its LAYOUT spot (x) and where
  // it is actually being drawn (vx), which differ while an earlier slide is
  // still easing it home. offsetLeft includes that relative offset, so the
  // animated `left` is subtracted back out. A slide that is cut short by the
  // next change then continues from where it visibly is, not from a jump.
  function positions(){
    const m=new Map();
    for(const w of words){
      const el=w.el; if(!el) continue;
      const off=slideOff(el);
      m.set(el, {x:el.offsetLeft-off, vx:el.offsetLeft, y:el.offsetTop});
    }
    return m;
  }
  // Replace words[start..end) with `inc`, touching only what differs.
  //   - a word present in both keeps its span (text refreshed silently if only
  //     case or punctuation changed);
  //   - between two survivors, old words are paired with new ones in order: each
  //     pair is a REPLACEMENT that reuses the span and dissolves into the new
  //     text; leftover old words are removed, leftover new words are inserted;
  //   - inserted words that land among revealed ones are revealed at once (a
  //     correction is not typed out again); those past the end wait their turn
  //     on the typewriter like any new text.
  function reconcile(start, end, inc, seg){
    const old=words.slice(start,end);
    const map=align(old.map(w=>w.k), inc.map(w=>w.k));
    const out=[], drops=[], morphs=[], retext=[];
    let oi=0, pend=[];
    const settle=(m)=>{                           // old[oi..m) vs the new words pending
      let p=0;
      for(;oi<m;oi++){
        const o=old[oi];
        if(p<pend.length){ const nw=pend[p++]; o.t=nw.t; o.k=nw.k; o.seg=seg; o.si=nw.si;
                           if(o.el) morphs.push(o); out.push(o); }
        else drops.push(o);
      }
      for(;p<pend.length;p++) out.push(pend[p]);
      pend=[];
    };
    for(let j=0;j<inc.length;j++){
      const m=map[j];
      if(m<0){ pend.push(inc[j]); continue; }
      settle(m);
      const o=old[m]; o.seg=seg; o.si=inc[j].si;
      if(o.t!==inc[j].t){ o.t=inc[j].t; if(o.el) retext.push(o); }
      out.push(o); oi=m+1;
    }
    settle(old.length);
    const before=positions(), frac=Math.max(0, Math.min(1, reveal-shown));
    words.splice(start, end-start, ...out);
    glide(()=>{
      for(const d of drops) if(d.el){ takeOut(d.el); d.el=null; }
      for(const o of retext) fill(o);
      for(const o of morphs) fill(o);
      let last=-1; for(let i=words.length-1;i>=0;i--) if(words[i].el){ last=i; break; }
      for(let i=0;i<=last;i++) if(!words[i].el) light(put(words[i], i));
      shown=last+1; reveal=Math.min(words.length, shown+frac);   // keep the typewriter's stride
      apart();
    });
    told(tail());
    relight();
    if(!calm){
      // Survivors ease along their line by however much their neighbours'
      // widths changed. A word that changed LINE is not flown across the wall
      // -- it just appears where it now belongs.
      if(SLIDE_MS) for(const [el,p] of before){
        if(!el.isConnected) continue;
        const x=el.offsetLeft-slideOff(el), dy=p.y-el.offsetTop;
        if(x!==p.x && !dy)                     // moved along its line: ease from where it is drawn
          el.animate([{left:(p.vx-x)+'px'},{left:'0px'}], {duration:SLIDE_MS, easing:'ease-out'});
      }
      for(const o of morphs)
        o.el.animate([{opacity:.15},{opacity:getComputedStyle(o.el).opacity}],
                     {duration:MORPH_MS, easing:'ease-out'});
    }
    retireLines(); reportInk(); poke(); pump();
  }

  // ---- typewriter ----------------------------------------------------------
  // Every step is scheduled TWICE: a requestAnimationFrame, and a plain timer
  // TICK_MS later. Whichever fires first runs the step and cancels the other.
  // In a normal browser rAF always wins and the timer is never seen. In a
  // render target that pauses rAF for a page it treats as hidden -- inside
  // ProPresenter's web object, an OBS browser source, any embedded view where
  // document.hidden is true -- the timer carries the typewriter at the same
  // words-per-second, so the wall reads identically either way.
  //
  // This replaced a watchdog that polled "words waiting and nothing painted for
  // 350ms -> reveal everything". It starved: a draft update ALSO counted as a
  // paint, and Soniox sends one every few hundred ms while someone is
  // speaking, so with rAF paused the wall stayed blank for the whole utterance
  // and then dumped it at the first pause -- a dozen lines landing at once, the
  // older ones fading out over the next half second. A fallback that is the
  // typewriter itself cannot be starved by traffic.
  let tick=null, tickTimer=null, lastTs=0;
  function pump(){
    if(tick!=null || tickTimer!=null || reveal>=words.length) return;
    tick=requestAnimationFrame(ts=>{ tick=null; unpump(); step(ts); });
    tickTimer=setTimeout(()=>{ tickTimer=null; unpump(); step(performance.now()); }, TICK_MS);
  }
  function unpump(){
    if(tick!=null){ cancelAnimationFrame(tick); tick=null; }
    if(tickTimer!=null){ clearTimeout(tickTimer); tickTimer=null; }
  }
  // The wall never waits at a new line. It used to, up to a second (Hold, until 2026-12-26), so that a paragraph
  // did not fly past; but captions are short now, and in 4.9 hours of services no line went sooner than 3 s after
  // its last word without the wait, while slow typing fell a minute behind with it (nothing hurried it along).
  function paint(){                  // reveal words[shown..floor(reveal))
    const n=Math.min(words.length, Math.floor(reveal));
    if(n<=shown) return;
    const typed=WPS_MIN<AT_ONCE && n-shown<=2;
    glide(()=>{ for(; shown<n; shown++) light(put(words[shown], shown), typed); apart(); });
    reportInk();
    relight();
    retireLines();
  }
  function snap(){ reveal=words.length; paint(); }
  function step(ts){
    if(reveal>=words.length){ lastTs=0; return; }
    const gap=lastTs?ts-lastTs:16; lastTs=ts;
    if(gap>=SNAP_MS){ reveal=words.length;          // hidden tab: don't type out the backlog
    } else {
      const backlog=words.length-reveal;
      speed=Math.min(WPS_MAX,
        WPS_MIN + Math.max(0, backlog-WPS_LEAD)/(WPS_DRAIN_MS/1000));
      reveal=Math.min(words.length, reveal+speed*gap/1000);
    }
    paint();
    if(reveal<words.length) pump(); else lastTs=0;
  }

  // ---- feed ----------------------------------------------------------------
  // How many words of a caption's new text have left the wall already, `first` being the first of it
  // still there: as many as had of the old text, give or take a few where those were changed too. They
  // stay off. Put back for a moment, they moved every line on the wall down by one (until 2026-12-24:
  // a join set right in a caption whose first line had scrolled off).
  function scrolledOff(first, inc){
    const n=first.si;
    return n ? [n, n+1, n-1, n+2, n-2].find(i=>inc[i] && inc[i].k===first.k) ?? n : 0;
  }
  function onSeg(id, text, done, lang){
    if(!id || !text || retired.has(id)) return;
    const run=runOf(id), before=words[run ? run[0] : words.length-1];
    let inc=toWords(text, id, (!run && lang) || (before ? before.lang : ''));      // a tool may not say which
    if(run){
      inc=inc.slice(scrolledOff(before, inc));
      if(!inc.length) retired.add(id);                 // nothing is left of it here
      reconcile(run[0], run[1], inc, id);
    }else reconcile(words.length, words.length, inc, id);
    if(LATEST_ONLY) retireToLatest();
  }
  // Its language has left this projector: its words go from between the others.
  function drop(id){ const run=runOf(id); if(run) reconcile(run[0], run[1], [], id); }
  function wipe(idle){
    unpump();
    lastTs=0;
    for(const w of words) retired.add(w.seg);
    words.length=0; shown=0; reveal=0; told();
    para.textContent=''; para.style.transition='none'; para.style.transform='';
    if(!idle) retired.clear();
  }
  // Ink: the words drawn since it last said, as [id, index in the segment's text].
  function ink(segs){
    for(let i=0;i<shown;i++){
      const w=words[i]; if(!w.el) continue;
      const tag=w.seg+'#'+w.si;
      if(w.inked!==tag){ w.inked=tag; segs.push([w.seg, w.si]); }
    }
  }
  return {win, onSeg, drop, wipe, snap, pump, relight, retireLines, ink, retired,
          late:on=>{ late=on; if(!on) told(); }, shown:()=>shown};
}
const TICK_MS=100;        // the typewriter's fallback cadence: one word per tick at WPS_MIN
const RTL=new Set(['ar','he','fa','ur','ps','sd','ug','yi','dv','ckb']);      // read from the right, as web/captions/index.html has them

const strip=Strip(document.getElementById('capWin'), document.getElementById('capRows'));

// ---- which captions are this page's ---------------------------------------
const ALONE=(new URLSearchParams(location.search).get('lang')||'').toLowerCase().split(/[,\s]+/)[0];
let window_='0';                  // the projector window at this page's port, as /caps says
const mine=(on, lang)=>ALONE ? lang===ALONE : (on||['0']).includes(window_);
function onSeg(id, text, done, on, lang){ if(mine(on, lang)) strip.onSeg(id, text, done, lang); else strip.drop(id); }
function onClear(){ clearTimeout(idleTimer); clearTimeout(wipeTimer); strip.wipe(false); }

// Same machine, instant: BroadcastChannel from the operator's own window.
// Only for a server whose projectors do not read the socket (projector_socket off).
let chan = window.BroadcastChannel ? new BroadcastChannel('aron-captions') : null;
let link=null;                    // the socket (static/shared/channel.js)
// Ink receipts: the operator's mic -> wall latency ends HERE, at the moment a
// word is actually drawn, so this window says when that was. One message per
// paint listing the words that became visible since the last, as [id, index
// in the segment's text]. Timestamps are epoch-based (timeOrigin + now): this window's
// performance clock does not share an origin with the operator's.
// Same-machine windows only -- the networked (feed) projector has no channel
// back, and the operator measures only the local wall.
function reportInk(){
  if(!chan && !(link&&link.live)) return;
  const segs=[];
  strip.ink(segs);
  const at=performance.timeOrigin+performance.now();
  if(segs.length && link && link.live) link.sensor('reveal',{at,segs});
  else if(segs.length && chan) chan.postMessage({type:'ink', at, segs});
}
if(chan) chan.onmessage = e=>{
  const m = e.data || {};
  if(m.type==='seg') onSeg(m.id, m.text, !!m.done, m.on, m.lang);
  else if(m.type==='pace') setPace(m);
  else if(m.type==='clear') onClear();
};
// Any machine: poll the server's projector store, so this page shows the
// captions even when opened on ANOTHER computer (the ProPresenter PC) over the
// LAN, where BroadcastChannel never reaches.
(function(){
  let feedRev=-1, feedEpoch=null, first=true;
  const applied={};                                  // seg id -> "text|done" already shown
  // Names this page to the server, which counts the projectors polling for
  // the operator's Projector light (the outputs' status, on the channel).
  const pid=Math.random().toString(36).slice(2,10);
  async function poll(){
    try{
      if(Date.now()<waitUntil || (link && link.live)) return setTimeout(poll, 250);
      const r=await fetch('/caption-feed?since='+feedRev+'&pid='+pid+(ALONE?'&lang='+encodeURIComponent(ALONE):''),{cache:'no-store'});
      take(await r.json());
    }catch(e){}
    setTimeout(poll, 250);                            // ~4x/second
  }
  // The whole wall, from the poll or the socket's snapshot.
  function take(d){
      if(d.epoch!==feedEpoch){                        // new session (Clear) or first load
        if(feedRev!==-1){ onClear(); for(const k in applied) delete applied[k]; }
        feedEpoch=d.epoch; first=true;
      }
      if(d.changed){
        feedRev=d.rev;
        if(d.pace) setPace(d.pace);
        let segs=d.segs||[];
        // Joining mid-service: the last MAX_LINES segments as context, and
        // everything before them RETIRED, not merely left out of this
        // pass. Leaving it out was a bug: the store returns every segment
        // it holds (40) on every change, so segments skipped here were
        // unknown to the page on the next change and poured onto the wall
        // in order, after the live text, at catch-up speed -- five minutes
        // of sermon scrolling past because the projector was switched on
        // late. Retired ids are ignored for good, an operator's later edit
        // to one of those rows included.
        for(const x of segs) if(!mine(x.on, x.lang)){ strip.drop(x.id); delete applied[x.id]; }
        segs=segs.filter(x=>mine(x.on, x.lang));
        if(first){
          for(const x of segs.slice(0,-MAX_LINES)) strip.retired.add(x.id);
          segs=segs.slice(-MAX_LINES);
        }
        for(const s of segs){
          const v=(s.text||'')+'|'+(s.done?1:0);
          if(applied[s.id]===v) continue;
          applied[s.id]=v;
          onSeg(s.id, s.text, !!s.done, s.on, s.lang);
        }
        if(first) strip.snap();                         // …and don't type the backlog out
        first=false;
      }
  }
  // The socket: the wall as it stands, then each change. Three seconds to open
  // before the poll starts; whenever it is not open the poll takes over.
  let waitUntil=Date.now()+3000;
  window.projectorSocket=function(on){
    if(!on || !window.WebSocket){ waitUntil=0; return; }
    if(chan){ chan.close(); chan=null; }
    link=new Channel({url:(location.protocol==='https:'?'wss':'ws')+'://'+location.host+'/ws'+(ALONE?'?lang='+encodeURIComponent(ALONE):''),
                      topics:['wall'],role:'view'});
    const seen=()=>{ feedRev=-2; };                   // a poll after this asks for everything
    link.on('snapshot:wall',d=>{ take({changed:true,...d}); });
    link.on('wall.caption',d=>{ seen();
      const v=(mine(d.on,d.lang)?'':'elsewhere ')+(d.text||'')+'|'+(d.final?1:0);
      if(applied[d.cap]===v) return;
      applied[d.cap]=v; onSeg(d.cap,d.text,!!d.final,d.on,d.lang); });
    link.on('wall.clear',d=>{ seen(); onClear(); for(const k in applied) delete applied[k]; feedEpoch=d.epoch; });
    link.on('wall.pace',p=>{ seen(); setPace(p); });
    // An update left this page behind: the same server serves the newer one.
    link.on('refused',()=>{ link=null; waitUntil=0; });
    link.open();
  };
  poll();
})();
// Áron Lite: the page is a window on the projector's screen (app/projector.html, #tip).
function asWindow(){
  const body=document.body, tip=document.getElementById('tip'); let rest=0;
  const filled=()=>!!document.fullscreenElement || innerHeight>=screen.height-1;       // F11 is the second
  const stir=ms=>{
    clearTimeout(rest); body.classList.remove('still'); tip.classList.toggle('on',!filled());
    rest=setTimeout(()=>{ tip.classList.remove('on'); body.classList.add('still'); },ms);
  };
  body.classList.add('window');
  addEventListener('mousemove',()=>stir(2500));
  document.addEventListener('fullscreenchange',()=>stir(1000));
  addEventListener('dblclick',()=>{
    if(document.fullscreenElement) document.exitFullscreen();
    else document.documentElement.requestFullscreen?.().catch(()=>{});
  });
  if(window.name==='aronProjector') stir(8000); else body.classList.add('still');      // Screen opened it: someone is there
}
// Fixed size / placement for a ProPresenter media/browser box (CT_PROJECTOR_*
// via /caps).
fetch('/caps').then(r=>r.json()).then(c=>{
  window_=c.projector_screen||'0';               // before the socket opens, or the poll begins
  window.projectorSocket(!!c.projector_socket);
  if(c.projector_window) asWindow();
  const win=strip.win;
  const w=+c.projector_w||0, h=+c.projector_h||0, bg=(c.projector_bg||'').trim(),
        font=+c.projector_font||0, bottom=+c.projector_bottom||0, maxh=+c.projector_max_h||0,
        left=+c.projector_left||0, right=+c.projector_right||0;
  // Reveal scope + pacing.
  if(!paced && +c.projector_lines>0) MAX_LINES=+c.projector_lines;
  // as the operator page sizes it: 2 lines a little larger to fill the space
  if(!paced && MAX_LINES<=2) cap.style.setProperty('--scale', 1.15);
  LATEST_ONLY = c.projector_latest_only==null ? false : !!+c.projector_latest_only;
  if(!paced && c.projector_highlight!=null){ HIGHLIGHT=Math.max(1, +c.projector_highlight||1); strip.relight(); }
  if(bg) document.body.style.background=bg;
  paperOff = bg.toLowerCase()==='transparent';
  paperShown=''; showPaper(paperId);    // the background shorthand above cleared a picture already up
  // Fixed caption text size (px) overrides the window-scaled default -- essential
  // in a short lower-third media box where the default comes out tiny.
  if(font>0) cap.style.setProperty('--font', 'calc('+font+'px * var(--scale,1))');   // the Text size knob still scales it
  // Left/right margins (px) override the default 6vw gutter, to line the caption up
  // with a lower-third graphic or tighten it into a fixed box.
  if(left>0) cap.style.paddingLeft=left+'px';
  if(right>0) cap.style.paddingRight=right+'px';
  // Place the strip within a full-height page: lift it up from the bottom edge, and
  // cap its height (clip the oldest lines) so it stays inside a lower-third band.
  if(bottom>0) cap.style.paddingBottom=bottom+'px';
  if(maxh>0){
    // A REAL height, not max-height. #cap is bottom-anchored and its only content
    // (#capWin) is a zero-height anchor, so max-height leaves #cap ~0px tall and
    // overflow:hidden then clips the upward-growing paragraph away entirely --
    // the band renders but no text shows. Giving #cap a real height makes it a
    // band pinned at the bottom; filling the anchor (#capWin) to that height
    // keeps the reading line at the band's bottom, so only the OLDEST lines
    // clip off the top.
    cap.style.height=maxh+'px'; cap.style.overflow='hidden';
    win.classList.add('fill');
    BOXED=true;
  }
  if(w>0 || h>0){
    cap.style.left='0'; cap.style.right='auto'; cap.style.top='0'; cap.style.bottom='auto';
    if(w>0) cap.style.width=w+'px';
    if(h>0) cap.style.height=h+'px';
    cap.style.overflow='hidden';
    win.classList.add('fill');   // lines anchor to the box's bottom, not its top
    if(h>0) BOXED=true;        // a width alone leaves the height free
  }
  if(BOXED && strip.shown()) strip.retireLines();   // text already up when the box size landed
  layStrip();
}).catch(()=>{ window.projectorSocket(false); });
layStrip();
poke();  // start visible, fade if nothing arrives
