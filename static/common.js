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
  let r;try{r=await fetch(u,o)}catch(e){throw new Error('אין חיבור לשרת. בדוק את האינטרנט ונסה שוב.')}
  let d={};try{d=await r.json()}catch(e){}
  if(!r.ok||d.ok===false){let t=d.detail;if(t&&typeof t!=='string')t=JSON.stringify(t);throw new Error(t||heStatus(r.status))}
  return d}
function heStatus(c){                                 /* Hebrew text for an HTTP error without a message */
  return({401:'נדרשת כניסה מחדש עם שם משתמש וסיסמה. רענן את הדף.',403:'הפעולה הזו זמינה רק במחשב.',
    404:'הנתון המבוקש לא נמצא.',422:'הנתונים שהוזנו לא תקינים.',500:'אירעה שגיאה בשרת. נסה שוב.',
    502:'השרת לא זמין כרגע. נסה שוב בעוד רגע.',503:'השרת לא זמין כרגע. נסה שוב בעוד רגע.'})[c]||('הפעולה נכשלה (קוד '+c+').')}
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
const TYPE={int:'whole number',float:'number',str:'text',int_list:'numbers, with commas between them',str_list:'words, with commas between them',select:'choose one'};
/* plain-English names for the routers, functions and parameters (the technical name is shown small under the list) */
const LABEL={a_router_store:'Stores',b_router_delivery:'Delivery days',c_router_drivers:'Drivers',d_router_points:'Store drivers per day (points)',
  e_router_output_table:"Today's main table",eb_router_output_table_two:"Today's table of stores without a driver",b_dal_delivery:'Delivery days',
  insert_store:'Add a new store',patch_store:'Change a store',delete_existing_store:'Delete a store',
  patch_existing_distribution_line:'Change the stores or areas of a day',update_delivery_day:'Add the store to a delivery day',
  insert_new_driver:'Add a new driver',patch_existing_driver:'Change a driver',delete_existing_driver:'Delete a driver',
  insert_point:'Give the store a driver for a day',update_day_point:'Change the driver of a store for a day',delete_point:'Remove a store from a day',
  get_output_data:"Show today's main table",insert_new_output_row:"Add a store to today's main table",
  patch_output_data:"Change a store in today's main table",delete_output_data_by_number:"Remove a store from today's main table",
  refresh_output_table_data:"Make today's main table again (deletes all counts)",
  patch_output_two_data:'Change driver or note',refresh_output_table_data_two:'Empty the table of stores without a driver'};
const PNAME={store_number:'Store number',store_name:'Store name',store_area:'Area',day:'Day',stores_numbers:'Store numbers',
  distribution_areas:'Areas',name:'Driver name',phone:'Phone number',driver_id:'Driver id',status:'Status',
  cartoons_count:'Cartoons to add',max_cartoons:'Most cartoons the driver can take',d_id:'Driver id',point:'Store number',
  output_number:'Store number',output_count:'Count',note:'Note'};
const lab=k=>LABEL[k]||k,pn=s=>PNAME[s.name]||s.name;
function paramsHtml(specs){
  if(!specs.length)return'<p>Nothing to fill. Just press the button.</p>';
  return'<div class="tw"><table><tr><th>What</th><th>Type</th><th>Value</th></tr>'+specs.map((s,i)=>{
    let inp;
    if(s.type==='select')inp=`<select data-i="${i}">`+(s.required?'':'<option value=""></option>')+s.options.map(o=>`<option>${esc(o)}</option>`).join('')+'</select>';
    else if(s.type==='int'||s.type==='float')inp=`<input data-i="${i}" type="number" min="0" step="${s.type==='int'?1:'any'}" placeholder="${esc(s.hint)}">`;
    else inp=`<input data-i="${i}" type="text" style="min-width:220px" placeholder="${esc(s.hint)}">`;
    return`<tr><td><b>${esc(pn(s))}${s.required?' *':''}</b></td><td>${esc(TYPE[s.type]||s.type)}</td><td>${inp}</td></tr>`}).join('')+'</table></div>'}
function coerce(s,raw){                              /* text from the cell -> the right JSON value (undefined = left empty) */
  raw=String(raw??'').trim();if(raw==='')return undefined;
  if(s.type==='int'||s.type==='float'){const n=Number(raw);
    if(!Number.isFinite(n)||(s.type==='int'&&!Number.isInteger(n)))throw new Error(`"${pn(s)}" צריך להיות ${s.type==='int'?'מספר שלם':'מספר'}.`);return n}
  if(s.type==='int_list'){const a=raw.split(/[\s,]+/).filter(Boolean).map(Number);
    if(!a.length||a.some(n=>!Number.isInteger(n)))throw new Error(`"${pn(s)}" צריך להיות מספרים שלמים עם פסיקים ביניהם, לדוגמה: 1, 3, 5.`);return a}
  if(s.type==='str_list')return raw.split(',').map(x=>x.trim()).filter(Boolean);
  return raw}
function collect(root,specs){                        /* all cells -> one valid JSON object */
  const body={},missing=[];
  specs.forEach((s,i)=>{const el=$(`[data-i="${i}"]`,root);el.classList.remove('bad');
    let v;try{v=coerce(s,el.value)}catch(e){el.classList.add('bad');throw e}
    if(v===undefined){if(s.required){el.classList.add('bad');missing.push(pn(s))}return}
    body[s.name]=v});
  if(missing.length)throw new Error('חובה למלא: '+missing.join(', ')+'.');
  return body}
function bindRunner(o){                              /* o: paramsEl, btn, msg, out?, get(), ok?(result, body) */
  const draw=()=>{o.paramsEl.innerHTML=paramsHtml(o.get().specs);o.msg.hidden=true;if(o.out)o.out.innerHTML=''};
  o.btn.onclick=async()=>{const f=o.get();
    try{const body=collect(o.paramsEl,f.specs);
      const r=await api(`/api/manage/${f.router}/${f.func}`,body);
      say(o.msg,o.ok?o.ok(r,body):'הפעולה בוצעה בהצלחה.',true);
      if(o.out)o.out.innerHTML=render(r.result);
      refreshViews()}
    catch(e){say(o.msg,e.message,false);if(o.out)o.out.innerHTML=''}};
  return draw}
async function initForms(){                          /* every .fnForm box (tab 3, 4, 5) */
  for(const box of $$('.fnForm')){
    const R=await api('/api/manage/registry/'+box.dataset.tab),hide=box.dataset.hide||'';
    const rs=$('.rSel',box),fs=$('.fSel',box);
    const fill=()=>{if(rs)fs.innerHTML=Object.keys(R[rs.value]).filter(f=>f!==hide).map(f=>`<option value="${f}">${esc(lab(f))}</option>`).join('')};
    if(rs)rs.innerHTML=Object.keys(R).map(k=>`<option value="${k}">${esc(lab(k))}</option>`).join('');
    else fs.innerHTML=Object.entries(R).flatMap(([r,fn])=>Object.keys(fn).map(f=>`<option value="${r}|${f}">${esc(lab(f))}</option>`)).join('');
    const get=()=>{let r,f;if(rs){r=rs.value;f=fs.value}else[r,f]=fs.value.split('|');return{router:r,func:f,specs:R[r][f]}};
    const tech=document.createElement('p');tech.className='tech';$('.row',box).after(tech);   /* technical name, small */
    const draw0=bindRunner({paramsEl:$('.pArea',box),btn:$('.runBtn',box),msg:$('.runMsg',box),out:$('.runOut',box),get});
    const draw=()=>{const g=get();tech.textContent='Technical name: '+g.router+'.py -> '+g.func+'()';draw0()};
    if(rs)rs.onchange=()=>{fill();draw()};
    fs.onchange=draw;fill();draw()}}
async function initPatch2(){                         /* unique function: patch_output_two_data */
  const open=$('#p2Open');if(!open)return;
  const specs=(await api('/api/manage/registry/tab3')).eb_router_output_table_two.patch_output_two_data,pop=$('#p2Pop');
  const draw=bindRunner({paramsEl:$('#p2Params'),btn:$('#p2Btn'),msg:$('#p2Msg'),
    get:()=>({router:'eb_router_output_table_two',func:'patch_output_two_data',specs}),
    ok:(r,b)=>{const nm=((((r.result||{}).updated_row)||{}).driver_name||('נהג '+b.driver_id)),p=[];
      if(b.driver_id!==undefined)p.push('הנהג עכשיו הוא '+nm);if(b.note!==undefined)p.push('ההערה נשמרה');
      const where=(r.result||{}).updated_in==='output_data'?'בטבלה הראשית של היום':'בטבלת החנויות בלי נהג';
      return 'בוצע: חנות '+b.output_number+' - '+p.join(' ו')+' (נשמר '+where+').'}});
  const close=()=>{pop.style.display='none'};
  open.onclick=()=>{draw();pop.style.display='flex'};
  $('#p2Close').onclick=close;pop.addEventListener('click',e=>{if(e.target===pop)close()});
  document.addEventListener('keydown',e=>{if(e.key==='Escape')close()})}

/* ---------- toolbar ---------- */
function toolbar(){
  const b=id=>$('#'+id);if(!b('btnAvail'))return;
  b('btnAvail').onclick=async()=>{
    const d=(await api('/api/drivers/status')).drivers;
    modal('Mark drivers as available','<p>Tick the drivers who work today and press Confirm.</p>'+
      d.map(x=>`<label><input type="checkbox" value="${x.driver_id}">${esc(x.driver_name)} (id ${x.driver_id}) - now: ${esc(String(x.driver_status||'').replace('_',' '))}</label>`).join(''),
      async box=>{const ids=$$('input:checked',box).map(i=>+i.value);if(!ids.length)throw new Error('סמן לפחות נהג אחד.');
        return(await api('/api/drivers/set_available',{driver_ids:ids})).detail})};
  b('btnPoint').onclick=async()=>{
    const [p,d]=await Promise.all([api('/api/points/today'),api('/api/drivers/names')]);
    modal("Change a store's driver for today ("+p.day+')','<p>Choose one store, then choose its new driver, and press Confirm.</p>'+
      '<h4>1. Store</h4>'+(p.points.map(x=>`<label><input type="radio" name="pt" value="${x.point}">Store ${x.point} - driver now: ${esc(x.driver_name)}</label>`).join('')||'<p>No stores have a driver today.</p>')+
      '<h4>2. New driver</h4>'+d.drivers.map(x=>`<label><input type="radio" name="dr" value="${x.driver_id}">${esc(x.driver_name)} (id ${x.driver_id})</label>`).join(''),
      async box=>{const pt=$('[name=pt]:checked',box),dr=$('[name=dr]:checked',box);
        if(!pt||!dr)throw new Error('בחר חנות אחת ונהג אחד.');
        return(await api('/api/points/change_driver',{point:+pt.value,driver_id:+dr.value})).detail})};
  b('btnMaint').onclick=()=>modal('Reset and refresh','<p>Choose one option and press Confirm.</p>'+
    '<label><input type="radio" name="mt" value="1">Set the cartoons count of every driver back to 0</label>'+
    "<label><input type=\"radio\" name=\"mt\" value=\"2\">Start today's counting again (deletes today's counts and drivers in all the tables)</label>"+
    '<label><input type="radio" name="mt" value="3">Clear the counting table only (the cartoons and bags of every store)</label>',
    async box=>{const v=($('[name=mt]:checked',box)||{}).value;if(!v)throw new Error('בחר אפשרות אחת.');
      if(v==='1')return(await api('/api/maintenance/reset_counts',{})).detail;
      if(v==='3')return(await api('/api/maintenance/refresh_counting',{})).detail;
      const d=(await api('/api/maintenance/refresh_both',{})).detail;
      locked=false;const m=$('#cntMsg');if(m)m.hidden=true;await loadRows();   /* counting can start again */
      return d});
  b('btnToday').onclick=async()=>{                   /* view only: get_all_rows_counting_table() as a table */
    const ov=document.createElement('div');ov.className='ov';
    ov.innerHTML='<div class="box wide"><h3>Today Counting</h3><div class="mb"><p>טוען...</p></div><div class="row"><button class="x">Close</button></div></div>';
    document.body.appendChild(ov);const mb=$('.mb',ov),close=()=>{ov.remove();removeEventListener('keydown',esc_)};
    const esc_=e=>{if(e.key==='Escape')close()};addEventListener('keydown',esc_);
    $('.x',ov).onclick=close;ov.addEventListener('click',e=>{if(e.target===ov)close()});
    try{const d=await api('/api/maintenance/counting_today');
      mb.innerHTML=d.rows.length?'<p dir="rtl"><b>'+d.rows.length+' חנויות | קרטונים: '+d.total_cartoons+' | שקים: '+d.total_bags+'</b></p>'+table(d.rows)
        :'<p dir="rtl">טבלת הספירה ריקה: עדיין לא נספר כלום היום.</p>'}
    catch(e){mb.innerHTML='<p class="msg err">'+esc(e.message)+'</p>'}}}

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
    return say(m,'נא למלא את כל התיבות. אם אין קרטונים או שקים, הקלד 0.',false)}
  const rows=$$('#cntBody tr[data-n]').map(tr=>({store_number:+tr.dataset.n,cartoons:+$('.c',tr).value,bags:+$('.g',tr).value,
    note:$('.n',tr).value.trim()||null}));                    /* empty note -> null (None) */
  try{const r=await api('/api/counting/finish',{rows});locked=true;$$('#cntBody input').forEach(i=>i.disabled=true);check();
    say(m,r.detail||'הספירה נשמרה בהצלחה! אפשר להמשיך.',true);refreshViews()}
  catch(x){say(m,x.message,false)}}

/* ---------- tab 2 ---------- */
async function loadOut(){const o=$('#outTable');if(!o)return;
  try{o.innerHTML=table((await api('/api/output')).rows)}catch(e){say($('#outMsg'),e.message,false)}}
async function download(){const m=$('#outMsg');
  try{let r;try{r=await fetch('/api/export')}catch(e){throw new Error('אין חיבור לשרת. בדוק את האינטרנט ונסה שוב.')}
    if(!r.ok){let t;try{t=(await r.json()).detail}catch(e){}throw new Error(t||heStatus(r.status))}
    const a=document.createElement('a');a.href=URL.createObjectURL(await r.blob());
    a.download=(r.headers.get('content-disposition')||'').match(/filename="?([^";]+)/)?.[1]||'distribution_report.xlsx';a.click();say(m,'קובץ האקסל הורד בהצלחה.',true)}
  catch(e){say(m,e.message,false)}}

/* ---------- tool list: tabs 4, 5, 6 open one at a time, "Back to the tool list" returns here ---------- */
const TOOLS=['tab4','tab5','tab6'];
function tools(){
  const pick=$('#tools');if(!pick)return;
  const show=(id,scroll=true)=>{                     /* id = a tool to open, null = back to the list */
    $$('section.tool').forEach(s=>s.hidden=s.id!==id);pick.hidden=!!id;
    if(id==='tab6')line6Load();
    if(scroll)(id?$('#'+id):pick).scrollIntoView({block:'start'})};
  const go=id=>{history.replaceState(null,'','#'+(id||'tools'));show(id)};
  $$('[data-open]',pick).forEach(b=>b.onclick=()=>go(b.dataset.open));
  $$('.backBtn').forEach(b=>b.onclick=()=>go(null));
  const fromHash=()=>{const h=location.hash.slice(1);if(TOOLS.includes(h))show(h);else if(h==='tools')show(null)};
  addEventListener('hashchange',fromHash);fromHash()}

/* ---------- tab 6: change today's delivery line (3 steps in order + optional rebuild) ---------- */
const L6={stores:[],old:{}};                         /* old = point -> driver_id before step 2 (to pre-select in step 3) */
const l6=n=>$('#l6s'+n),l6msg=n=>$('.msg',l6(n));
function l6step(open){                               /* open = the step that may be used now; steps before it are done */
  [1,2,3,4].forEach(n=>{const f=l6(n);if(!f)return;f.disabled=n>open&&!(n===1);f.classList.toggle('done',n<open)})}
async function line6Load(){
  if(!$('#tab6'))return;
  try{const d=await api('/api/line/today');
    $$('.l6Day').forEach(e=>e.textContent=d.day);
    $('#l6Stores').value=d.stores_numbers.join(', ');$('#l6Areas').value=d.distribution_areas.join(', ');
    L6.stores=d.stores;d.points.forEach(p=>L6.old[p.point]=p.driver_id);
    $('.l6Old',l6(2)).innerHTML=d.points.length?table(d.points.map(p=>({store:p.point,driver:p.driver_name,driver_id:p.driver_id})))
      :'<p>Today has no points now.</p>'}
  catch(e){say(l6msg(1),e.message,false)}}
async function line6Rows(){                          /* step 3 table: one row per store of today's line */
  const [d,dr]=await Promise.all([api('/api/line/today'),api('/api/drivers/names')]);L6.stores=d.stores;
  const opts=sel=>'<option value="">No driver</option>'+dr.drivers.map(x=>`<option value="${x.driver_id}"${x.driver_id===sel?' selected':''}>${esc(x.driver_name)} (id ${x.driver_id})</option>`).join('');
  $('#l6Rows').innerHTML=d.stores.length?'<div class="tw"><table><tr><th>Store number</th><th>Store name</th><th>Driver</th></tr>'+
    d.stores.map(s=>`<tr data-p="${s.store_number}"><td>${s.store_number}</td><td>${esc(s.store_name)}</td><td><select>${opts(L6.old[s.store_number]??null)}</select></td></tr>`).join('')+'</table></div>'
    :'<p>Today\'s line has no stores. Go back to step 1.</p>'}
function line6(){
  if(!$('#tab6'))return;
  const list=(v,num)=>{v=v.trim();if(!v)return null;const a=v.split(num?/[\s,]+/:',').map(x=>x.trim()).filter(Boolean);
    if(num&&a.some(x=>!/^\d+$/.test(x)))throw new Error('מספרי החנויות צריכים להיות מספרים שלמים עם פסיקים ביניהם, לדוגמה: 1, 3, 5.');
    return num?a.map(Number):a};
  $('#l6Save').onclick=async()=>{const m=l6msg(1);
    try{const body={stores_numbers:list($('#l6Stores').value,true),distribution_areas:list($('#l6Areas').value,false)};
      if(!body.stores_numbers&&!body.distribution_areas)throw new Error('מלא מספרי חנויות, אזורים או את שניהם.');
      const r=await api('/api/line/patch',body);say(m,r.detail,true);await line6Load();l6step(2)}
    catch(e){say(m,e.message,false)}};
  $('#l6Clear').onclick=async()=>{const m=l6msg(2);
    if(!confirm('למחוק את כל שיוכי הנהגים של היום? את החדשים תזין בשלב 3.'))return;
    try{const r=await api('/api/line/clear_points',{});say(m,r.detail,true);await line6Rows();l6step(3)}
    catch(e){say(m,e.message,false)}};
  $('#l6Insert').onclick=async()=>{const m=l6msg(3);
    try{const points=$$('#l6Rows tr[data-p]').map(tr=>({point:+tr.dataset.p,driver_id:$('select',tr).value?+$('select',tr).value:null}));
      if(!points.length)throw new Error('אין חנויות לשמירה. חזור לשלב 1.');
      const r=await api('/api/line/insert_points',{points});
      say(m,r.detail+(r.warnings.length?' שים לב: '+r.warnings.join(' '):''),true);L6.old={};await line6Load();l6step(4);refreshViews()}
    catch(e){say(m,e.message,false)}};
  $('#l6Rebuild').onclick=async()=>{const m=l6msg(4);
    if(!confirm('ליצור רשימת ספירה חדשה מהקו של היום? הספירה שכבר הוזנה היום תימחק.'))return;
    try{const r=await api('/api/maintenance/refresh_both',{});say(m,'בוצע: '+r.detail,true);
      locked=false;const c=$('#cntMsg');if(c)c.hidden=true;await loadRows();refreshViews();l6step(5)}
    catch(e){say(m,e.message,false)}};
  l6step(1)}

document.addEventListener('DOMContentLoaded',()=>{
  sky();toolbar();$('#btnFinish')&&($('#btnFinish').onclick=finish);
  $('#btnDl')&&($('#btnDl').onclick=download);$('#btnRef')&&($('#btnRef').onclick=loadOut);
  loadRows().catch(()=>{});loadOut();loadDrivers();loadMerged();
  line6();tools();
  initForms().catch(e=>console.error(e));initPatch2().catch(e=>console.error(e))});