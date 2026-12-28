// Physical coordinates and hit targets share the same 2024 × 832 reference.
function receiverFace(){
 return `<div class="rz-stage"><div class="rz-receiver">
<canvas id="receiver-art" role="img" aria-label="Emulated Onkyo TX-RZ50 front panel"></canvas>
<div class="glass"></div><div class="pure-led"></div>
<div id="front-panel" class="surface" role="img" aria-label="Receiver display"></div>
<div id="panel-actions" role="group" aria-label="Receiver controls">
 <div id="volume-pad" class="rz-pad" hidden role="group" aria-label="Volume">
 <button class="step" data-key="volume-down" aria-label="Volume down">−</button><button data-key="mute" aria-pressed="false">MUTE</button><button class="step" data-key="volume-up" aria-label="Volume up">+</button></div>
 <div id="input-bank" role="group" aria-label="Main zone inputs"><button id="input-trigger" class="rz-hit" aria-expanded="false" aria-label="Choose input" aria-controls="input-pad" data-pad="input-pad"></button></div>
 <div id="input-pad" class="rz-pad" hidden role="group" aria-label="Input selection"><div class="sel-row"><button class="step" data-key="input-down" aria-label="Previous input">−</button><span class="sel-label">SEL</span><button class="step" data-key="input-up" aria-label="Next input">+</button></div><div id="input-choices" role="group" aria-label="Inputs"></div></div>
 <div id="mode-pad" class="rz-pad" hidden role="group" aria-label="Listening modes"></div>
</div>
</div></div>`;
}

const faceInputs=["10","02","01","11","05","03","23","12","22","26","2B","2E"];
const faceButtons=[
 ["power","On / Standby",137,187,99],["volume","Volume and mute",1775,564,340,"volume-pad"],
 ["mode","Listening mode",137,650,115,"mode-pad"],["info","Info",821,478],["setup","Setup",895,478],
 ["return","Return",1127,478],["dimmer","Dimmer",1201,478],["quick","Quick Menu",1012,623],
 ["enter","Enter",1012,520,60],["up","Up",1012,464],["down","Down",1012,576],
 ["left","Left",956,520],["right","Right",1068,520]
];

function bindReceiverFace(){
 const stage=$(".rz-stage"),actions=$("#panel-actions"),bank=$("#input-bank"),trigger=$("#input-trigger");
 const view=$("#receiver-view"),front=$("#front-panel"),appearance=$("#dashboard-appearance"),result=$("#control-result");
 const hit=(parent,label,x,y,w,h,unitX=2024,unitY=832)=>{
  const b=document.createElement("button");
  b.type="button";b.className="rz-hit";b.title=label;b.setAttribute("aria-label",label);
  Object.assign(b.style,{left:x/unitX*100+"%",top:y/unitY*100+"%",width:w/unitX*100+"%",height:h/unitY*100+"%"});
  parent.append(b);return b;
 };
 for(const [key,label,x,y,size=50,pad] of faceButtons){
  const b=hit(actions,label,x,y,size,size);b.dataset.key=key;
  if(pad){b.dataset.pad=pad;b.setAttribute("aria-controls",pad);b.setAttribute("aria-expanded","false")}
 }
 faceInputs.forEach((id,i)=>{
  const b=hit(bank,id,36+72*(i%5),37+74*Math.floor(i/5),52,52,360,222);
  b.dataset.input=id;
 });
 let opened=null,idle,fade;
 function close(){
  clearTimeout(idle);clearTimeout(fade);
  if(opened){opened.hidden=true;opened.classList.remove("fading");opened=null}
  actions.querySelector('[aria-expanded="true"]')?.setAttribute("aria-expanded","false");
 }
 function activity(){
  if(!opened)return;
  clearTimeout(idle);clearTimeout(fade);opened.classList.remove("fading");
  idle=setTimeout(()=>{
   opened.classList.add("fading");
   fade=setTimeout(close,160);
  },2000);
 }
 function show(b){
  if(b.disabled)return;
  const pad=$("#"+b.dataset.pad);
  if(opened!==pad){
   close();opened=pad;pad.hidden=false;b.setAttribute("aria-expanded","true");
   if(pad.id==="input-pad")pad.style.maxHeight="min(42vh, "+Math.max(80,Math.min(285,trigger.getBoundingClientRect().top-12))+"px)";
   const selected=pad.querySelector('[aria-checked="true"]');
   if(selected)pad.scrollTop=selected.offsetTop-pad.clientHeight/2;
  }
  activity();
 }
 trigger.onpointerenter=ev=>{if(ev.pointerType==="mouse")show(trigger)};
 actions.onclick=ev=>{
  const b=ev.target.closest("button");
  if(!b||b.disabled)return;
  if(b.dataset.pad){
   if(b!==trigger&&opened?.id===b.dataset.pad)close();
   else show(b);
   return;
  }
  const key=b.dataset.key;
  if(b.dataset.input||b.dataset.choice!==undefined){
   const select=$("#receiver-"+(b.dataset.kind||"input")),value=b.dataset.input||b.dataset.choice;
   if(!select.disabled&&Array.from(select.options).some(o=>o.value===value&&!o.disabled)){
    close();select.value=value;select.dispatchEvent(new Event("change"));
   }
  }else if(key==="power"){
   close();$(state.status.power==="on"?"#power-off":"#power-on").click();
  }else if(key==="dimmer"){
   close();pressRemote("dimmer");
  }else if(key){
   if(b.closest(".rz-pad"))activity();else close();
   $('[data-remote="'+key+'"]').click();
  }
 };
 for(const event of ["pointermove","pointerdown","wheel","keydown","focusin"]){
  actions.addEventListener(event,ev=>{
   if(opened&&(opened.contains(ev.target)||ev.target.closest('[data-pad="'+opened.id+'"]')))activity();
  });
 }
 const outside=ev=>{if(!stage.isConnected||!actions.contains(ev.target))close()};
 const escape=ev=>{if(ev.key==="Escape"&&opened){const b=actions.querySelector('[aria-expanded="true"]');close();b?.focus()}};
 document.addEventListener("pointerdown",outside);
 document.addEventListener("keydown",escape);
 function setView(zoom){
  close();
  stage.classList.toggle("zoom",zoom);front.classList.toggle("surface",!zoom);
  view.textContent=zoom?"Full Receiver":"Zoom display";
  $("#receiver-control-panel").hidden=$("#receiver-message").hidden=$(".stats").hidden=!zoom;
  if(zoom){$(".receiver-selectors").append(appearance,result)}
  else{stage.after(appearance,result)}
  drawDashboardReadout();
 }
 view.onclick=()=>setView(!stage.classList.contains("zoom"));
 drawReceiverFace($("#receiver-art"));
 setView(false);
 return {close,dispose(){
  close();document.removeEventListener("pointerdown",outside);document.removeEventListener("keydown",escape);
 }};
}

function updateReceiverFace(s,face){
 const actions=$("#panel-actions"),input=$("#receiver-input"),mode=$("#receiver-mode");
 const on=s.connected&&s.power==="on",off=s.connected&&s.power==="standby";
 $(".rz-receiver").dataset.mode=on&&s.pure_audio?"pure":"";
 const live=key=>document.querySelector('[data-remote="'+key+'"]');
 for(const b of actions.querySelectorAll("[data-key]")){
  const key=b.dataset.key;
  if(key==="power"){
   b.disabled=(!on&&!off)||$(on?"#power-off":"#power-on").disabled;
   b.title=on?"Standby":"Power On";
  }else if(key==="mode")b.disabled=mode.disabled;
  else if(key==="volume"||key==="dimmer"){
   b.disabled=live("volume-up").disabled;
   if(key==="dimmer"){
    const level=on&&dimmerLevels.find(([code])=>code==="dim"+s.dimmer);
    b.title=level?"Dimmer: "+level[1]:"Dimmer";
    b.setAttribute("aria-label",b.title);
   }
  }
  else b.disabled=live(key).disabled;
 }
 actions.querySelector('[data-key="mute"]').setAttribute("aria-pressed",String(s.muted===true));
 const inputs=new Map(Array.from(input.options,o=>[o.value,o.textContent]));
 for(const b of actions.querySelectorAll("[data-input]")){
  const id=b.dataset.input;
  b.disabled=!on||input.disabled||!inputs.has(id);
  if(inputs.has(id)){b.title=inputs.get(id);b.setAttribute("aria-label",b.title)}
  b.setAttribute("aria-pressed",String(on&&s.active===id));
 }
 $("#input-trigger").disabled=!on||input.disabled;
 for(const [kind,select,list] of [["input",input,$("#input-choices")],["mode",mode,$("#mode-pad")]]){
  const signature=select.innerHTML+(select.dataset.source||"");
  if(list.dataset.options!==signature){
   if(kind==="mode"&&list.dataset.source!==select.dataset.source&&!list.hidden)face.close();
   list.dataset.source=select.dataset.source||"";
   list.dataset.options=signature;
   list.replaceChildren(...Array.from(select.options).filter(o=>o.value&&!o.disabled).map(o=>{
    const b=document.createElement("button");
    b.type="button";b.className="choice";b.dataset.choice=o.value;b.dataset.kind=kind;
    b.textContent=o.textContent;b.setAttribute("role","radio");return b;
   }));
  }
  for(const b of list.children){
   b.disabled=select.disabled||!on;
   b.setAttribute("aria-checked",String(b.dataset.choice===select.value));
  }
 }
 if(!on)face.close();
}

function drawReceiverFace(canvas){
 const ctx=canvas.getContext("2d"),W=2024,H=832;
 canvas.width=W;canvas.height=H;
 const C=ctx,pi=Math.PI,tau=pi*2;
 const stops=(g,c)=>{c.forEach((v,i)=>g.addColorStop(i/(c.length-1),v));return g};
 const grad=(x,y,u,v,c)=>stops(C.createLinearGradient(x,y,u,v),c);
 const circ=(x,y,r,c)=>{C.fillStyle=c;C.beginPath();C.arc(x,y,r,0,tau);C.fill()};
 const rect=(x,y,w,h,c,r=0)=>{C.fillStyle=c;C.beginPath();C.roundRect(x,y,w,h,r);C.fill()};
 const line=(x,y,u,v,c,w=1)=>{C.strokeStyle=c;C.lineWidth=w;C.beginPath();C.moveTo(x,y);C.lineTo(u,v);C.stroke()};
 const text=(x,y,s,size=14,c="#bdc0c6",weight=600,align="center")=>{C.font=(weight>=600?"bold ":"")+size+"px Arial";C.textBaseline="middle";C.textAlign=align;C.fillStyle=c;s.split("|").forEach((a,i)=>C.fillText(a,x,y+i*size*1.03,size===12&&y===434?68:440))};
 const ring=(x,y,r,w,col)=>{C.strokeStyle=col;C.lineWidth=w;C.beginPath();C.arc(x,y,r,0,tau);C.stroke()};
 const bevel=(x,y,w,h,r,cc)=>{rect(x,y,w,h,grad(x,y,x,y+h,cc),r)};
 const metal=(x,y,r,angle=0)=>{
  const g=C.createConicGradient?.(angle,x,y) || C.createLinearGradient(x-r,y-r,x+r,y+r);
  const brushed=["#35383c","#26282d","#17191e","#292b31","#565960","#b2b5bd","#dadde2","#999da6","#43454b","#202126","#1b1c20","#26282b","#35383c"];
  brushed.concat(brushed.slice(1)).forEach((v,i)=>g.addColorStop(i/24,v));
  circ(x,y,r,g);ring(x,y,r-.9,1.5,"#a8a9ae3b");
  for(let i=2;i<r;i+=1.6)ring(x,y,i,.4,i%5<1?"#ffffff0b":"#06080c15");
 };
 const knob=(x,y,r,angle)=>{
  C.save();C.shadowColor="#000c";C.shadowBlur=r*.18;C.shadowOffsetX=0;C.shadowOffsetY=0;circ(x,y,r+8,"#08090c");C.restore();
  circ(x,y,r+6,grad(x,y-r,x,y+r,["#696c70","#212327","#212327","#696c70"]));
  circ(x,y,r+3,"#07090a");circ(x,y,r,grad(x-r,y-r,x+r,y+r,["#585c62","#17191d","#17191d","#585c62"]));
  metal(x,y,r*.91,angle);ring(x,y,r*.94,1,"#111215");ring(x,y,r+5,1,"#999a9c4a");
 };
 const button=(x,y,r=14)=>{
  circ(x,y,r+3,"#090a0c");circ(x,y,r+2,grad(x,y-r,x,y+r,["#55585d","#17191c","#55585d"]));
  circ(x,y,r,grad(x,y-r,x,y+r,["#131416","#36383d","#131416"]));
  const g=C.createRadialGradient(x,y,0,x,y,r*.9);stops(g,["#f5f7ff8a","#f5f7ff16","#ffffff00"]);circ(x,y,r,g);
  ring(x,y,r,1.2,"#090a0c");
 };
 let seed=365;const rand=()=>{seed=(seed*16807)%2147483647;return seed/2147483647};
 rect(0,0,W,H,"#08090c");rect(1,1,W-2,H-2,grad(0,0,W,112,["#26282c","#1f2024","#17191c","#222429","#303238"]),5);
 rect(0,0,W,H,grad(0,0,0,H,["#ffffff0d","#0000000a","#00000000","#00000018","#ffffff09"]));
 for(let i=0;i<3600;i++){let x=rand()*W;rect(x,rand()*H,rand()*450,rand()*.97,i%2?"#ffffff08":"#05060618")}
 line(1,1,W-1,1,"#61646c");line(0,H-2,W,H-2,"#505155");
 // The inset display and the hinged control bay.
 rect(468,119,1083,640,"#111214",6);
 rect(473,125,1074,632,grad(470,0,1540,0,["#090a0c","#1c1d20","#1b1c1e","#18191b","#08090b"]),5);
 rect(481,132,1058,260,grad(0,132,0,392,["#090a0c","#161719","#151518","#131416"]),4);
 rect(700,220,624,112,"#151619",4);circ(1441,277,42,"#1c1d20");
 text(524,353,"HYBRID|STANDBY",10,"#a2a2a5",600,"left");circ(509,356,3,"#5b5d62");
 line(479,394,1541,394,"#4b4c4e");line(480,395,1540,395,"#040405",3);
 rect(484,403,1050,322,grad(484,0,1534,0,["#131416","#1c1d20","#1e1f21","#191a1d","#121316"]));
 for(let x of [484,1493]){bevel(x,397,44,22,2,["#090a0d","#2e2f32","#1a1a1c"]);line(x+3,401,x+39,401,"#424244")}
 for(let y=711;y<727;y+=3){line(481,y,1537,y,"#060709",2);line(481,y+2,1537,y+2,"#303134")}
 rect(478,731,1066,23,grad(0,731,0,754,["#090a0b","#040506","#161719"]));
 bevel(470,754,1088,48,3,["#121315","#27282b","#1b1c20"]);line(474,756,1553,756,"#35373b");line(471,802,1558,802,"#494b4f");
 // Left controls and brushed mark.
 C.save();C.translate(135,56);C.scale(1.18,1);
 text(0,1,"ONKYO",29,"#07090b",900);text(0,-1,"ONKYO",29,"#c5c7cb",900);C.restore();
 text(137,120,"⏻ ON/STANDBY",15);knob(137,187,42,1.64);
 text(130,270,"PURE AUDIO",14);button(137,305,15);
 text(137,533,"LISTENING|MODE",14);text(325,539,"TONE",14);
 button(137,487,18);button(325,487,18);knob(137,650,52,.32);knob(325,650,52,.5);
 // Input selector cluster and volume.
 text(1925,35,"RZ",34,"#ced1d5",800);text(1925,56,"S E R I E S",11);
 text(1451,92,"Dynamic Audio|Amplification",12,"#b5b6ba",600,"left");
 C.save();C.translate(1428,97);C.strokeStyle="#b8bbc1";C.lineWidth=1.5;
 C.beginPath();C.moveTo(-14,8);C.lineTo(0,-13);C.lineTo(12,8);C.closePath();C.stroke();
 C.beginPath();C.ellipse(0,-2,17,6,-.63,0,tau);C.stroke();
 line(-10,6,6,-12,"#c6c9d0",1.1);C.restore();
 for(let [j,arr] of [["BD","GAME","CBL","STRM","PC"],["AUX","CD","TV","PHONO","TUN"],["NET","BT","2","3","OFF"]].entries()){
  arr.forEach((t,i)=>{let x=1631+i*72,y=146+j*74;button(x,y,15);text(x,y,t,11,"#f3f3f4",650)});
 }
 text(1847,261,"ZONE",12);line(1754,261,1822,261,"#bdc1c7",2);line(1872,261,1940,261,"#bdc1c7",2);
 knob(1775,564,165,.61);
 text(1957,785,"AV RECEIVER   TX-RZ50",17,"#b0b2b9",550,"right");
 // Bay controls.
 [[598,"SLEEP"],[672,"MUSIC|OPTIMIZER"],[746,"HDMI|OUT"],[821,"INFO"],[895,"SETUP"],[1127,"RETURN"],[1201,"DIMMER"],[1275,"MEMORY"],[1349,"TUNING|MODE"],[1423,"WHOLE HOUSE|MODE"]].forEach(([x,t])=>{button(x,478);text(x,t.includes("|")?434:448,t,12)});
 const arrow=(x,y,angle)=>{
  C.save();C.translate(x,y);C.rotate(angle);C.beginPath();C.moveTo(-4,4);C.lineTo(0,-4);C.lineTo(4,4);C.closePath();C.fillStyle="#c4c6c9";C.fill();C.restore();
 };
 text(948,423,"TUNING",13);arrow(988,423,0);arrow(1001,423,pi);
 text(1015,423,"/",13);text(1054,423,"PRESET",13);arrow(1094,423,-pi/2);arrow(1107,423,pi/2);
 const padX=1012,padY=520;
 knob(padX,padY,68,1.07);circ(padX,padY,31,"#070809");metal(padX,padY,27,1.1);
 for(const [dx,dy] of [[0,-1],[1,0],[0,1],[-1,0]]){
  const x=padX+dx*57,y=padY+dy*57;circ(x,y,3.5,"#121315");circ(x,y,2.6,"#b4b6b8");
 }
 button(padX,623,15);text(963,615,"QUICK|MENU",12);
 text(1312,514,"└── CLEAR ──┘",12);
 text(598,587,"PHONES",13);text(1331,578,"AUX INPUT|HDMI",13);text(1423,587,"SETUP MIC",13);
 for(let [x,y,r] of [[598,628,22],[1423,628,16]]){
  circ(x,y,r+3,"#090a0d");circ(x,y,r,grad(x-r,y-r,x+r,y+r,["#34373a","#c7c9cc","#53575b","#191a1f","#9a9c9f"]));
  circ(x,y,r*.78,"#101012");circ(x,y,r*.6,"#040406");ring(x,y,r*.72,1,"#67696a");
 }
 // HDMI Type A: straight upper edge, short vertical sides and tapered lower corners.
 const port=(x,y,w,h,edge,fill)=>{
  C.beginPath();C.moveTo(x+2,y);C.lineTo(x+w-2,y);C.quadraticCurveTo(x+w,y,x+w,y+2);
  C.lineTo(x+w,y+h*.53);C.lineTo(x+w-9,y+h);C.lineTo(x+9,y+h);
  C.lineTo(x,y+h*.53);C.lineTo(x,y+2);C.quadraticCurveTo(x,y,x+2,y);C.closePath();
  C.fillStyle=fill;C.fill();C.lineWidth=1;C.strokeStyle=edge;C.stroke();
 };
 port(1294,611,74,31,"#090a0b","#0b0c0d");
 port(1297,613,68,27,"#66696b",grad(0,613,0,640,["#92959a","#393b3e","#72757a","#393b3f","#a4a8ac"]));
 port(1300,616,62,21,"#111215","#060708");
 rect(1303,622,56,5,"#252629",1);line(1303,627,1359,627,"#4f5154");
 for(let i=0;i<10;i++){const x=1305+i*5.65;line(x,622,x,625,"#baac7e",1.25);if(i<9)line(x+2.825,626,x+2.825,628.5,"#ab9a6e",1.1)}

}

