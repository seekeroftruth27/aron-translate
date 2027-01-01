// Which words stand beside which (app/static/shared/pairs.js): the rows an operator reads, out of the record's.
import {test} from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import {ENDED, pairs, units} from '../../app/static/shared/pairs.js';

const ROOT=path.join(import.meta.dirname,'..','..');
/** A row of the record: its words, the first begun at `from`, one every 100 ms (or where each is said to have been). */
const heard=(n,src,from,o={})=>({n,seq:n,src,src_lang:'en',at:src.split(' ').map((_,i)=>from+100*i),...o});
/** A caption, kept with a row: [text, where its first word began and its last, ends, more]. */
const cell=(...caps)=>({tgt:caps.map(c=>c[0]).join(' '),packets:caps.map(([t,of,ends,o],i)=>({cap:'s'+of[0]+'.'+i,of,len:t.length,...(ends&&{ends}),...o}))});
const said=(rows,lang='es',o)=>pairs(rows,lang,o).map(r=>[r.src.map(s=>s.text).join(''), r.tgt.map(t=>t.text).join(' | '), r.kind+(r.over?'.':'')]);

test('what ends a sentence is what the voice stops at', ()=>{
  const py=fs.readFileSync(path.join(ROOT,'scripts','languages.py'),'utf8'), marks=[.../SENTENCE_ENDS = "(.*)"/.exec(py)[1]];
  assert.ok(marks.length>9);
  for(const m of marks) for(const w of ['x'+m,'x'+m+'”']) assert.ok(ENDED.test(w), w);
  for(const w of ['x','x,','x:','3.5','x…y']) assert.ok(!ENDED.test(w), w);
});

test('a row has the words its captions translate, wherever the record cut them', ()=>{
  // The Original was cut after "corrected.", the captions after "those": the second stood beside the next sentence.
  const rows=[heard(1,'We should be able to correct those who need to be corrected.',0,{more:{es:cell(['deberíamos poder corregir a quienes',[0,600]])}}),
              heard(2,'So the church may go on.',2000,{more:{es:cell(['necesitan ser corregidos.',[700,1100],[25]],['Así la iglesia avanza.',[2000,2500],[22]])}})];
  assert.deepEqual(said(rows), [
    ['We should be able to correct those who need to be corrected.','deberíamos poder corregir a quienes | necesitan ser corregidos.','said.'],
    ['So the church may go on.','Así la iglesia avanza.','said.']]);
});

test('a row cut in two after it was given its captions', ()=>{
  // Spanish and Ukrainian, and a language taken away while "and stayed there." was still being heard (seed 92, 2026-12-25).
  const cut=(o={})=>[heard(1,'Then he went, up the hill',0,{more:{es:cell(['Luego fue,',[0,200],[10]])}}),
              heard(2,'and sat down,',600,{more:{es:cell(['subió al monte y se sentó,',[300,800]],['y se quedó allí.',[1100,1300],[16]])}}),
              heard(3,'and stayed there.',1100,o), heard(4,'Good.',2000,{more:{es:cell(['Bien.',[2000,2000],[5]])}})];
  const whole=[['Then he went,','Luego fue,','said.'],['up the hill and sat down, and stayed there.','subió al monte y se sentó, | y se quedó allí.','said.'],['Good.','Bien.','said.']];
  assert.deepEqual(said(cut()), whole);
  // One with a caption of its own is no part of it, nor is one that nothing came of.
  assert.deepEqual(said(cut({more:{es:cell(['y allí.',[1100,1300],[7]])}}))[2], ['and stayed there.','y allí.','said.']);
  const lost=[heard(1,'He sat down.',0,{more:{es:cell(['Se sentó.',[0,240],[9]])}}), heard(2,'And stayed there.',500), heard(3,'Good.',2000,{more:{es:cell(['Bien.',[2000,2000],[5]])}})];
  assert.deepEqual(said(lost), [['He sat down.','Se sentó.','said.'],['And stayed there.','','bare.'],['Good.','Bien.','said.']]);
});

test('a row ends where a packet of the voice does: in the middle of a sentence, where it was cut there', ()=>{
  const rows=(...ends)=>[heard(1,'If you love someone, you show the way.',0,{tgt:'x',lang:'ro',more:{es:cell(['Si amas a alguien,',[0,300],ends[0]],['muestras el camino.',[400,700],[19]])}})];
  assert.deepEqual(said(rows()), [['If you love someone, you show the way.','Si amas a alguien, | muestras el camino.','said.']]);
  assert.deepEqual(said(rows([18])), [['If you love someone,','Si amas a alguien,','said.'],['you show the way.','muestras el camino.','said.']]);
});

test('a sentence that ends inside a caption ends a row there', ()=>{
  const rows=o=>[heard(1,'He is good. And then he went',0,{more:{es:cell(['Él es bueno. Y luego se fue',[0,600],[12],o])}})];
  const cut=pairs(rows({mid:[[12,200]]}),'es');
  assert.deepEqual(cut.map(r=>[r.src[0].text,r.tgt[0].text,r.tgt[0].from,r.tgt[0].to,r.over]), [['He is good.','Él es bueno.',0,12,true],['And then he went','Y luego se fue',12,27,false]]);
  // Where the Original has no mark to go by, the caption stays whole, and says where the voice begins again.
  const [whole,...none]=pairs(rows(),'es');
  assert.deepEqual([whole.src[0].text, whole.tgt[0].text, whole.tgt[0].marks, none.length], ['He is good. And then he went','Él es bueno. Y luego se fue',[12],0]);
});

test('the same word begins at the same moment in every stream, or nearly', ()=>{
  const rows=[heard(1,'But have the light of life. See, once',0,{at:[0,300,700,900,1080,2000,3000,3300],
    more:{es:cell(['sino que tendrá la luz de la vida.',[60,2090],[34]],['Verán, una vez',[2880,3300]])}})];
  assert.deepEqual(said(rows).map(r=>r[0]), ['But have the light of life.','See, once']);
});

test('what was said in the language shown, what is held, and what nothing came of', ()=>{
  const rows=[heard(1,'Bună ziua. Pace',0,{src_lang:'ro',more:{es:cell(['Buenos días.',[0,100],[12],{mid:[]}],['Paz',[200,200]])}}), heard(2,'to you all. Welcome',1000),
              heard(3,'la la la',2000,{seq:9}), heard(4,'so then we were lost',3000), heard(5,'Come in.',4000,{more:{ro:cell(['Intrați.',[4000,4100],[8]])}})];
  const o={note:j=>j.seq===9?'(music)':''};
  assert.deepEqual(said(rows,'ro',o), [['Bună ziua.','','own.'],['Pace','','own'],['to you all. Welcome'.slice(0,11),'','bare.'],['Welcome','','bare'],['la la la','','held'],
    ['so then we were lost','','bare'],['Come in.','Intrați.','said.']]);
  assert.equal(pairs(rows,'ro',o)[4].note, '(music)');
  assert.deepEqual(said(rows.slice(0,1),'es'), [['Bună ziua.','Buenos días.','said.'],['Pace','Paz','said']]);
});

test('the words being heard: with the sentence they go on with, or a row of their own', ()=>{
  const row=heard(1,'If you love someone,',0,{tgt:'x',lang:'ro',more:{es:cell(['Si amas a alguien,',[0,300]])}});
  const live={seq:2,text:' you show the way. And',tail:' he',at:[400,500,600,700,1500,1600]};
  const [a,b]=pairs([row,{n:2,seq:2}],'es',{live});
  assert.deepEqual([a.src.map(s=>s.text),a.tgt[0].text,a.kind,a.over,a.waits], [['If you love someone,',' you show the way.'],'Si amas a alguien,','said',true,true]);
  assert.deepEqual([b.src,b.kind], [[{n:2,text:'And he',waits:true}],'now']);
  // Its stream has captioned some of them already: they are in no row twice.
  const more={n:2,seq:2,more:{es:cell(['muestras el camino.',[400,700],[19]])}};
  assert.deepEqual(said([row,more],'es',{live}), [['If you love someone, you show the way.','Si amas a alguien, | muestras el camino.','said.'],['And he','','now']]);
  // ... and is ahead of the Original, whose words come a moment later.
  assert.deepEqual(said([row,more],'es'), [['If you love someone,','Si amas a alguien, | muestras el camino.','said.']]);
  // After words in the language shown they go on with those: which language they are in is not known yet.
  const own=[heard(1,'Bună ziua,',0,{src_lang:'ro'}),{n:2,seq:2}];
  assert.deepEqual(said(own,'ro',{live:{seq:2,text:' fraților. Să',tail:''}}), [['Bună ziua, fraților.','','own.'],['Să','','now']]);
});

test('a mark that comes twice is shown once', ()=>{
  const rows=[heard(1,'and has given to us,',0,{more:{es:cell(['y nos ha dado',[0,400]])}}), heard(2,', it should radiate.',500,{at:[500,500,600,700],more:{es:cell(['debe irradiarse.',[500,700],[16]])}})];
  assert.deepEqual(said(rows).map(r=>r[0]), ['and has given to us, it should radiate.']);
  assert.deepEqual(said([heard(1,'He said – so … yes',0)],'en').map(r=>r[0]), ['He said – so …','yes']);
});

test('a mark standing alone is of the words before it', ()=>{
  const rows=[heard(1,'Il dit : « Viens. » Puis il part.',0,{src_lang:'fr'})];
  assert.deepEqual(said(rows,'fr').map(r=>r[0]), ['Il dit : « Viens. »','Puis il part.']);
});

test("a translator's: as it comes, what went wrong, and several rows in one call", ()=>{
  const rows=[heard(1,'Una zi',0,{src_lang:'ro',tgt:'One day',lang:'en',by:'m'}), heard(2,'bună.',200,{src_lang:'ro',joined:1,lang:'en'}), heard(3,'Apoi',900,{src_lang:'ro'})];
  assert.deepEqual(said(rows,'en',{own:()=>'en'}), [['Una zi bună.','One day','said.'],['Apoi','','now']]);
  rows[0].packets=[{cap:'a',of:[0,200],len:7}];                                 // its sentence goes on: the words that follow wait beside it
  const beside=drafts=>pairs(rows,'en',{own:()=>'en',drafts}).map(r=>[r.src.map(s=>s.text).join(''),...r.tgt.map(t=>[t.text,!!t.draft,!!t.err])]);
  assert.deepEqual(beside([]), [['Una zi bună. Apoi',['One day',false,false]]]);
  assert.deepEqual(beside([{n:3,text:'Then'}]), [['Una zi bună. Apoi',['One day',false,false],['Then',true,false]]]);
  assert.deepEqual(beside([{n:3,text:'⚠ stalled',err:true}]), [['Una zi bună. Apoi',['One day',false,false],['⚠ stalled',false,true]]]);
  assert.deepEqual(beside([{n:7,text:'nowhere'}]), [['Una zi bună. Apoi',['One day',false,false]]]);
});

test('a record from before the words had places reads as it did: a caption beside its row', ()=>{
  const old=[{n:1,seq:1,src:'Una zi.',src_lang:'ro',tgt:'One day.',lang:'en'},{n:2,seq:2,src:'Da',src_lang:'ro',tgt:'Yes',lang:'en',more:{hu:{tgt:'Igen',band:1}}},{},{n:4,src:'',tgt:'Amen.',lang:'en'}];
  assert.deepEqual(said(old,'en').map(r=>r.slice(0,2)), [['Una zi.','One day.'],['Da','Yes'],['','Amen.']]);
  assert.deepEqual(said(old,'hu').map(r=>r.slice(0,2)), [['Una zi.',''],['Da','Igen']]);
});

test('a script without spaces is cut between its characters', ()=>{
  const src='神爱世人。他赐给我们', at=[0,0,100,200,200,300,400,400,500,500], upto=[1,2,3,4,5,6,7,8,9,10];
  assert.deepEqual(units('神爱 世',[1,2,4]), ['神','爱',' 世']);
  const rows=[{n:1,seq:1,src,src_lang:'zh',at,upto,tgt:'God loves the world. He gave us',lang:'en',packets:[{cap:'a',of:[0,200],len:20,ends:[20]},{cap:'b',of:[300,500],len:10}]}];
  assert.deepEqual(said(rows,'en').map(r=>r.slice(0,2)), [['神爱世人。','God loves the world.'],['他赐给我们','He gave us']]);
});

test('words set right since keep their places, though they are more or fewer', ()=>{
  const rows=[heard(1,'Vor besc sincer. Da',0,{src_lang:'ro',tgt:'I speak sincerely. Yes',lang:'en',packets:[{cap:'a',of:[0,200],len:18,ends:[18]},{cap:'b',of:[300,300],len:3}]})];
  assert.deepEqual(said(rows,'en',{said:()=>({text:'Vorbesc sincer. Da',at:rows[0].at})}).map(r=>r.slice(0,2)), [['Vorbesc sincer.','I speak sincerely.'],['Da','Yes']]);
});

test('another language, and a silence, begin a row', ()=>{
  const rows=[heard(1,'Good day',0,{more:{es:cell(['Buen día',[0,100]])}}), heard(2,'Bună ziua',300,{src_lang:'ro',more:{es:cell(['Buenos días',[300,400]])}}),
              heard(3,'tuturor',20000,{src_lang:'ro',more:{es:cell(['a todos',[20000,20000]])}})];
  assert.deepEqual(said(rows).map(r=>r.slice(0,2)), [['Good day','Buen día'],['Bună ziua','Buenos días'],['tuturor','a todos']]);
  assert.deepEqual(pairs(rows,'es').map(r=>[r.lang,r.ends,r.begins,r.lo,r.hi]), [['en',[1],1,1,1],['ro',[2],2,2,2],['ro',[3],3,3,3]]);
});

test('a caption set right on the wall, one corrected by hand, and who made each', ()=>{
  const rows=[heard(1,'One two three.',0,{tgt:'Uno. Dos tres.',lang:'es',route:{sent:true},by:'m',packets:[{cap:'a',of:[0,0],len:4,ends:[4],by:'Soniox'},{cap:'b',of:[100,200],len:9,ends:[9],by:'m'}],edits:[{}]})];
  const [a,b]=pairs(rows,'es',{text:cap=>cap==='a'?'Uno,':undefined});
  assert.deepEqual([a.tgt[0].text,a.tgt[0].by,a.over,b.tgt[0].by,b.tgt[0].edited], ['Uno,','Soniox',true,'m',true]);
});

// The promise: whatever the streams did, every word of the Original is shown once and in its order, every caption
// once and in its order, and each beside the other.
test('no word is lost, said twice or beside another\'s translation', ()=>{
  let seed=7; const rnd=()=>(seed=(seed*1103515245+12345)%2147483648)/2147483648, some=(a,b)=>a+Math.floor(rnd()*(b-a+1));
  for(let run=0;run<120;run++){
    const N=some(30,160), words=[]; let t=some(0,900);
    for(let i=0;i<N;i++){ words.push({t:'w'+i+(rnd()<.12?'.':rnd()<.15?',':''),at:t}); t+=some(90,420)+(rnd()<.05?some(500,3000):0); }
    const cuts=(a,b)=>{ const out=[]; for(let i=0;i<N;){ const k=Math.min(N,i+some(a,b)); out.push([i,k]); i=k; } return out; };
    const row=(n,a,b)=>({n,seq:n,src:words.slice(a,b).map(w=>w.t).join(' '),src_lang:'en',at:words.slice(a,b).map(w=>w.at),a,b});
    let rows=cuts(3,14).map(([a,b],i)=>row(2*i+1,a,b));
    const all={};
    for(const lang of ['es','ro','uk']){
      all[lang]=cuts(2,9).map(([a,b],i)=>({a,b,text:lang+i+(/\.$/.test(words[b-1].t)?'.':'')}));
      for(const c of all[lang]){
        const row=rows.find(r=>r.b>=c.b), of=[c.a,c.b-1].map(i=>words[i].at+some(-40,40)), h=(row.more??={})[lang]??={tgt:'',packets:[]};
        h.tgt=(h.tgt+' '+c.text).trim(); h.packets.push({cap:c.text,of,len:c.text.length,...(/\.$/.test(c.text)&&{ends:[c.text.length]})});
      }
    }
    // in every other run some rows are cut in two after they were given their captions
    if(run%2) rows=rows.flatMap(r=>{ const k=some(r.a+1,r.b-1); return r.b-r.a<2 || rnd()<.6 ? [r] : [{...r,...row(r.n,r.a,k)},row(r.n+1,k,r.b)]; });
    for(const lang in all){
      const R=pairs(rows,lang);
      assert.equal(R.map(r=>r.src.map(s=>s.text).join('')).join(' '), words.map(w=>w.t).join(' '));
      assert.deepEqual(R.flatMap(r=>r.tgt.map(x=>x.text)), all[lang].map(c=>c.text));
      for(const r of R) assert.equal(r.src.map(s=>s.text).join('').split(' ').length, r.tgt.reduce((n,x)=>{ const c=all[lang].find(c=>c.text===x.text); return n+c.b-c.a; },0), r.src.map(s=>s.text).join(''));
    }
  }
});
