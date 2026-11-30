/* ---------- phone detection (the server decides; this only catches phones using "Request desktop site") ---------- */
(function(){
  const phone=matchMedia('(pointer:coarse) and (hover:none)').matches&&Math.min(screen.width,screen.height)<600;
  if(!phone||/(?:^|;\s*)device=phone/.test(document.cookie))return;
  document.cookie='device=phone; path=/; max-age=31536000; SameSite=Lax';
  /* reload once so the server sends the phone version (only if the cookie was really saved -> no reload loop) */
  if(/(?:^|;\s*)device=phone/.test(document.cookie)&&document.documentElement.dataset.device!=='phone')location.reload()})();
const $=(s,r=document)=>r.querySelector(s),$$=(s,r=document)=>[...r.querySelectorAll(s)];
const esc=s=>String(s??'').replace(/[&<>"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));
async function api(u,body,method){
  const o={method:method||(body!==undefined?'POST':'GET'),headers:{}};
  if(body!==undefined){o.headers['Content-Type']='application/json';o.body=JSON.stringify(body)}
  const r=await fetch(u,o);let d={};try{d=await r.json()}catch(e){}
  if(!r.ok||d.ok===false){let t=d.detail;if(t&&typeof t!=='string')t=JSON.stringify(t);throw new Error(t||r.statusText)}
  return d}
function say(el,t,ok){el.className='msg '+(ok?'ok':'err');el.textContent=t;el.hidden=false;if(el.scrollIntoView)el.scrollIntoView({block:'nearest'})}
const cell=v=>v&&typeof v==='object'?JSON.stringify(v):v;
function table(rows){if(!rows||!rows.length)return'<p>No rows.</p>';const k=Object.keys(rows[0]);
  return'<div class="tw"><table><tr>'+k.map(x=>'<th>'+esc(x)+'</th>').join('')+'</tr>'+
  rows.map(r=>'<tr>'+k.map(x=>'<td>'+esc(cell(r[x]))+'</td>').join('')+'</tr>').join('')+'</table></div>'}
function render(x){
  if(Array.isArray(x))return x.length&&typeof x[0]==='object'?table(x):'<p>'+esc(JSON.stringify(x))+'</p>';
  if(x&&typeof x==='object'){let h='',m=[];
    for(const[k,v]of Object.entries(x)){
      if(Array.isArray(v)&&v.length&&typeof v[0]==='object')h+='<h4>'+esc(k)+'</h4>'+table(v);
      else if(v&&typeof v==='object')h+='<h4>'+esc(k)+'</h4>'+table([v]);else m.push(k+': '+v)}
    return(m.length?'<p><b>'+esc(m.join(' | '))+'</b></p>':'')+h}
  return'<p>'+esc(x)+'</p>'}
function modal(title,html,onOk){
  const ov=document.createElement('div');ov.className='ov';
  ov.innerHTML='<div class="box"><h3>'+esc(title)+'</h3><div class="mb">'+html+'</div><div class="msg" hidden></div><div class="row"><button class="go">Confirm</button><button class="x">Close</button></div></div>';
  document.body.appendChild(ov);const box=$('.box',ov),m=$('.msg',ov);
  $('.x',ov).onclick=()=>ov.remove();
  $('.go',ov).onclick=async()=>{try{say(m,await onOk(box),true);refreshViews()}catch(e){say(m,e.message,false)}};
  return box}
function sky(){const s=$('#sky');if(!s)return;
  for(let i=0;i<40;i++){const d=document.createElement('i');d.className='dot';const z=2+Math.random()*5;
    d.style.cssText=`left:${Math.random()*100}%;width:${z}px;height:${z}px;--dx:${Math.random()*120-60}px;animation-duration:${12+Math.random()*20}s;animation-delay:-${Math.random()*30}s`;s.appendChild(d)}}

/* ---------- shared tables (refreshed after every successful action) ---------- */
function refreshViews(){loadMerged();loadOut();loadDrivers()}
async function loadMerged(){const o=$('#mrgTable');if(o)try{const r=(await api('/api/merged?only_empty=1')).rows;   /* only rows with empty cells */
    o.innerHTML=r.length?table(r):'<p>No rows with empty cells.</p>'}catch(e){o.textContent=e.message}}
async function loadDrivers(){                       /* get_drivers_name_ids -> little table: driver_name + id */
  const els=$$('.drvTable');if(!els.length)return;
  try{const d=(await api('/api/drivers/names')).drivers;
    const h=table(d.map(x=>({driver_name:x.driver_name,driver_id:x.driver_id})));els.forEach(e=>e.innerHTML=h)}
  catch(e){els.forEach(x=>x.textContent=e.message)}}

/* ---------- parameter forms (tab 3, 4, 5): list of parameters + one input cell beside each ---------- */
const TYPE={int:'whole number',float:'number',str:'text',int_list:'numbers, comma separated',str_list:'texts, comma separated',select:'choose'};
function paramsHtml(specs){
  if(!specs.length)return'<p>This function needs no parameters.</p>';
  return'<div class="tw"><table><tr><th>Parameter</th><th>Type</th><th>Value</th></tr>'+specs.map((s,i)=>{
    let inp;
    if(s.type==='select')inp=`<select data-i="${i}">`+(s.required?'':'<option value=""></option>')+s.options.map(o=>`<option>${esc(o)}</option>`).join('')+'</select>';
    else if(s.type==='int'||s.type==='float')inp=`<input data-i="${i}" type="number" min="0" step="${s.type==='int'?1:'any'}" placeholder="${esc(s.hint)}">`;
    else inp=`<input data-i="${i}" type="text" style="min-width:220px" placeholder="${esc(s.hint)}">`;
    return`<tr><td><b>${esc(s.name)}${s.required?' *':''}</b></td><td>${esc(TYPE[s.type]||s.type)}</td><td>${inp}</td></tr>`}).join('')+'</table></div>'}
function coerce(s,raw){                              /* text from the cell -> the right JSON value (undefined = left empty) */
  raw=String(raw??'').trim();if(raw==='')return undefined;
  if(s.type==='int'||s.type==='float'){const n=Number(raw);
    if(!Number.isFinite(n)||(s.type==='int'&&!Number.isInteger(n)))throw new Error(`${s.name} must be ${s.type==='int'?'a whole number':'a number'}.`);return n}
  if(s.type==='int_list'){const a=raw.split(/[\s,]+/).filter(Boolean).map(Number);
    if(!a.length||a.some(n=>!Number.isInteger(n)))throw new Error(`${s.name} must be whole numbers separated by commas.`);return a}
  if(s.type==='str_list')return raw.split(',').map(x=>x.trim()).filter(Boolean);
  return raw}
function collect(root,specs){                        /* all cells -> one valid JSON object */
  const body={},missing=[];
  specs.forEach((s,i)=>{const el=$(`[data-i="${i}"]`,root);el.classList.remove('bad');
    let v;try{v=coerce(s,el.value)}catch(e){el.classList.add('bad');throw e}
    if(v===undefined){if(s.required){el.classList.add('bad');missing.push(s.name)}return}
    body[s.name]=v});
  if(missing.length)throw new Error('Fill the required parameter(s): '+missing.join(', ')+'.');
  return body}
function bindRunner(o){                              /* o: paramsEl, btn, msg, out?, get(), ok?(result, body) */
  const draw=()=>{o.paramsEl.innerHTML=paramsHtml(o.get().specs);o.msg.hidden=true;if(o.out)o.out.innerHTML=''};
  o.btn.onclick=async()=>{const f=o.get();
    try{const body=collect(o.paramsEl,f.specs);
      const r=await api(`/api/manage/${f.router}/${f.func}`,body);
      say(o.msg,o.ok?o.ok(r,body):'Success: '+f.func+' completed.',true);
      if(o.out)o.out.innerHTML=render(r.result);
      refreshViews()}
    catch(e){say(o.msg,e.message,false);if(o.out)o.out.innerHTML=''}};
  return draw}
async function initForms(){                          /* every .fnForm box (tab 3, 4, 5) */
  for(const box of $$('.fnForm')){
    const R=await api('/api/manage/registry/'+box.dataset.tab),hide=box.dataset.hide||'';
    const rs=$('.rSel',box),fs=$('.fSel',box);
    const fill=()=>{if(rs)fs.innerHTML=Object.keys(R[rs.value]).filter(f=>f!==hide).map(f=>`<option>${f}</option>`).join('')};
    if(rs)rs.innerHTML=Object.keys(R).map(k=>`<option>${k}</option>`).join('');
    else fs.innerHTML=Object.entries(R).flatMap(([r,fn])=>Object.keys(fn).map(f=>`<option value="${r}|${f}">${f}</option>`)).join('');
    const get=()=>{let r,f;if(rs){r=rs.value;f=fs.value}else[r,f]=fs.value.split('|');return{router:r,func:f,specs:R[r][f]}};
    const draw=bindRunner({paramsEl:$('.pArea',box),btn:$('.runBtn',box),msg:$('.runMsg',box),out:$('.runOut',box),get});
    if(rs)rs.onchange=()=>{fill();draw()};
    fs.onchange=draw;fill();draw()}}
async function initPatch2(){                         /* unique function: patch_output_two_data */
  const open=$('#p2Open');if(!open)return;
  const specs=(await api('/api/manage/registry/tab3')).eb_router_output_table_two.patch_output_two_data,pop=$('#p2Pop');
  const draw=bindRunner({paramsEl:$('#p2Params'),btn:$('#p2Btn'),msg:$('#p2Msg'),
    get:()=>({router:'eb_router_output_table_two',func:'patch_output_two_data',specs}),
    ok:(r,b)=>{const nm=((((r.result||{}).updated_row)||{}).driver_name||('driver '+b.driver_id)),p=[];
      if(b.driver_id!==undefined)p.push('driver changed to '+nm);if(b.note!==undefined)p.push('note saved');
      return 'Success: store '+b.output_number+' - '+p.join(' and ')+' (updated in '+((r.result||{}).updated_in||'?')+').'}});
  const close=()=>{pop.style.display='none'};
  open.onclick=()=>{draw();pop.style.display='flex'};
  $('#p2Close').onclick=close;pop.addEventListener('click',e=>{if(e.target===pop)close()});
  document.addEventListener('keydown',e=>{if(e.key==='Escape')close()})}

/* ---------- toolbar ---------- */
function toolbar(){
  const b=id=>$('#'+id);if(!b('btnAvail'))return;
  b('btnAvail').onclick=async()=>{
    const d=(await api('/api/drivers/status')).drivers;
    modal('Set drivers to available',d.map(x=>`<label><input type="checkbox" value="${x.driver_id}">${esc(x.driver_name)} (id ${x.driver_id}) - ${esc(x.driver_status)}</label>`).join(''),
      async box=>{const ids=$$('input:checked',box).map(i=>+i.value);if(!ids.length)throw new Error('Choose at least one driver.');
        return(await api('/api/drivers/set_available',{driver_ids:ids})).detail})};
  b('btnPoint').onclick=async()=>{
    const [p,d]=await Promise.all([api('/api/points/today'),api('/api/drivers/names')]);
    modal('Change driver of a point ('+p.day+')',
      '<h4>Point</h4>'+p.points.map(x=>`<label><input type="radio" name="pt" value="${x.point}">Point ${x.point} - now ${esc(x.driver_name)}</label>`).join('')+
      '<h4>New driver</h4>'+d.drivers.map(x=>`<label><input type="radio" name="dr" value="${x.driver_id}">${esc(x.driver_name)} (id ${x.driver_id})</label>`).join(''),
      async box=>{const pt=$('[name=pt]:checked',box),dr=$('[name=dr]:checked',box);
        if(!pt||!dr)throw new Error('Choose one point and one driver.');
        return(await api('/api/points/change_driver',{point:+pt.value,driver_id:+dr.value})).detail})};
  b('btnMaint').onclick=()=>modal('Maintenance',
    '<label><input type="radio" name="mt" value="1">Reset all drivers cartoons count to 0</label><label><input type="radio" name="mt" value="2">Refresh the output tables (output_data + output_data_two)</label>',
    async box=>{const v=($('[name=mt]:checked',box)||{}).value;if(!v)throw new Error('Choose one option.');
      if(v==='1')return(await api('/api/maintenance/reset_counts',{})).detail;
      const d=(await api('/api/maintenance/refresh_both',{})).detail;
      locked=false;const m=$('#cntMsg');if(m)m.hidden=true;await loadRows();   /* counting can start again */
      return d})}

/* ---------- tab 1 ---------- */
let locked=false;
async function loadRows(){
  const t=$('#cntBody');if(!t)return;
  const rows=(await api('/api/rows')).rows;
  t.innerHTML=rows.map(r=>`<tr data-n="${r.store_number}"><td>${r.store_number}</td><td>${esc(r.store_name)}</td><td><input type="number" min="0" class="c"></td><td><input type="number" min="0" class="g"></td><td><input type="text" class="n" maxlength="200" style="min-width:200px" placeholder="optional note"></td></tr>`).join('')||'<tr><td colspan=5>No stores today.</td></tr>';
  $$('#cntBody input').forEach(i=>i.oninput=check);check()}
const empty=()=>$$('#cntBody input.c,#cntBody input.g').filter(i=>i.value==='');   /* the note is never required */
function check(){const b=$('#btnFinish');if(b)b.classList.toggle('off',locked||empty().length>0)}
async function finish(){
  const m=$('#cntMsg'),e=empty();
  if(e.length){e.forEach(i=>i.classList.add('bad'));e[0].scrollIntoView({block:'center'});e[0].focus();
    return say(m,'You must fill all cells. If no cartoons left, fill with 0.',false)}
  const rows=$$('#cntBody tr[data-n]').map(tr=>({store_number:+tr.dataset.n,cartoons:+$('.c',tr).value,bags:+$('.g',tr).value,
    note:$('.n',tr).value.trim()||null}));                    /* empty note -> null (None) */
  try{await api('/api/counting/finish',{rows});locked=true;$$('#cntBody input').forEach(i=>i.disabled=true);check();
    say(m,'Success You allow to move on',true);refreshViews()}
  catch(x){say(m,x.message,false)}}

/* ---------- tab 2 ---------- */
async function loadOut(){const o=$('#outTable');if(!o)return;
  try{o.innerHTML=table((await api('/api/output')).rows)}catch(e){say($('#outMsg'),e.message,false)}}
async function download(){const m=$('#outMsg');
  try{const r=await fetch('/api/export');if(!r.ok)throw new Error((await r.json()).detail||r.statusText);
    const a=document.createElement('a');a.href=URL.createObjectURL(await r.blob());
    a.download=(r.headers.get('content-disposition')||'').match(/filename="?([^";]+)/)?.[1]||'distribution_report.xlsx';a.click();say(m,'Excel file downloaded.',true)}
  catch(e){say(m,e.message,false)}}

document.addEventListener('DOMContentLoaded',()=>{
  sky();toolbar();$('#btnFinish')&&($('#btnFinish').onclick=finish);
  $('#btnDl')&&($('#btnDl').onclick=download);$('#btnRef')&&($('#btnRef').onclick=loadOut);
  loadRows().catch(()=>{});loadOut();loadDrivers();loadMerged();
  initForms().catch(e=>console.error(e));initPatch2().catch(e=>console.error(e))});