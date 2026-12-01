// Swap and Auto are one split button with the Mic's rule: doing it by hand turns Auto off, and
// only Auto turns it back on (app/static/operator/languages.js).
import {test, before, beforeEach} from 'node:test';
import assert from 'node:assert/strict';
import './browser.js';
import {autoBtn, langBtn, swapBtn} from '../../app/static/operator/dom.js';
import {caps} from '../../app/static/operator/caps.js';
import * as L from '../../app/static/operator/languages.js';

let saved=0;
before(()=>{
  Object.assign(caps,{target_languages:['hu','en'], heard_languages:['hu','en']});
  langBtn.dataset.want='hu,en'; L.buildLangMenus();
  const set=localStorage.setItem; localStorage.setItem=(k,v)=>{ if(k==='ct_settings') saved++; set(k,v); };
});
beforeEach(()=>{ L.savedAutoFlip(true); if(L.activeSrc!=='hu') swapBtn.click(); L.savedAutoFlip(true); saved=0; });

test('a pair to swap', ()=>{ assert.deepEqual([L.langs, L.activeSrc, L.autoFlip], [['hu','en'], 'hu', true]); });

test('a swap turns Auto off, and is kept', ()=>{
  swapBtn.click();
  assert.deepEqual([L.activeSrc, L.autoFlip, saved], ['en', false, 1]);
});

test('Auto stays off until it is tapped', ()=>{
  swapBtn.click(); swapBtn.click();
  assert.equal(L.autoFlip, false);
  autoBtn.click();
  assert.equal(L.autoFlip, true);
  swapBtn.click();
  assert.equal(L.autoFlip, false);
});
