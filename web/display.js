"use strict";
// Power transitions, not web page loads or reconnections, start the splash.
function displayController(show,delay=setTimeout,cancel=clearTimeout){
 let previous=null,seenWakeup=null,timer=null,latest=null;
 return status=>{
  latest=status;
  const power=status.power;
  const boot=power==="on"&&(previous==="standby"||
    (seenWakeup!==null&&status.wakeup>seenWakeup));
  if(power!=="unknown")previous=power;
  if(power!=="unknown"&&Number.isInteger(status.wakeup))seenWakeup=status.wakeup;
  if(power!=="on"||status.blackout){
   if(timer!==null)cancel(timer);
   timer=null;show("black",status);return;
  }
  if(status.pure_audio&&timer!==null){cancel(timer);timer=null}
  if(boot&&!status.pure_audio){
   if(timer!==null)cancel(timer);
   show("splash",status);
   timer=delay(()=>{timer=null;show("panel",latest)},2000);
  }else if(timer===null)show("panel",status);
 };
}

function splashWaves(canvas){
 const w=canvas.clientWidth,h=canvas.clientHeight;
 if(!w||!h)return;
 const d=Math.min(2,window.devicePixelRatio||1);
 canvas.width=Math.round(w*d);canvas.height=Math.round(h*d);
 const ctx=canvas.getContext("2d");ctx.scale(d,d);
 const grad=ctx.createLinearGradient(0,0,w,0);
 [[0,"#703eff00"],[.1,"#6c50ff"],[.26,"#36e6ff"],[.48,"#6839eb11"],[.52,"#7339ee11"],[.75,"#af55ff"],[.89,"#59ccff"],[1,"#6c44fd00"]].forEach(([x,c])=>grad.addColorStop(x,c));
 ctx.strokeStyle=grad;ctx.globalAlpha=.54;
 for(let k=0;k<18;k++){
  ctx.beginPath();
  for(let x=0;x<=w;x+=2){
   const t=x/w;
   const y=h*.5+Math.min(h*.18,w*.12)*Math.sin(Math.PI*t)*Math.sin(t*15+1.2)*Math.cos(t*8+k*.075)*(k/24+.25);
   ctx.lineTo(x,y);
  }
  ctx.stroke();
 }
}

function wirelessReadout(status,appearance,overlay){
 if(status.pure_audio)return [panelText(status),""];
 const mode=appearance.mode;
 const fallback=status.fallback||panelText(status);
 if(mode==="mirror")return [status.native_display||status.mirror_message?panelText(status):fallback,""];
 if(mode==="info"){
  if(status.mode_notice)return [wirelessText(status,"listening"),""];
  if(overlay&&appearance.hide_volume){
   const name=status.volume_input||status.display?.replace(/\s*[+\-−]\d{1,3}\.\d\s*$/,"").trim();
   if(name&&status.volume_db)return [name,String(status.volume_db)];
   if(fallback!=="—")return [fallback,""];
  }
  if(!status.info)return [fallback,""];
  return [status.info,appearance.hide_volume?"":String(status.volume_db??"")];
 }
 if(!status[mode]&&!status.mirror_message)return [fallback,""];
 if(!appearance.hide_volume){
  return [wirelessText(status,mode),status.mirror_message||!status[mode]?"":String(status.volume_db??"")];
 }
 const display=status.display||"";
 const volumeMessage=/^(?:vol(?:ume)?\s*)?[+\-−]?\d{1,3}(?:\.\d)?(?:\s*dB)?$/i.test(display.trim())||/^vol(?:ume)?\b/i.test(display);
 if(status.mirror_message&&!volumeMessage)return [wirelessText(status,mode),""];
 const input=display.replace(/\s*[+\-−]\d{1,3}\.\d(?:\s*dB)?\s*$/i,"").trim();
 const name=status.volume_input||(!volumeMessage&&input)||"";
 if(overlay)return [name,String(status.volume_db??"")];
 if(status[mode])return [wirelessText({...status,mirror_message:false},mode),""];
 return [name||"—",""];
}
function volumeOverlay(render,delay=setTimeout,cancel=clearTimeout){
 let timer;
 return (view,status)=>{
  cancel(timer);
  const ms=view==="panel"&&["listening","codec","info"].includes(status.wireless?.mode)&&status.wireless?.hide_volume?status.volume_ms:0;
  render(view,status,ms>0);
  if(ms>0)timer=delay(()=>render(view,status,false),ms);
 };
}
// Use the version of the loaded page, not the first event after a restart.
function displayVersionGuard(loaded,reload,storage){
 let reloading=false;
 return version=>{
  if(reloading)return false;
  if(!version||!loaded||version===loaded){
   if(version&&loaded)try{storage.removeItem("ocd-reload-version")}catch{}
   return true;
  }
  try{
   if(storage.getItem("ocd-reload-version")===version)return true;
   storage.setItem("ocd-reload-version",version);
  }catch{}
  reloading=true;reload();return false;
 };
}
// Cache only fonts that have been selected. A late load must not repaint
// a different selection or wake a blacked-out panel.
const loadedFonts=new Map();
function loadDisplayFont(id,refresh){
 if(!Object.hasOwn(wirelessFonts,id)||Object.hasOwn(dashboardFonts,id)||loadedFonts.has(id))return;
 if(typeof FontFace==="undefined")return;
 const face=new FontFace("ocd-"+id,'url("/fonts/'+id+'.woff2")');
 loadedFonts.set(id,face);
 face.load().then(ready=>{
  document.fonts.add(ready);
  refresh();
 }).catch(()=>{loadedFonts.delete(id)});
}

function wirelessOpacity({wireless,dimmer}){
 if(!wireless?.dimmer_integration||!["00","01","02"].includes(dimmer))return 1;
 return (100-wireless["dim"+dimmer])/100;
}

function startDisplay(){
 let appearance=wirelessDefaults;
 const panel=document.getElementById("wireless-panel");
 const splash=document.getElementById("wireless-splash");
 let native=false,label="",level="",unit="",lastMarkup="",stream=null,lastEvent=0,request=0,lock=null;
 function draw(){
  if(!splash.hidden)splashWaves(splash.querySelector("canvas"));
  if(!panel.hidden){
   const portrait=innerWidth<=innerHeight;
   const fixed=appearance.mode==="mirror"||native;
   const rows=vfdRows(label,level,portrait,appearance.wrap&&!fixed);
   const face=panel.querySelector(".rz50");
   face.classList.toggle("multiline",rows.length>1);
   face.style.setProperty("--lines",rows.length);
   drawVfd(panel.querySelector(".vfd"),label,level,portrait,{...appearance,unit,native,fixed,receiverStyle:true});
  }
 }
 let storage;
 try{storage=window.sessionStorage}catch{}
 const currentVersion=displayVersionGuard(panel.dataset.version,()=>location.reload(),storage);
 const render=displayController(volumeOverlay((view,status,overlay)=>{
  const wasHidden=panel.hidden;
  panel.hidden=view!=="panel";splash.hidden=view!=="splash";
  if(view==="splash"){draw();return}
  if(view!=="panel")return;
  const next=status.wireless||wirelessDefaults;
  const changed=appearance.show_empty!==next.show_empty||appearance.inactive_brightness!==next.inactive_brightness||
    appearance.mode!==next.mode||appearance.font!==next.font||appearance.wrap!==next.wrap||
    appearance.text_color!==next.text_color||appearance.indicator_color!==next.indicator_color;
  if(changed||wasHidden){
   panel.style.setProperty("--indicator-color",next.indicator_color||wirelessDefaults.indicator_color);
   panel.style.setProperty("--text-glow",(next.text_color||wirelessDefaults.text_color)+"50");
  }
  appearance=next;
  loadDisplayFont(next.font,()=>{if(appearance.font===next.font&&!panel.hidden)draw()});
  let [nextLabel,nextLevel]=wirelessReadout(status,appearance,overlay);
  if(nextLabel==="—"&&status.native_display!=="—"&&!nextLevel)nextLabel="";
  const line=nextLabel+(nextLevel?" "+nextLevel:"");
  const native_display=!nextLevel&&(nextLabel===status.native_display||
    (appearance.mode==="info"&&nextLabel===status.info))?nextLabel:"";
  const markup=panelMarkup({...status,display:line,native_display});
  if(!wasHidden&&!changed&&markup===lastMarkup)return;
  label=nextLabel;level=nextLevel;
  if(markup!==lastMarkup){
   panel.innerHTML=markup;
   const readout=panel.querySelector("pre");
   unit=readout.dataset.unit;native=!!readout.dataset.cells;
   const canvas=document.createElement("canvas");
   canvas.className="vfd";canvas.setAttribute("aria-hidden","true");
   panel.querySelector(".display-center").append(canvas);
   lastMarkup=markup;
  }
  draw();
 }));
 const receive=status=>{
  if(!currentVersion(status.version))return;
  // Apply before any redraw shortcut, including while the splash is running.
  // Opacity leaves the receiver stream and touch handling active at 100% dimming.
  panel.style.opacity=splash.style.opacity=wirelessOpacity(status);
  render(status);
 };
 const offline=()=>receive({power:"unknown"});
 function signIn(){
  stream?.close();offline();
  location.replace("/login?display");
 }
 async function refresh(){
  const seq=++request;
  try{
   const r=await fetch("/api/display",{cache:"no-store"});
   if(seq!==request)return;
   if(r.status===401){signIn();return}
   if(!r.ok)throw Error("Display unavailable");
   const status=await r.json();
   if(seq===request)receive(status);
  }catch{if(seq===request)offline()}
 }
 function connect(){
  refresh();
  if(typeof EventSource!=="function")return;
  stream?.close();
  try{stream=new EventSource("/api/display/events")}catch{lastEvent=0;return}
  stream.addEventListener("state",ev=>{
   try{const state=JSON.parse(ev.data);lastEvent=Date.now();++request;receive(state)}
   catch{lastEvent=0;refresh()}
  });
  stream.addEventListener("ping",()=>{lastEvent=Date.now()});
  stream.addEventListener("auth",signIn);
  stream.onerror=()=>{lastEvent=0;refresh()};
 }
 async function keepAwake(){
  if(!document.hidden&&!lock&&navigator.wakeLock){
   try{
    lock=await navigator.wakeLock.request("screen");
    lock.addEventListener("release",()=>{lock=null});
   }catch{} // Non-HTTPS and older devices can still display the panel.
  }
 }
 document.addEventListener("click",async()=>{
  try{
   if(document.fullscreenElement)await document.exitFullscreen();
   else await document.documentElement.requestFullscreen?.();
  }catch{} // Keep the viewport-sized display if native fullscreen is unavailable.
  keepAwake();
 });
 document.addEventListener("visibilitychange",()=>{if(!document.hidden){keepAwake();refresh()}});
 window.addEventListener("resize",draw);
 window.addEventListener("pagehide",()=>{stream?.close();++request;lock?.release()});
 window.addEventListener("pageshow",ev=>{if(ev.persisted){lastEvent=0;connect();keepAwake()}});
 setInterval(()=>{if(Date.now()-lastEvent>15000)refresh()},3000);
 connect();keepAwake();
}
if(typeof document!=="undefined")startDisplay();
