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
  if(power!=="on"){
   if(timer!==null)cancel(timer);
   timer=null;show("black",status);return;
  }
  if(boot){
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

function startDisplay(){
 let appearance=wirelessDefaults;
 const panel=document.getElementById("wireless-panel");
 const splash=document.getElementById("wireless-splash");
 let label="",level="",unit="",lastMarkup="",stream=null,lastEvent=0,request=0,lock=null;
 function draw(){
  if(!splash.hidden)splashWaves(splash.querySelector("canvas"));
  if(!panel.hidden){
   const portrait=innerWidth<=innerHeight;
   const rows=vfdRows(label,level,portrait,appearance.wrap);
   const face=panel.querySelector(".rz50");
   face.classList.toggle("multiline",rows.length>1);
   face.style.setProperty("--lines",rows.length);
   drawVfd(panel.querySelector(".vfd"),label,level,portrait,{...appearance,unit});
  }
 }
 const receive=displayController((view,status)=>{
  const wasHidden=panel.hidden;
  panel.hidden=view!=="panel";splash.hidden=view!=="splash";
  if(view==="splash"){draw();return}
  if(view!=="panel")return;
  const next=status.wireless||wirelessDefaults;
  const changed=appearance.font!==next.font||appearance.wrap!==next.wrap;
  appearance=next;
  const mode=appearance.mode;
  const nextLabel=wirelessText(status,mode);
  const nextLevel=mode==="mirror"||status.mirror_message||!status[mode]?"":String(status.volume_db??"");
  const markup=panelMarkup({...status,display:nextLabel+(nextLevel?" "+nextLevel:"")});
  if(!wasHidden&&!changed&&markup===lastMarkup)return;
  label=nextLabel;level=nextLevel;
  if(markup!==lastMarkup){
   panel.innerHTML=markup;
   unit=panel.querySelector("pre").dataset.unit;
   const canvas=document.createElement("canvas");
   canvas.className="vfd";canvas.setAttribute("aria-hidden","true");
   panel.querySelector(".display-center").append(canvas);
   lastMarkup=markup;
  }
  draw();
 });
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
