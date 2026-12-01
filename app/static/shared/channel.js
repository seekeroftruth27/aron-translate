// The page's one socket to the server (V3-DESIGN.md §6). An ES module: the operator page,
// the projector and node import it. new Channel({url, topics, client}).
//   on(type, fn(data, msg))   an event: "status.cost", or a snapshot: "snapshot:status"
//   cmd(name, args)           -> a promise: resolves when applied, rejects with why not
//   sensor(name, data, t)     a reading, t by this page's clock; dropped while the socket is down
// It reconnects by itself and resumes from the last event it saw.
const WAITS=[250,500,1000,2000,5000], SILENT_MS=15000, ACK_MS=2000, PROTOCOL=1;
export class Channel{
  constructor(o){
    this.url=o.url; this.topics=o.topics; this.role=o.role; this.client=o.client||Math.random().toString(36).slice(2,12);
    this.Socket=o.WebSocket||globalThis.WebSocket; this.now=o.now||(()=>Date.now());
    this.setTimeout=o.setTimeout||((f,ms)=>setTimeout(f,ms)); this.clearTimeout=o.clearTimeout||(id=>clearTimeout(id));
    this.state='off';            // off | connecting | live | reconnecting | refused
    this.epoch=null; this.seq=0; this.fails=0; this.n=0;
    this.handlers={}; this.waiting=new Map(); this.ws=null; this.timer=null; this.silent=null;
  }
  on(type,fn){ (this.handlers[type]=this.handlers[type]||[]).push(fn); return this; }
  get live(){ return this.state==='live'; }
  open(){ if(!this.ws && !this.timer) this._connect(); }
  close(){ this.state='off'; this.clearTimeout(this.timer); this.timer=null; this._drop(); this._say('state',this.state); }
  cmd(name,args){
    return new Promise((ok,no)=>{
      const cid=String(++this.n), text=JSON.stringify({type:'cmd',cid,name,args:args||{}});
      const t=this.setTimeout(()=>{ this.waiting.delete(cid); no(new Error('no answer')); },ACK_MS);
      this.waiting.set(cid,{text,ok,no,t});
      if(this.live) this._send(text);          // else it goes when the socket is back, within ACK_MS
    });
  }
  sensor(name,data,t){ if(this.live) this._send(JSON.stringify({type:'sensor',name,data,...(t==null?{}:{t})})); }
  _send(text){ try{ this.ws.send(text); }catch(e){} }
  _say(type,data,msg){ for(const f of this.handlers[type]||[]){ try{ f(data,msg); }catch(e){ console.error('channel',type,e); } } }
  _set(s){ if(s!==this.state){ this.state=s; this._say('state',s); } }
  _connect(){
    this.timer=null;
    if(this.state!=='reconnecting') this._set('connecting');
    let ws; try{ ws=new this.Socket(this.url); }catch(e){ return this._retry(); }
    this.ws=ws;
    ws.onopen=()=>{ if(this.ws!==ws) return;
      this._send(JSON.stringify({type:'hello',protocol:PROTOCOL,client:this.client,topics:this.topics,...(this.role?{role:this.role}:{}),
        since:this.epoch?{epoch:this.epoch,seq:this.seq}:null})); };
    ws.onmessage=e=>{ if(this.ws===ws) this._take(e.data); };
    ws.onclose=ws.onerror=()=>{ if(this.ws===ws) this._retry(); };
    this._listen();
  }
  // Nothing heard, not even a ping: the link is dead whatever the socket says.
  _listen(){ this.clearTimeout(this.silent); this.silent=this.setTimeout(()=>this._retry(),SILENT_MS); }
  _drop(){
    this.clearTimeout(this.silent);
    const ws=this.ws; this.ws=null;
    if(ws){ ws.onopen=ws.onmessage=ws.onclose=ws.onerror=null; try{ ws.close(); }catch(e){} }
  }
  _retry(){
    this._drop();
    if(this.state==='off'||this.state==='refused') return;
    this._set('reconnecting');
    if(this.timer) return;
    this.timer=this.setTimeout(()=>this._connect(),WAITS[Math.min(this.fails++,WAITS.length-1)]);
  }
  _take(text){
    this._listen();
    let m; try{ m=JSON.parse(text); }catch(e){ return; }
    if(m.type==='ping') return this._send('{"type":"pong"}');
    if(m.type==='welcome'){
      if(m.refused==='protocol'){ this._set('refused'); this._drop(); return this._say('refused',m.refused,m); }
      if(m.refused) return this._retry();
      if(m.epoch!==this.epoch){ this.epoch=m.epoch; this.seq=m.seq; }   // a new run: its snapshots follow
      this.granted=m.role; this.fails=0; this._set('live');
      for(const w of this.waiting.values()) this._send(w.text);         // sent again; applied once
      return this._say('welcome',m,m);
    }
    if(m.type==='ack'){
      const w=this.waiting.get(m.cid); if(!w) return;
      this.waiting.delete(m.cid); this.clearTimeout(w.t);
      return m.ok?w.ok():w.no(new Error(m.error||'refused'));
    }
    if(m.type==='resync') return this._say('resync',null,m);
    if(m.type==='snapshot'){ this.seq=Math.max(this.seq,m.seq); return this._say('snapshot:'+m.topic,m.data,m); }
    if(typeof m.seq==='number'){
      if(m.seq<=this.seq) return;              // already seen, or in a snapshot
      this.seq=m.seq;
      this._say(m.type,m.data,m);
    }
  }
}
