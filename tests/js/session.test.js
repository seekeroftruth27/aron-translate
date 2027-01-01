// The session record's own page (app/session.html): one file, opened anywhere. Its transcript has what was heard
// beside what was made of it.
import {test} from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import {document, loadMarkup, ROOT} from './browser.js';

const FILE=path.join(ROOT,'app','session.html'), code=/<\/script>\s*<script>\s([\s\S]*?)<\/script>/.exec(fs.readFileSync(FILE,'utf8'))[1];
/** Its table, for these rows: [number, what was heard, the translations] of each line. */
function table(rows){
  loadMarkup(FILE);
  const data=document.createElement('script'); data.id='session'; data.textContent=JSON.stringify({started:1,saved:2,rows}); document.body.appendChild(data);
  new Function(code)();
  return document.querySelectorAll('#tx tbody tr').map(tr=>[0,2,3].map(i=>tr.children[i].textContent));
}
const at=(src,from)=>src.split(' ').map((_,i)=>from+100*i), of=(...x)=>[{of:x}];

test('a caption of two rows: they are read as one', ()=>{
  const a='We correct those who need to be corrected.', b='So the church may go on.', c='Amen.';
  const rows=[{n:1,heard:1,src:a,src_lang:'en',at:at(a,0),tgt:'îi îndreptăm pe cei',lang:'ro',packets:of(0,200),more:{es:{tgt:'corregimos a los que necesitan ser corregidos.',packets:of(0,700),band:1}}},
              {n:2,heard:2,src:b,src_lang:'en',at:at(b,2000),tgt:'care au nevoie. Ca biserica să meargă.',lang:'ro',packets:[...of(300,700),...of(2000,2500)],more:{es:{tgt:'Para que la iglesia siga.',packets:of(2000,2500),band:1}}},
              {n:3,heard:3,src:c,src_lang:'en',at:[4000],tgt:'Amin.',lang:'ro',packets:of(4000,4000),more:{es:{tgt:'Amén.',packets:of(4000,4000),band:1}}}];
  assert.deepEqual(table(rows), [['1–2',a+' '+b,'roîi îndreptăm pe cei care au nevoie. Ca biserica să meargă.escorregimos a los que necesitan ser corregidos. Para que la iglesia siga.'],['3',c,'roAmin.esAmén.']]);
  assert.equal(document.getElementById('count').textContent, '2 of 2 rows');
});

test('otherwise a line for each row, as before the words had places', ()=>{
  const rows=[{n:1,heard:1,src:'Una',src_lang:'ro',tgt:'One',lang:'en',by:'Soniox',soniox_en:'Won',edits:[{at:1,from:'Wan',to:'One'}]},{n:2,heard:2,src:'zi',src_lang:'ro',lang:'en',joined:1},{n:3,heard:3,src:'♪',error:'stalled'}];
  assert.deepEqual(table(rows), [['1','Una','OneWanSoniox: Won'],['2','zi','translated with row 1'],['3','♪','']]);
  assert.ok(document.querySelectorAll('#tx tbody tr')[2].classList.contains('err'));
});

test('a line that the Model was late with, or failed', ()=>{
  const row={heard:1,src:'Una',src_lang:'ro',tgt:'One',lang:'en',soniox_en:'Won'};
  const rows=[{...row,n:1,by:'terra',why:'every'}, {...row,n:2,by:'terra',why:'every',late:{of:'terra',again:1040}},
              {...row,n:3,by:'haiku',why:'router-misheard',route:{sent:true,why:'misheard'},late:{of:'terra',again:1040,backup:2040}},
              {...row,n:4,by:'haiku',why:'every',late:{of:'terra',why:'not translated',backup:480}}, {...row,n:5,by:'Soniox',why:'soniox',late:{of:'terra',why:'HTTP 500',backup:0}}];
  assert.deepEqual(table(rows).map(r=>r[2]), ['One','OneSoniox: Won','OneSoniox: Won','OneSoniox: Won','OneSoniox: Won']);     // what Soniox had is there where something was the matter
  const tr=[...document.querySelectorAll('#tx tbody tr')], of=(sel,re)=>tr.map(x=>[...x.querySelectorAll(sel)].map(e=>e.textContent).filter(t=>re.test(t)).join());
  assert.deepEqual(of('.chip',/^terra(:| was)/), ['','terra was late','terra was late','terra: not translated','terra: HTTP 500']);
  assert.deepEqual(of('.meta',/asked/), ['','asked again after 1.0 s','asked again after 1.0 s · another model asked after 2.0 s','another model asked after 0.5 s','another model asked at once']);
  assert.match(document.getElementById('cards').textContent, /4lines the translator was late with, or failedasked again 2 · written by another model 2 · by Soniox 1/);
});

test('what became of the mark before a line, in new records and in old ones', ()=>{
  const row={heard:1,src:'Una',src_lang:'ro',tgt:'one',lang:'en',by:'m'};
  table([{...row,n:1,route:{sent:true,why:'join'},joins:[{doubt:1,did:['comma'],mark:','}]}, {...row,n:2,route:{sent:true,why:'misheard'},joins:[{mark:''}]},
         {...row,n:3,joins:[{doubt:1,judge:'2',did:['no mark'],ms:600}]}, {...row,n:4,joins:[{doubt:-2}]}]);
  const said=sel=>[...document.querySelectorAll('#tx tbody tr')].map(tr=>[...tr.querySelectorAll(sel)].map(e=>e.textContent).filter(t=>/mark|Router|change/.test(t)));
  assert.deepEqual(said('.chip'), [['Router: mark before it','changed: comma before it'],['Router: misheard'],['changed: no mark before it'],[]]);
  assert.deepEqual(said('.meta'), [['Luna doubts the mark 1.00 · the Model: ,'],['the Model: no mark'],['Luna doubts the mark 1.00 · judge: no mark · 600 ms'],[]]);
});
