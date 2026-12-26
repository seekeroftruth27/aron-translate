// The page that asks for the keys (app/first-run.html; aron/first_run.py takes them). Once it has
// them Áron starts, in the same place, and this page becomes the operator's.
const form=document.getElementById('keys'), go=document.getElementById('go'), line=document.getElementById('say');
const fields=[...form.querySelectorAll('input')], wrongOf=f=>f.parentElement.querySelector('.wrong');
let unchecked=false;                              // a service could not be asked: pressed again, its key is taken as it is
const say=text=>{ line.textContent=text; line.hidden=!text; };
function mark(f,why){ wrongOf(f).textContent=why||''; wrongOf(f).hidden=!why; f.setAttribute('aria-invalid',why?'true':'false'); }
for(const f of fields) f.addEventListener('input',()=>{ mark(f,''); say(''); unchecked=false; go.textContent='Start Áron'; });

form.addEventListener('submit',async e=>{
  e.preventDefault();
  for(const f of fields) mark(f,'');
  say(''); go.disabled=true; go.textContent='Checking…';
  let d;
  try{
    d=await (await fetch('/keys',{method:'POST',headers:{'Content-Type':'application/json'},
      body:JSON.stringify({...Object.fromEntries(fields.map(f=>[f.name,f.value])),unchecked})})).json();
  }catch{ d={}; }
  if(d.ok) return begin(d.note);
  go.disabled=false; go.textContent='Start Áron';
  if(d.errors){
    const bad=fields.filter(f=>d.errors[f.name]);
    for(const f of bad) mark(f,d.errors[f.name]);
    bad[0]?.focus();
  }else if(d.unasked){
    unchecked=true; go.textContent='Start anyway';
    say(d.unasked.join(' and ')+' could not be reached, so the key was not tried. Is this computer on the internet?');
  }else say('Áron did not answer. Is its window still open?');
});
// It answers in a few seconds: this page's server goes, and the real one comes in its place.
async function begin(note){
  go.textContent='Starting…'; say(note||'');
  if(note) await new Promise(read=>setTimeout(read,8000));
  for(let n=0;;n++){
    await new Promise(next=>setTimeout(next,500));
    if(n===60) say('This takes longer than usual. If Áron’s window has closed, or shows an error, start Áron again: it has kept the keys.');
    try{ const d=await (await fetch('/instance',{cache:'no-store'})).json(); if(d.app==='aron' && !d.first_run) return location.reload(); }catch{}
  }
}
