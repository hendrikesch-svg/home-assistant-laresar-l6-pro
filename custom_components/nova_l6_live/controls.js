// Local L6 device view. Only enhance matching HA cards. Keep their original rows intact.
const tag="nova-l6-controls-v110rc2";
const esc=s=>String(s??"").replaceAll("&","&amp;").replaceAll("<","&lt;").replaceAll(">","&gt;").replaceAll('"',"&quot;");
const paths={
spot:"M12 3a9 9 0 1 1-0.01 0 M12 8a4 4 0 1 1-0.01 0 M1 12h5m12 0h5M12 1v5m0 12v5",
robot:"M3 11a9 9 0 1 1 18 0v2a9 9 0 0 1-18 0z M4 10h16 M10 6h4 M9 15h6v3H9z",
clean:"M5 21h14l-2-8H7z M12 13V3 M9 21l1-4 M15 21l-1-4",
drive:"M12 2v20 M2 12h20 M8 6l4-4 4 4 M8 18l4 4 4-4 M6 8l-4 4 4 4 M18 8l4 4-4 4",
map:"M3 5l6-3 6 3 6-3v17l-6 3-6-3-6 3z M9 2v17 M15 5v17",
care:"M14 5a5 5 0 0 0-5 7l-6 6a2 2 0 0 0 3 3l6-6a5 5 0 0 0 7-6l-4 3-3-3 3-4z",
gear:"M3 6h4m4 0h10 M3 12h10m4 0h4 M3 18h4m4 0h10 M7 4h4v4H7z M13 10h4v4h-4z M7 16h4v4H7z",
start:"M7 4l12 8-12 8z",pause:"M8 5v14 M16 5v14",home:"M2 11l10-9 10 9 M5 10v11h14V10 M10 21v-7h4v7",
find:"M8 18H4l2-4V9a6 6 0 0 1 12 0v5l2 4H8 M10 21h4",
forward:"M12 21V3 M4 11l8-8 8 8",backward:"M12 3v18 M4 13l8 8 8-8",
left:"M21 12H3 M11 4l-8 8 8 8",right:"M3 12h18 M13 4l8 8-8 8",
stop:"M6 6h12v12H6z",close:"M6 6l12 12 M18 6L6 18",arrow:"M9 5l7 7-7 7",power:"M12 2v10 M6 5a9 9 0 1 0 12 0"
};
const icon=k=>`<svg viewBox="0 0 24 24" aria-hidden="true"><path d="${paths[k]}" fill="${['start','stop'].includes(k)?'currentColor':'none'}"/></svg>`;
const tabs={clean:"Reinigen",drive:"Fahren",map:"Karte",care:"Wartung",gear:"Gerät"};
const css=`
:host{display:block;color:var(--primary-text-color,#193449);--a:var(--primary-color,#007db3);--bg:var(--card-background-color,#fff);--line:var(--divider-color,#dce5eb);--dim:var(--secondary-text-color,#526778);--soft:color-mix(in srgb,var(--a) 10%,var(--bg));font:14px/1.4 var(--primary-font-family,system-ui)}
*{box-sizing:border-box}button,select{font:inherit;color:inherit;background:transparent;border:0;cursor:pointer;min-height:44px;border-radius:12px;padding:8px;font-weight:550;touch-action:manipulation}
button:hover:enabled{background:var(--soft)}button:active:enabled{transform:scale(.97)}button:disabled,select:disabled{opacity:.5;cursor:default}button:focus-visible,select:focus-visible{outline:2px solid var(--a);outline-offset:1px}
svg{width:23px;height:23px;stroke:currentColor;fill:none;stroke-width:1.9;stroke-linecap:round;stroke-linejoin:round;flex:none}
article{border:1px solid var(--line);border-radius:var(--ha-card-border-radius,16px);background:var(--bg);padding:16px}
h2,h3,p{margin:0}h2{font-size:19px;line-height:1.3}h3{font-size:15px;margin:17px 0 5px}small,.dim{font-size:13px;font-weight:400;color:var(--dim)}.line,.head,.btn{display:flex;align-items:center;gap:10px}.head,.line{justify-content:space-between}.line{padding:7px 0;border-bottom:1px solid var(--line);min-height:49px}.line:last-child{border:0}.line b{font-weight:550;text-align:right}.line>span{min-width:0;overflow-wrap:anywhere}
.btn{justify-content:center;gap:6px;color:var(--a);background:var(--soft)}.hero{background:var(--soft);width:100%;margin:12px 0;display:flex;align-items:center;gap:11px;text-align:left;padding:14px;color:inherit}.hero span{flex:1}.hero small{display:block;margin-top:3px}.hero svg{color:var(--a)}.hero svg:first-child{width:33px;height:33px}
.tiles,.trio,nav{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:7px}.tiles{grid-template-columns:repeat(4,minmax(0,1fr))}
.trio.pair{grid-template-columns:repeat(2,minmax(0,1fr))}.pair button{min-width:0;min-height:64px;overflow-wrap:anywhere}.tiles button,nav button{display:flex;flex-direction:column;align-items:center;justify-content:center;gap:5px;font-size:12px;min-height:60px;padding:5px 1px}.tiles svg{color:var(--a)}
.raw{width:100%;font-size:13px;color:var(--dim);margin-top:8px;padding:5px 0;min-height:34px;border-top:1px solid var(--line);border-radius:0}
dialog{background:var(--bg);color:inherit;border:0;border-radius:22px;padding:0;width:min(516px,96vw);max-width:96vw;max-height:94dvh;box-shadow:0 12px 55px #03172730;overscroll-behavior:contain}
dialog::backdrop{background:#071d2c75}header{position:sticky;top:0;background:var(--bg);z-index:2;padding:16px 18px 0}main{padding:12px 20px 20px}nav{grid-template-columns:repeat(5,minmax(0,1fr));margin-top:12px;border-bottom:1px solid var(--line);padding-bottom:8px;gap:2px}
nav button[aria-current=true],.on{background:var(--soft);color:var(--a)}.trio{margin:6px 0}.trio button{flex-direction:column;font-size:13px}.primary,.primary:hover:enabled{color:var(--text-primary-color,#fff);background:var(--a)}
select{background:var(--soft);max-width:54%;padding:7px}.line:has([data-id=set_empty_frequency]){display:grid;grid-template-columns:1fr;gap:4px}select[data-id=set_empty_frequency]{max-width:100%;width:100%}.switch{width:48px;display:grid;place-items:center;flex:none;padding:0}.switch i{background:var(--dim);border-radius:25px;padding:3px;width:42px;display:flex}.switch i:before{content:"";width:18px;height:18px;background:white;border-radius:100%}.switch[aria-checked=true] i{background:var(--a);justify-content:end}
.pad{display:grid;grid-template-columns:repeat(3,1fr);margin:18px auto;max-width:325px;gap:9px}.pad button[data-held]{background:var(--a)!important;color:var(--bg);outline:3px solid var(--a);outline-offset:2px;opacity:1}
.pad button[data-held] svg{stroke:currentColor}
.part{margin:12px 0 16px}.part .line{border:0;min-height:30px}
.part progress{width:100%;height:10px;display:block;accent-color:var(--a);margin:2px 0}
.part b{white-space:nowrap}.part small{display:block;margin-top:3px}
.pad button{touch-action:none;user-select:none;-webkit-touch-callout:none;aspect-ratio:1;border-radius:24px;flex-direction:column;font-size:12px}.pad svg{width:30px;height:30px}.pad .stop{color:var(--error-color,#c33c3c);background:color-mix(in srgb,currentColor 12%,var(--bg))}.pad .stop svg{width:37px;height:37px}.pad .forward,.pad .backward{grid-column:2}.pad .left{grid-column:1}.msg{padding:10px 12px;border-radius:10px;background:var(--soft);font-size:13px;margin:8px 0}.warn{color:var(--error-color,#b5352c)}.wide{width:100%;margin-top:8px}.metrics{text-align:center;background:var(--soft);padding:11px 2px;border-radius:12px;margin:12px 0}.metrics b{display:block;font-size:16px}.metrics small{font-size:11px}img{display:block;max-height:43dvh;max-width:100%;margin:10px auto;border-radius:12px}summary{cursor:pointer;padding:12px 0}.options{display:flex;gap:5px;flex-wrap:wrap}.options button{flex:auto;font-size:13px}
@media(max-width:390px){dialog{width:100vw;max-width:100vw;max-height:98dvh;border-radius:16px}header,main{padding-left:12px;padding-right:12px}nav button{font-size:11px}.pad{max-width:272px}.trio button{font-size:12px}}
`;
const domain='nova_l6_live';
const disable=ok=>ok?'':' disabled';
const tabButton=(k,active='')=>`<button data-tab="${k}" aria-current="${active===k}">${icon(k)}${tabs[k]}</button>`;
const btn=(k,label,i,ok=true,cl='')=>`<button class="btn ${cl}" data-action="${k}"${disable(ok)}>${i?icon(i):''}${label}</button>`;
const line=(label,content)=>`<div class="line"><span>${label}</span>${content}</div>`;
class Controls extends HTMLElement{
 constructor(){
  super();this.attachShadow({mode:'open'});this.shadowRoot.innerHTML=`<style>${css}</style><article></article><dialog aria-label="Robotersteuerung"><header></header><main></main></dialog>`;
  this.article=this.shadowRoot.querySelector('article');this.dlg=this.shadowRoot.querySelector('dialog');this.pick='trace';
  this.shadowRoot.addEventListener('click',e=>this.clickOn(e));
  this.shadowRoot.addEventListener('change',e=>this.change(e));
  this.dlg.addEventListener('pointerdown',e=>this.down(e),true);
  this.dlg.addEventListener('keydown',e=>{
   if(![' ','Enter'].includes(e.key)||!e.target.closest('.pad button:not(.stop)'))return;
   e.preventDefault();
   if(!e.repeat)this.down(e,true);
  });
  this.dlg.addEventListener('keyup',e=>{
   if(this.finger?.keyboard===e.key){e.preventDefault();this.release(true)}
  });
  this.dlg.addEventListener('focusout',e=>{if(this.finger?.keyboard&&this.finger.button===e.target)this.release()});
  for(const name of ['pointerup','pointercancel','lostpointercapture']){
   this.dlg.addEventListener(name,e=>{
    if(this.finger?.id===e.pointerId)this.release(name==='pointerup')
   });
  }
  this.dlg.addEventListener('pointermove',e=>{
   const f=this.finger;if(!f||e.pointerId!==f.id)return;
   const r=f.bounds;
   if((e.pointerType==="mouse"&&!e.buttons)||e.clientX<r.left-10||e.clientX>r.right+10||e.clientY<r.top-10||e.clientY>r.bottom+10)this.release()
  });
  this.dlg.addEventListener('contextmenu',e=>{if(this.finger||e.target.closest('.pad'))e.preventDefault()});
  this.dlg.addEventListener('cancel',()=>this.release());
  this.dlg.addEventListener('close',()=>{this.release();this.notice='';this.content=''});
 }
 disconnectedCallback(){this.release()}
 down(e,keyboard=false){
  const b=e.target.closest('button'),key=b?.dataset.action;
  if(key==='drive_stop'){this.release();return}
  if(!/^drive_(left|right|forward|backward)$/.test(key)||b.disabled||(!keyboard&&(!e.isPrimary||e.button!==0))||this.pending||this.finger)return;
  e.preventDefault();
  if(!keyboard){
   try{this.dlg.setPointerCapture(e.pointerId)}
   catch{return this.driveError('Kein sicherer Tastenkontakt. Erneut drücken.')}
  }
  b.setAttribute('data-held','');
  this.failure=false;this.notice=b.textContent.trim()+' · Taste gedrückt';this.message();
  const f=this.finger={button:b,keyboard:keyboard?e.key:null,id:e.pointerId,key,bounds:b.getBoundingClientRect(),at:performance.now(),
    token:Array.from(crypto.getRandomValues(new Uint8Array(12)),n=>n.toString(16).padStart(2,'0')).join('')};
  f.timer=setTimeout(()=>this.hold(f),180)
 }
 validFinger(f){
  return this.finger===f&&this.dlg.open&&this.tab==='drive'&&!document.hidden&&this.isConnected&&this.path===location.pathname&&page?.deviceId===this.deviceId
 }
 sendHold(f,action){return this.hass.callService(domain,'drive_hold',{token:f.token,action})}
 async hold(f){
  if(this.finger!==f)return;
  if(!this.validFinger(f)||!this.ok(f.key)||this.pending)return this.release();
  if(this.hass.user?.is_admin===false){this.release();return this.driveError('Halten benötigt ein HA-Administratorkonto.')}
  this.moving=f.held=true;this.failure=false;this.notice=f.button.textContent.trim()+' · Halten aktiv';
  this.commandError=null;this.pending=(this.pending||0)+1;this.update();
  const renew=async()=>{
   if(this.finger!==f)return;
   if(!this.validFinger(f)||performance.now()-f.at>6000)return this.release();
   if(f.waiting)return;
   f.waiting=true;
   try{await this.sendHold(f,'renew')}
   catch{this.release();this.driveError()}
   finally{f.waiting=false}
  };
  f.beat=setInterval(renew,140);
  try{
   const sent=this.sendHold(f,f.key.slice(6));
   setTimeout(()=>{if(this.finger===f)renew()},20);
   await sent;
   if(!this.failure)this.notice=this.finger===f?'Fahrfreigabe beendet. Loslassen und neu drücken.':'Stopp gesendet · Stillstand prüfen.'
  }catch(e){this.driveError(e.message)}
  finally{
   clearInterval(f.beat);f.button.removeAttribute('data-held');if(this.finger===f)this.finger=null;
   this.content='';
   this.pending--;this.moving=false;this.update()
  }
 }
 driveError(msg){this.failure=true;this.notice=msg||'Verbindung prüfen. Bei Bewegung am Gerät stoppen.';this.message()}
 release(tap=false){
  const f=this.finger;if(!f)return;
  const valid=this.validFinger(f);
  this.finger=null;clearTimeout(f.timer);clearInterval(f.beat);
  f.button.removeAttribute('data-held');
  this.content='';this.notice='';
  if(f.held){
   this.notice='Stopp angefordert …';this.message();
   this.sendHold(f,'release').catch(()=>this.driveError())
  }else if(tap&&valid&&performance.now()-f.at<250)this.perform(f.key)
  else if(this.isConnected)this.update()
 }
 get hass(){return this.card.hass}
 get(k){return this.hass.states[this.ids[k]]}
 ok(k){return !!this.get(k)&&this.get(k).state!=='unavailable'}
 state(k){return this.get(k)?.state}
 val(k){let s=this.get(k);if(!s||['unknown','unavailable'].includes(s.state))return '–';
 try{return esc(this.hass.formatEntityState(s))}catch{return esc(s.state)}}
 select(k,label,values=this.get(k)?.attributes.options||[],v=this.state(k),enabled=this.ok(k)){
 const intervals=this.get(k)?.attributes.intervalle||{};
 return line(label,`<select aria-label="${label}" data-id="${k}"${disable(enabled&&values.length)}>${values.includes(v)?'':'<option disabled selected>–</option>'}${values.map(x=>`<option${v===x?' selected':''} value="${esc(x)}">${esc(intervals[x]||x)}</option>`).join('')}</select>`)}
 toggle(k,label){return line(label,`<button class="switch" aria-label="${label}" data-action="${k}" role="switch" aria-checked="${this.state(k)==='on'}"${disable(this.ok(k)&&['on','off'].includes(this.state(k)))}><i></i></button>`)}
 metric(k,n){return `<span><b>${this.val(k)}</b><small>${n}</small></span>`}
 metrics(){return `<div class="trio metrics">${this.metric('area','Fläche')}${this.metric('minutes','Dauer')}${this.metric('battery','Akku')}</div>`}
 hero(tab,name,sub,i){return `<button class="hero" data-tab="${tab}">${icon(i)}<span>${name}<small>${sub}</small></span>${icon('arrow')}</button>`}
 update(){
  const v=this.get('mode_vacuum'),a=v.attributes;
  const status=this.state('mode_vacuum')==='unavailable'?'Nicht verfügbar':esc(a.betriebszustand||this.state('mode_vacuum'));
  const battery=this.val('battery'),active=this.state('control')==='on';
  const stats=(list)=>list.map(([k,n])=>line(n,`<b>${this.val(k)}</b>`)).join('');
  let body='';
  if(this.kind==='control')body=this.hero('clean','Robotersteuerung',status+' · '+battery,'robot')+'<div class="tiles">'+['drive','map','care','gear'].map(k=>tabButton(k)).join('')+'</div>';
  if(this.kind==='sensor')body=this.metrics()+stats([['last_run','Letzte Reinigung'],['schedule_report','Zeitplan'],['clean_count','Reinigungen gesamt'],['total_clean_area','Gesamtfläche'],['hours','Gesamtdauer']]);
  if(this.kind==='config')body=this.hero('gear','Geräteeinstellungen',active?'Lokale Steuerung aktiv':'Lokale Steuerung aus','gear');
  if(this.kind==='diagnostic')body=line('Oberfläche','1.1.0rc2')+line('HA-Modul',esc(a.fernsteuerung_version||'unbekannt'))+stats([['source','Quelle'],['receiver','LAN'],['coverage','Fahrspurabdeckung']]);
  const html=`<h2>${esc(this.card.header)}</h2>${body}<button class="raw" data-action="raw" aria-expanded="${this.hasAttribute('raw')}">${this.hasAttribute('raw')?'Einzelentitäten ausblenden  −':'Einzelentitäten anzeigen  +'}</button>`;
  if(this.last!==html){this.article.innerHTML=html;this.last=html}
  if(!this.dlg.open)return;
  const versions='UI 1.1.0rc2 · HA-Modul '+esc(a.fernsteuerung_version||'unbekannt');
  const h=`<div class="head"><div><h2>Robotersteuerung</h2><small>${status} · ${battery}<br>${versions}</small></div><button data-action="close" aria-label="Schließen">${icon('close')}</button></div><nav>${Object.keys(tabs).map(k=>tabButton(k,this.tab)).join('')}</nav>`;
  if(h!==this.head){this.dlg.querySelector('header').innerHTML=h;this.head=h}
  const features=a.supported_features||0,run=v.state,can=active&&this.ok('mode_vacuum');
  if(this.failure&&this.notice===this.commandError&&['Lädt','Voll geladen'].includes(status)&&!this.pending){
   this.notice='';this.failure=false;this.commandError=null;
  }
  const home=btn('return_to_base','Station','home',can&&(features&16)&&!['returning','docked'].includes(run)&&!['Lädt','Voll geladen'].includes(status));
  let out=(!active&&this.tab!=='gear')?'<div class="msg">Lokale Steuerung unter „Gerät“ aktivieren.</div>':'';
  if(a.fahrprofil==='Stopp unsicher')out+='<div class="msg warn">Stopp unsicher. Bei Bewegung direkt am Gerät stoppen.</div>';
  if(a.status&&a.status!=='Kein Fehler')out+=`<div class="msg warn">${esc(a.status)}</div>`;
  if(this.tab==='clean'){
   const pause=['cleaning','returning'].includes(run);
   out+=`<div class="trio">${btn(pause?'pause':'start',pause?'Pause':run==='paused'?'Fortsetzen':'Start',pause?'pause':'start',can&&(features&(pause?4:8192))&&(pause||['idle','docked','paused'].includes(run)),'primary')}${home}${btn('locate','Suchen','find',can&&(features&512))}</div>`;
   out+='<h3>Reinigung</h3>'+this.select('fan','Saugstärke',a.fan_speed_list,a.fan_speed,can&&(features&32))+this.toggle('set_boost_signal','Teppichbooster')+this.toggle('set_depth_signal','Tiefenreinigung')+this.toggle('set_custom_rooms','Individueller Raummodus');
   out+='<h3>Wischen</h3>'+this.toggle('set_mop_only','Nur wischen')+this.toggle('set_y_signal','Intensivreinigung (Y-Modus)')+this.select('set_water','Wassermenge')+line('Wischaufsatz',this.val('mop_signal'));
  }
  if(this.tab==='drive'){
   out+='<div class="pad">'+Object.entries({forward:'Vorwärts',left:'Links',stop:'Stopp',right:'Rechts',backward:'Rückwärts'}).map(([k,n])=>btn('drive_'+k,n,k,(k==='stop'?this.ok('drive_stop')||!!this.moving:this.ok('drive_'+k)&&!this.moving),k)).join('')+'</div>';
   const allowSpot=can&&(features&1024)&&!this.moving&&!this.pending;
   const spotButton=a.fleckenreinigung?btn('pause','Fleckenreinigung pausieren','pause',can&&(features&4)):btn('clean_spot','Fleckenreinigung','spot',allowSpot);
   out+='<div class="trio pair">'+spotButton+home+'</div>';
   if(!allowSpot&&!a.fleckenreinigung&&!this.moving)out+='<p class="dim">Fleckenreinigung erst nach dem Anhalten abseits der Station.</p>';
   out+='<p class="dim">Pfeil halten, zum Stoppen loslassen. Nach 6 s erneut drücken. Nur unter Sicht fahren. Bei Verbindungsverlust am Roboter stoppen.</p>';
  }
  if(this.tab==='drive'&&a.letzte_fernsteuerung?.art){
   const log=a.letzte_fernsteuerung;
   out+='<p class="dim">Zuletzt · '+(log.art==='halten'?'Halten':'Taste')+' · Richtung gesendet × '+esc(log.richtungsbefehle)+' · '+(log.stopp_gesendet?'Stopp gesendet':'Stopp nicht bestätigt')+'</p>'
  }
  if(this.tab==='map'){
   const images={trace:'Fahrspur',reference_view:'Referenz',saved_trace:'Letzte Fahrt',lan_map:'LAN-Karte',zone_snapshot:'Zonen',cloud_map:'Tuya'};
   const src=this.get(this.pick)?.attributes.entity_picture;
   out+='<div class="options">'+Object.entries(images).filter(([k])=>this.ids[k]).map(([k,n])=>`<button data-img="${k}" class="${this.pick===k?'on':''}"${disable(this.ok(k))}>${n}</button>`).join('')+'</div>';
   const caption=this.get(this.pick)?.attributes.darstellung;
   if(caption)out+='<p class="dim">'+esc(caption)+'</p>';
   out+=this.ok(this.pick)&&src&&src.startsWith('/api/image_proxy/')?`<img src="${esc(src)}" alt="${images[this.pick]}">`:'<p class="msg">Noch kein Bild empfangen.</p>';
   out+=this.metrics()+'<h3>Über LAN anfordern</h3><div class="trio">'+['map','path','both'].map((k,i)=>btn('button_get_'+k,['Karte','Fahrspur','Beides'][i],null,this.ok('button_get_'+k))).join('')+'</div>';
   if(this.ids.map_view)out+=this.select('map_view','Kartenarchiv');
   out+=this.toggle('save_image','Letzte Fahrspur speichern');
  }
  if(this.tab==='care'){
   out+='<h3>Verbleibende Lebensdauer</h3>';
   let measured=0;const eligible=[];
   for(const [dp,label] of [[119,'Seitenbürste'],[120,'Hauptbürste'],[121,'Filter']]){
    const k='supply_'+dp,x=this.get(k)?.attributes;
    const time=x?.letzte_meldung_utc?new Date(x.letzte_meldung_utc).toLocaleString('de-DE',{dateStyle:'short',timeStyle:'short'}):'';
    const value=this.val(k);
    const n=Number.parseFloat(this.state(k)),known=value!=='–'&&Number.isFinite(n)&&n>=0&&n<=100;
    if(known){measured++;if(time&&x.quelle?.startsWith('LAN')&&n<100)eligible.push(label)}
    const hours=Number.isFinite(x?.reststunden)?' · '+x.reststunden.toLocaleString('de-DE')+' h':'';
    const bar=known?`<progress max="100" value="${n}" aria-label="${label}"></progress>`:'';
    const source=time?'<small>'+esc(time)+' · '+esc(x.quelle||'')+'</small>':known&&x?.quelle?'<small>'+esc(x.quelle)+'</small>':'';
    out+='<div class="part">'+line(label,'<b>'+(known?value+hours:'Keine Meldung')+'</b>')+bar+source+'</div>'
   }
   out+=btn('button_supplies',this.reading?'Abruf läuft …':'Restlaufzeiten abrufen',null,this.ok('button_supplies')&&!this.reading,'wide');
   const report=this.get('button_supplies')?.attributes.letzter_abruf;
   const result=report?.ergebnis||a.wartungsabruf;
   const when=report?.utc?new Date(report.utc).toLocaleTimeString('de-DE')+' · ':'';
   out+='<p class="msg">'+(this.reading?'Warte auf Antwort des Roboters …':result?esc(when+result):'Noch kein Abruf seit dem Neustart.')+'</p>';
   if(measured<3)out+='<p class="dim">Fehlende Werte lassen sich unten aus Smart Life übernehmen.</p>';
   const local=this.get('maintenance')?.attributes||{};
   out+='<h3>Lokale Restlaufzeit</h3><p class="dim">Schätzung ab Eingabe anhand der Gesamtreinigungsdauer. Keine Änderung am Roboter.</p>';
   for(const [part,label] of Object.entries({side_brush:'Seitenbürste',main_brush:'Hauptbürste',filter:'Filter'})){
    const row=local.lokale_teile?.[part];
    const value=Number.isFinite(row?.estimated_hours)?row.estimated_hours.toLocaleString('de-DE')+' h · '+row.estimated_percent.toLocaleString('de-DE')+' %':row?.status?'Gesamtzähler prüfen':Number.isFinite(row?.hours_since_service)?row.hours_since_service.toLocaleString('de-DE')+' h seit Wechsel':'';
    out+=line(label+(value?'<br><small>'+esc(value)+'</small>':''),btn('local_'+part,value?'Anpassen':'Stand eintragen',null,this.hass.user?.is_admin&&this.ok('maintenance_marker')&&!this.pending));
   }
   out+='<h3>Allgemeine Wartung</h3>'+stats([['maintenance','Seit Wartung']]);
   if(local.vermerkt_am)out+='<p class="dim">Vermerkt am '+esc(new Date(local.vermerkt_am).toLocaleString('de-DE'))+'</p>';
   out+=btn('maintenance_marker','Wartung lokal vermerken',null,this.ok('maintenance_marker'),'wide');
   if(eligible.length)out+='<h3>Gerätezähler</h3><p class="dim">Nur nach einem Austausch an der Station. Auswahl gilt 45 Sekunden.</p>'+this.select('reset_choice','Ersetztes Teil',['Keine Auswahl',...eligible])+btn('reset_confirm','Teilezähler zurücksetzen',null,eligible.includes(this.state('reset_choice'))&&this.ok('reset_confirm'),'wide warn');
   else out+='<p class="dim">Gerätereset gesperrt. Kein LAN-Zähler unter 100 % verfügbar.</p>';
  }
  if(this.tab==='gear'){
   out+='<h3>Lokale Bedienung</h3>'+this.toggle('listener','LAN-Dauerempfang')+this.toggle('control','Lokale Steuerung')+this.toggle('restore_control','Freigabe beibehalten');
   out+='<h3>Station</h3>'+this.select('set_empty_frequency','Absaughäufigkeit')+btn('button_empty','Staub absaugen','home',this.ok('button_empty'),'wide');
   out+='<h3>Ton</h3>'+this.select('speech_volume','Sprachlautstärke',Array.from({length:11},(_,i)=>String(i)));
   const schedule=this.get('schedule_report')?.attributes||{};
   for(const [key,title] of [['reinigungszeiten','Reinigungstimer'],['ruhefenster','Ruhezeiten']]){
    out+='<h3>'+title+'</h3>';
    const rows=schedule['zuletzt_'+key]||schedule[key]||[];
    const stamp=schedule[key+'_utc']||schedule.empfangen_utc;
    if(!rows.length){out+='<p class="dim">Noch keine Zeitmeldung empfangen.</p>';continue}
    for(const row of rows){
     const daily=Array.isArray(row.tagcodes)&&new Set(row.tagcodes).size===7&&(!row.tagcodes.includes(0)||!row.tagcodes.includes(7));
     const label=key==='ruhefenster'?row.von.slice(0,5)+' – '+row.bis.slice(0,5)+(row.über_mitternacht?' (+1 Tag)':''):(daily?'Täglich · ':'')+row.start.slice(0,5);
     out+=line(esc(label),row.aktiv===true?'Aktiv':row.aktiv===false?'Aus':'Status unbekannt');
    }
    if(stamp)out+='<p class="dim">Zuletzt gemeldet · '+esc(new Date(stamp).toLocaleString('de-DE',{dateStyle:'short',timeStyle:'short'}))+'</p>';
   }
   out+='<p class="dim">Zeiten und Aktivierung in Smart Life ändern. Die letzte Meldung kann veraltet sein. Zum Aktualisieren den jeweiligen Zeitplan in der App öffnen.</p>';
  }
  const main=this.dlg.querySelector('main');
  // Keep the actual pointer target mounted during the gesture, even on HA state updates.
  if(this.tab==='drive'&&this.finger){
   for(const button of main.querySelectorAll('.pad button')){
    button.disabled=button!==this.finger.button&&button.dataset.action!=='drive_stop';
   }
   const spot=main.querySelector('[data-action=clean_spot]');if(spot)spot.disabled=true;
   this.message();return
  }
  if(this.content!==out){
   const f=this.shadowRoot.activeElement, key=f?.dataset.id||f?.dataset.action;
   main.innerHTML=out;this.content=out;
   if(key&&/^[a-z_]+$/.test(key))main.querySelector(`[data-action="${key}"],[data-id="${key}"]`)?.focus({preventScroll:true});
  }
  this.message()
 }
 message(){
  let m=this.dlg.querySelector('[role=status]');
  if(!m){m=document.createElement('div');m.setAttribute('role','status');this.dlg.querySelector('header').append(m)}
  const driving=this.tab==='drive';
  m.hidden=!this.notice&&!driving;
  m.style.cssText=driving?'min-height:2.6em;margin:4px 0;display:grid;align-items:center;font-size:13px':'';
  m.className=this.failure&&this.notice?'msg warn':'msg';
  m.textContent=this.notice||(driving?'Halten zum Fahren · Tippen zum Rangieren':'');
 }
 async localHours(part){
  const label={side_brush:'Seitenbürste',main_brush:'Hauptbürste',filter:'Filter'}[part];
  if(!label||this.pending||!this.hass.user?.is_admin||this.deviceId!==page?.deviceId)return;
  const max=part==='main_brush'?300:150;
  const raw=prompt(label+' · aktuelle Reststunden aus Smart Life (0 bis '+max+'). Nach einem Wechsel '+max+' eintragen. Nur in HA speichern.');
  if(raw===null)return;
  const input=raw.trim().replace(',','.'),hours=Number(input);
  if(!/^[0-9]{1,3}([.][0-9]{1,2})?$/.test(input)||hours>max){this.failure=true;this.notice='Bitte 0 bis '+max+' Stunden eingeben.';this.message();return}
  this.failure=false;this.pending=1;this.notice='Speichere …';this.update();
  try{await this.hass.callService(domain,'mark_part_serviced',{part,remaining_hours:hours});
   this.notice=label+' · '+hours.toLocaleString('de-DE')+' h als lokaler Ausgangswert gespeichert.'}
  catch(e){this.failure=true;this.notice=e.message||'Speichern fehlgeschlagen.'}
  finally{this.pending=0;this.update()}
 }
 async perform(key,data={}){
  const vac=['fan','start','pause','locate','return_to_base','clean_spot'].includes(key);
  const target=vac?'mode_vacuum':key,id=this.ids[target];
  if(!id||!this.card.isConnected||!this.dlg.open)return;
  if(location.pathname!==this.path||page?.deviceId!==this.deviceId)return;
  if(!this.ok(target)&&!(key==='drive_stop'&&this.moving))return;
  const direction=key.startsWith('drive_')&&key!=='drive_stop';
  if(this.pending&&key!=='drive_stop')return;
  const type=id.split('.')[0];
  const service=vac?(key==='fan'?'set_fan_speed':key):type==='button'?'press':type==='switch'?(this.state(key)==='on'?'turn_off':'turn_on'):type==='number'?'set_value':'select_option';
  if(!['vacuum','button','number','select','switch'].includes(type))return;
  if(key==='clean_spot'&&(this.finger||this.moving||this.state('mode_vacuum')==='paused'&&!confirm('Fleckenreinigung an dieser Stelle starten? Der pausierte Lauf könnte enden.')))return;
  if(key==='reset_confirm'&&!confirm(`Gerätezähler für „${this.state('reset_choice')}“ wirklich zurücksetzen?`))return;
  if(key==='maintenance_marker'&&!confirm('Lokale Wartungsmarke jetzt ersetzen?'))return;
  if(key==='control'&&service==='turn_on'&&!confirm('Lokale Gerätebefehle für Home Assistant und Automationen freigeben?'))return;
  if(direction)this.moving=true;
  if(key==='button_supplies')this.reading=true;
  const prev=this.get('mode_vacuum')?.attributes.letzter_befehl;
  this.commandError=null;this.pending=(this.pending||0)+1;this.failure=false;this.notice='Wird ausgeführt …';this.update();
  try{
   await this.hass.callService(type,service,{entity_id:id,...data});
   const result=this.get('mode_vacuum')?.attributes.letzter_befehl;
   if(!this.failure)this.notice=key==='maintenance_marker'?'Wartung in HA vermerkt. Teilezähler unverändert.':key==='button_supplies'?'':key.startsWith('drive_')?'Fahrbefehl gesendet. Bewegung am Gerät prüfen.':(key.startsWith('button_')||key==='reset_confirm')?(prev!==result&&result?.ergebnis)||'Anforderung gesendet.':'';
  }catch(e){this.failure=true;this.notice=e.message||'Befehl nicht bestätigt. Gerät prüfen.';
   if(['pause','return_to_base'].includes(key)&&this.notice.includes('LAN-Status')){
    this.commandError=this.notice='Letzter Befehl gesperrt. Aktuellen Zustand am Gerät prüfen.'
   }}
  finally{if(key==='button_supplies')this.reading=false;if(direction)this.moving=false;this.pending--;this.content='';this.update()}
 }
 clickOn(e){
  const b=e.target.closest('button');if(!b||b.disabled)return;
  const {tab,img,action}=b.dataset;
  if(e.detail&&/^drive_(forward|backward|left|right)$/.test(action))return;
  if(tab){this.release();this.tab=tab;this.notice='';this.failure=false;if(!this.dlg.open)this.dlg.showModal();this.update();this.dlg.scrollTop=0;return}
  if(img){this.pick=img;this.update();return}
  if(action==='raw'){this.toggleAttribute('raw');this.update();return}
  if(action==='close'){this.dlg.close();return}
  if(action?.startsWith('local_'))return this.localHours(action.slice(6));
  if(action)this.perform(action)
 }
 change(e){
  const s=e.target,k=s.dataset.id,v=s.value;
  if(!k)return;
  s.value=k==='fan'?this.get('mode_vacuum').attributes.fan_speed:this.state(k);
  this.perform(k,k==='fan'?{fan_speed:v}:k==='speech_volume'?{value:Number(v)}:{option:v})
 }
}
// Operate only on a matching device page. No global entity or component patches.
function findPage(root){
 const page=root.querySelector('ha-config-device-page');if(page)return page;
 for(const el of root.querySelectorAll('*'))if(el.shadowRoot){
   const hit=findPage(el.shadowRoot);if(hit)return hit
 }
}
let page,oldPath,active=[];
function clear(){for(const el of active){el.dlg?.close();el.remove();el.rule?.remove()}active=[]}
function sync(){
 const path=location.pathname;
 if(oldPath!==path){clear();page=null;oldPath=path}
 if(!path.includes('/config/devices/device/')||document.hidden)return;
 if(!page?.isConnected)page=findPage(document);
 if(!page?.shadowRoot)return;
 const cards=[...page.shadowRoot.querySelectorAll('ha-device-entities-card')];
 const rows=cards.flatMap(c=>c.entities||[]);
 const vacuum=rows.find(r=>r.platform===domain&&r.unique_id===domain+'_mode_vacuum'&&!r.disabled_by);
 if(!vacuum||!cards[0]?.hass?.states[vacuum.entity_id]||page.deviceId!==vacuum.device_id){clear();return}
 const ids=Object.fromEntries(rows.filter(r=>r.platform===domain&&r.device_id===vacuum.device_id&&r.unique_id?.startsWith(domain+'_')&&!r.disabled_by).map(r=>[r.unique_id.slice(domain.length+1),r.entity_id]));
 if(!ids.listener){clear();return}
 active=active.filter(el=>el.isConnected);
 for(const card of cards){
  const root=card.shadowRoot,entities=card.entities;
  if(!root?.querySelector('ha-card')||!entities?.length||entities.some(r=>r.platform!==domain||r.device_id!==vacuum.device_id)){
    const old=root?.querySelector(tag);old?.rule?.remove();old?.remove();continue
  }
  const kind=entities.some(r=>r.entity_id===vacuum.entity_id)?'control':entities[0].entity_category||'sensor';
  let el=root.querySelector(tag);
  if(!el){
    el=document.createElement(tag);el.card=card;
    el.rule=document.createElement('style');el.rule.textContent=`${tag}:not([raw]) ~ ha-card{display:none!important}`;
    root.prepend(el.rule,el);active.push(el);
  }
  el.path=location.pathname;el.deviceId=vacuum.device_id;el.ids=ids;el.kind=kind;el.update()
 }
}
function refresh(){try{sync()}catch(e){clear();console.warn('NOVA: Standardansicht aktiv.',e.message)}}
if(!customElements.get(tag)){
 customElements.define(tag,Controls);
 window.addEventListener('location-changed',refresh);
 window.addEventListener('popstate',refresh);
 const releaseAll=()=>active.forEach(el=>el.release());
 for(const event of ['blur','pagehide','offline'])window.addEventListener(event,releaseAll);
 document.addEventListener('visibilitychange',()=>{if(document.hidden)releaseAll();refresh()});
 setInterval(refresh,750);refresh()
}
