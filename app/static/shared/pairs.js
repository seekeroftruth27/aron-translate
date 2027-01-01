// The transcript as it is read: what was heard, beside it what was made of exactly those words, and a row for
// each packet of the voice.
//
// The record's rows are what was heard, cut where the stream or the pace has it; the captions are cut elsewhere
// (aron/pipeline/packets.py). So the Original is one text here, in the order it was said, and the language shown
// says where its rows end: with each packet of its voice, at a full stop as a rule. A row's left side has the words
// that its right side translates, all of them and no other. Another tag picked, and the same words are cut as that
// language's captions have them.
//
// Nothing here touches the page: transcript.js draws the rows, and the record's own page (session.html) reads them.

// What ends a sentence, in every language Áron hears (scripts/languages.py SENTENCE_ENDS), a quotation closed or not.
export const ENDED=/[.!?…。！？।॥۔؟]["'’”“»」)\]]*$/;
const NEAR=300, PAUSE=8000;            // ms: a word begins no further apart than that in two streams; a silence that ends a row
const HESITANT=2;                      // so few words between two captions are the next one's: its stream did not hear them
const MARK=/^[^\p{L}\p{N}]+$/u;         // a mark standing alone (a French closing quotation) is of the words before it
const STOP=/^\s*[.,;:!?…]+$/, STOPPED=/[.,;:!?…]["'’”»)]*$/;      // ... and where a row was cut before Soniox was sure of its mark, that comes twice

/** The pieces a text may be cut at, each with the space before it: its words, or as the server says (upto). */
export function units(text,upto){
  if(!upto) return text.match(/\s*\S+/g)||[];
  let at=0; return upto.map(k=>text.slice(at,at=k));
}
/** What a row of the record has in a language: its own caption, or one of its more. own(row): whose its own is,
 *  where it does not say (one or two languages). */
export const cellOf=(j,lang,own=()=>lang)=>(j.tgt||j.shown||j.joined) && (j.lang||own(j))===lang ? j : (j.more||{})[lang];

/** rows: the record's, in their order. lang: the language shown. More of the page's, as it has it:
 *    own(row)      the language of a row's own caption, where the row does not say
 *    said(row)     its words where they are not row.src any more: {text, at?, upto?}
 *    live          the words being heard: {seq, text, tail, at?, upto?}
 *    text(cap)     a caption set right since it was written in its row, or undefined
 *    note(row)     why nothing is made of it, or ''
 *    drafts        [{n, text, err}]: a translation as it comes, or what went wrong, by its row's number
 *  -> rows, the oldest first:
 *    kind    'said' (translated), 'own' (said in this language), 'held' (note says why), 'bare' (nothing came of it),
 *            'now' (its translation is still to come)
 *    src     [{n, text, waits?}]: what was heard, row by row of the record; waits: its translation is still to come,
 *            or the words themselves may still change
 *    tgt     [{cap?, n, from, to, text, whole, by, marks, draft?, err?}]: captions, or parts of them; from, to: which
 *            of the caption's characters (whole: all of it); marks: where in it a packet of the voice begins that the
 *            Original does not show
 *    over    it is whole: the next words begin another
 *    lang    the language it was said in
 *    ends    the rows of the record whose last word is here
 *    begins  the row of the record whose first word is its first, or 0; lo, hi: the rows of the record it is made of */
export function pairs(rows,lang,{own,said,live,text,note=()=>'',drafts=[]}={}){
  // the Original, piece by piece
  const W=[], first=new Map(), after=new Map();
  for(const j of rows){
    if(!j || !j.n) continue;
    const now=!!live && j.seq===live.seq && !j.src, r=now?{text:live.text+(live.tail||''),at:live.at,upto:live.upto}:(said&&said(j))||{text:j.src||'',at:j.at,upto:j.upto};
    first.set(j.n,W.length);
    const us=units(r.text,r.upto), solid=now?live.text.trimEnd().length:Infinity;
    // words set right since may be more or fewer than those whose places are known
    const at=!(r.at&&r.at.length)?()=>null:r.at.length===us.length?i=>r.at[i]:i=>r.at[Math.round(i*(r.at.length-1)/Math.max(1,us.length-1))];
    let k=0;
    us.forEach((t,i)=>{ k+=t.length; if(W.length && STOP.test(t) && STOPPED.test(W.at(-1).t)) return; W.push({j,now,t:i||r.upto||/^\s/.test(t)||!W.length?t:' '+t,at:at(i),first:!i,waits:k>solid}); });
    after.set(j.n,W.length);
  }
  // the language's captions
  const C=[];
  rows.forEach((j,x)=>{
    const h=j&&j.n&&cellOf(j,lang,own);
    if(!h || !h.tgt) return;
    const ps=h.packets&&h.packets.length?h.packets:[{len:h.tgt.length,ends:[h.tgt.length]}];     // from before: a row each
    let at=0;
    ps.forEach((p,i)=>{
      const was=i<ps.length-1?h.tgt.slice(at,at+p.len):h.tgt.slice(at), now=text&&p.cap!=null?text(p.cap):undefined;
      at+=p.len+1;
      C.push({p,j,x,was:was.length,text:now===undefined?was:now,by:p.by||(h.route?h.by||'':''),edited:!!(h.edits&&h.edits.length)});
    });
  });
  const R=[]; let row=null, last=-1;                             // last: where the newest word in a row began
  const start=(kind,more)=>{ R.push(row={kind,src:[],tgt:[],over:false,ends:[],lang:'',begins:0,lo:Infinity,hi:0,...more}); };
  const madeOf=n=>{ row.lo=Math.min(row.lo,n); row.hi=Math.max(row.hi,n); };
  const put=w=>{
    if(!row.src.length && w.first) row.begins=w.j.n;
    madeOf(w.j.n);
    const s=row.src.at(-1);
    if(s && s.n===w.j.n && !s.waits===!w.waits) s.text+=w.t; else row.src.push({n:w.j.n,text:w.t,...(w.waits&&{waits:true})});
    row.lang=w.j.src_lang||row.lang;
    if(w.at!=null) last=w.at;
    if(!w.now && w===W[after.get(w.j.n)-1]) row.ends.push(w.j.n);
  };
  const kindOf=w=>note(w.j) ? 'held' : w.j.src_lang===lang ? 'own' : '';     // of the words being heard no language is known yet
  const late=at=>at!=null && last>=0 && at-last>PAUSE;
  /** Words that no caption has. waiting: one may still come. */
  const alone=(a,b,waiting)=>{
    for(let i=a;i<b;i++){
      const w=W[i], kind=kindOf(w)||(waiting?'now':'bare'), why=kind==='held'?note(w.j):'';
      const goes=row && (!row.over || row.src.length && MARK.test(w.t)) && !late(w.at)
        && (row.kind===kind && (row.note||'')===why || kind==='now' && (row.kind==='said' && same(w) || row.kind==='own'));
      if(!goes) start(kind,why?{note:why}:{});
      if(kind==='now') row.waits=w.waits=true;
      put(w);
      if(ENDED.test(w.t)) row.over=true;
    }
  };
  const same=w=>!w.j.src_lang || !row.lang || w.j.src_lang===row.lang;
  /** Past the last piece, of those from lo to hi, that was begun by a moment: the one begun nearest to it. */
  const upto=(lo,hi,ms)=>{
    let k=hi-1; while(k>=lo && !(W[k].at<=ms+NEAR)) k--;
    while(k>lo && ms-W[k-1].at<W[k].at-ms) k--;
    return k+1;
  };
  /** Back from b, the first piece begun at a moment or after it: the one begun nearest to it. */
  const since=(b,ms)=>{
    let k=b;
    for(;k>0;k--){
      const at=W[k-1].at, next=k<b?W[k].at:Infinity;
      if(at==null || at>next) break;                             // from before the words had places; or not in the order of time there
      if(at<ms && ms-at>Math.min(next-ms,NEAR)) break;
    }
    return k;
  };
  // Where the words of each caption are. It is kept with the row that its last word is in; one of several rows, with the
  // first of them, and the others say so (joined). A row can be cut in two after it was given its captions, while its words
  // were still being heard (a language was taken away then): the rest of it has no caption, and the words' times tell.
  for(const c of C){
    const of=c.p.of, lo=first.get(c.j.n);
    let hi=after.get(c.j.n), n=c.x+1;
    const goOn=()=>{ hi=Math.max(hi,after.get(rows[n].n)||0); n++; };
    while(n<rows.length && rows[n] && (cellOf(rows[n],lang,own)||{}).joined===c.j.n) goOn();
    const off=w=>w && w.at!=null ? Math.abs(w.at-of[1]) : Infinity;
    while(of && n<rows.length && rows[n] && !cellOf(rows[n],lang,own) && (W[hi-1]||{}).at!=null && off(W[first.get(rows[n].n)])<off(W[hi-1])) goOn();
    const timed=!!of && (lo===hi || W[lo].at!=null);
    c.b=timed ? Math.max(lo,upto(lo,hi,of[1])) : hi;
    c.a=timed ? since(c.b,of[0]) : lo;
  }
  C.forEach((c,k)=>{ c.k=k; });
  C.sort((x,y)=>x.b-y.b || x.k-y.k);                             // one made late is of words from before
  let i=0;                                                       // the next piece of the Original
  for(const c of C){
    const {of,ends=[],mid=[]}=c.p, b=Math.max(i,c.b);
    let a=Math.min(b,Math.max(i,c.a));
    if(a>i && a-i<=HESITANT && !W.slice(i,a).some(kindOf) && of && of[0]-(W[a-1].at??of[0])<PAUSE) a=i;
    alone(i,a,false);
    const w=W[a];
    if(!row || row.over || row.kind!=='said' || (w && a<b && !same(w)) || (of && late(of[0]))) start('said');
    // a sentence that ends inside a caption ends a row there, where the Original shows it too
    const place=new Map(mid), cuts=ends.filter(e=>e<c.was).sort((x,y)=>x-y);
    let from=0, k=a, marks=[];
    const part=(to,z,over)=>{
      for(;k<z;k++) put(W[k]);
      const t=c.text.slice(from,to).trim();
      if(t) row.tgt.push({cap:c.p.cap,n:c.j.n,from,to,text:t,whole:c.text,by:c.by,edited:c.edited,...(marks.length&&{marks:marks.map(e=>e-from)})});
      madeOf(c.j.n); row.over=over; from=to; marks=[];
      if(!row.lang) row.lang=c.j.src_lang||'';
    };
    for(const e of cuts){
      if(!place.has(e)){ marks.push(e); continue; }
      part(e,Math.max(k,upto(k,b,place.get(e))),true);
      start('said');
    }
    part(c.text.length,b,ends.some(e=>e>=c.was));
    i=Math.max(i,b);
    if(of) last=Math.max(last,of[1]);
  }
  alone(i,W.length,true);
  for(const d of drafts){
    const has=r=>r.src.some(s=>s.n===d.n), at=R.find(r=>r.waits && has(r)) || R.findLast(has);
    if(at) at.tgt.push({n:d.n,from:0,to:d.text.length,text:d.text,whole:d.text,by:'',draft:!d.err,...(d.err&&{err:true})});
  }
  for(const r of R) if(r.src[0]) r.src[0].text=r.src[0].text.trimStart();
  return R;
}
