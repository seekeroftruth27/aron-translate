// The Settings drawer (settings.js): its tabs show one part of the settings at a time, the readouts
// under the ribbon and the Diagnostics button open theirs, and Diagnostics draws only while it shows.
import {test, before, beforeEach} from 'node:test';
import assert from 'node:assert/strict';
import {B, settle} from './browser.js';

const $=id=>document.getElementById(id), drawer=$('settings');
const tabs=()=>$('setTabs').querySelectorAll('.dtab');
const shown=()=>[...drawer.querySelectorAll('.dsec')].filter(s=>!s.hidden).map(s=>s.id);
const picked=()=>tabs().filter(t=>t.getAttribute('aria-selected')==='true').map(t=>t.dataset.tab);
const key=k=>document.activeElement.dispatchEvent(new KeyboardEvent('keydown',{key:k,bubbles:true}));
let diag;
before(async()=>{
  B.answer=url=>url.startsWith('/usage')?{session:{}}:url.startsWith('/status')?{uptime_s:1}:undefined;
  await import('../../app/static/operator/settings.js');
  diag=await import('../../app/static/operator/diag.js');
});
beforeEach(()=>{ if(!drawer.hidden) $('setClose').click(); B.fetches.length=0; });

test('every tab has its part of the settings, and every part its tab', ()=>{
  const names=tabs().map(t=>t.dataset.tab);
  assert.deepEqual(names, ['mic','stt','llm','voice','wall','online','diag']);
  assert.deepEqual(names.map(n=>'sec-'+n), [...drawer.querySelectorAll('.dsec')].map(s=>s.id));
  for(const t of tabs()) assert.deepEqual([t.getAttribute('aria-controls'),$('sec-'+t.dataset.tab).getAttribute('aria-labelledby')], ['sec-'+t.dataset.tab,t.id]);
});

test('Settings opens at the first tab, then at the one that was open last, in this browser', ()=>{
  $('setBtn').click();
  assert.deepEqual([drawer.hidden,$('scrim').hidden,shown(),picked()], [false,false,['sec-mic'],['mic']]);
  $('tab-voice').click(); assert.deepEqual([shown(),picked()], [['sec-voice'],['voice']]);
  $('scrim').click(); assert.equal(drawer.hidden,true);
  $('setBtn').click(); assert.deepEqual([shown(),localStorage.getItem('ct_settab')], [['sec-voice'],'voice']);
});

test('a readout under the ribbon opens its own', ()=>{
  const open=()=>[...document.querySelectorAll('.info')].filter(b=>b.dataset.sec).map(b=>{ b.click(); const s=shown().join(); $('setClose').click(); return [b.dataset.sec,s]; });
  assert.deepEqual(open(), [['stt','sec-stt'],['voice','sec-voice'],['wall','sec-wall']]);
});

test('by keyboard: the arrows go round the tabs, Home and End to the ends, Esc closes', ()=>{
  $('setBtn').click(); $('tab-mic').click();
  key('ArrowDown'); assert.deepEqual([shown(),document.activeElement.id], [['sec-stt'],'tab-stt']);
  key('End'); key('ArrowDown'); assert.deepEqual(picked(), ['mic']);
  key('ArrowUp'); assert.deepEqual(picked(), ['diag']);
  key('Home'); assert.deepEqual([picked(),tabs().filter(t=>t.tabIndex===0).length], [['mic'],1]);
  key('Escape'); assert.deepEqual([drawer.hidden,document.activeElement], [true,document.body]);
});

test('Diagnostics: its button opens its tab, and nothing of it is drawn while another shows', async()=>{
  diag.log('info','before');
  assert.deepEqual([diag.diagOpen,$('diagLog').childNodes.length], [false,0]);
  $('debug').click(); await settle();
  assert.deepEqual([shown(),diag.diagOpen], [['sec-diag'],true]);
  assert.match($('diagLog').textContent, /before/);
  assert.deepEqual(B.fetches.map(f=>f.url).sort(), ['/status','/usage']);
  $('tab-mic').click(); assert.equal(diag.diagOpen,false);
  const n=$('diagLog').childNodes.length; diag.log('info','after'); assert.equal($('diagLog').childNodes.length,n);
  $('tab-diag').click(); assert.equal(diag.diagOpen,true); assert.match($('diagLog').textContent, /after/);
  $('setClose').click(); assert.equal(diag.diagOpen,false);
});
