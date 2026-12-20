// The server's status on the channel: the outputs, the recording, the cost and the engine;
// and the link light beside them.
import {takeHearing} from './speaker.js';
import {$} from './dom.js';
import {chan} from './chan.js';
import {diagOpen, log, renderUsage} from './diag.js';
import {takeLatency} from './latency.js';
import {setDot, takePipe} from './lights.js';
import {caps} from './caps.js';
import {listening} from './listen.js';
import {renderRec} from './recording.js';
import {clearLocal, localIssue, takeHealth, takeInstances} from './health.js';
import {takeAsks} from './lanes.js';

const CHAN_PARTS={
  latency:takeLatency,
  outputs:v=>takePipe(v),
  record:v=>{ if(caps.record) renderRec(v); },
  cost:v=>{ renderCost(v.cost); if(diagOpen) renderUsage(v); },
  engine:v=>{ chanEngine=v; renderLink(); },
  health:v=>takeHealth(v),
  instances:v=>takeInstances(v),
  hearing:v=>takeHearing(v),            // who is speaking, by voiceprint (aron/speaker.py)
  asks:v=>takeAsks(v),                  // languages the website's phones ask for (aron/asks.py)
};
export let chanEngine=null, chanWas=false;
for(const k of Object.keys(CHAN_PARTS)) chan.on('status.'+k,CHAN_PARTS[k]);
chan.on('log',d=>log(d.level,d.msg,false));             // what the server did that this page's log should say
chan.on('snapshot:status',d=>{ for(const k of Object.keys(CHAN_PARTS)) if(k in d) CHAN_PARTS[k](d[k]); });
chan.on('state',s=>{
  if(s==='live'){ if(chanWas) log('info','server link back'); chanWas=true; }
  else if(s==='reconnecting' && chanWas) log('warn','server link lost — reconnecting');
  renderLink();
});
// An update left this tab behind. Never in the middle of a service.
chan.on('refused',()=>{ if(!listening && sessionStorage.getItem('ct_reloaded')!=='1'){ sessionStorage.setItem('ct_reloaded','1'); location.reload(); }
                        else log('warn','this page is older than the server: reload it when you can'); });
chan.on('welcome',()=>{ try{ sessionStorage.removeItem('ct_reloaded'); }catch(e){} });
function renderLink(){
  const bad=chan.state==='reconnecting'&&chanWas, stuck=chan.live&&chanEngine&&chanEngine.stuck>0;
  if(bad) localIssue('link','error','Lost the link to the Áron server',
    'Its window on this computer may have closed or stopped. If it does not come back in a few seconds, start Áron again.');
  else if(stuck) localIssue('link','error','The Áron server is not answering',
    'It is busy or stuck. If it does not recover in a few seconds, close its window and start Áron again.');
  else clearLocal('link');
  $('lpLink').classList.toggle('hide',!bad&&!stuck);
  setDot($('linkDot'),bad?'reconnecting':stuck?'error':'',bad?'Server: reconnecting':stuck?'Server: not answering':'');
}
// The cost box: this server run's estimated spend, every API, at the list
// prices in config/prices.json (scripts/costs.py). Hover for the breakdown.
const costBox=$('costBox');
function renderCost(c){
  if(!c) return;
  const usd=v=>'$'+(v<10?v.toFixed(2):v.toFixed(1)), NL='\n';
  costBox.textContent='≈ '+usd(c.total);
  const lines=Object.entries(c.lines).sort((a,b)=>b[1]-a[1]).map(([k,v])=>k+'  '+usd(v));
  costBox.title='Estimated spend since the server started'+NL+(lines.join(NL)||'nothing yet')
    +(c.unpriced.length?NL+'no price for: '+c.unpriced.join(', '):'')+NL+'prices as of '+c.as_of;
}
