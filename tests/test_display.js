const fs=require("fs"),vm=require("vm"),assert=require("node:assert/strict");
const context=vm.createContext({assert,URLSearchParams,window:{devicePixelRatio:2},location:{search:""},localStorage:new Map()});
context.localStorage.setItem=context.localStorage.set;
context.localStorage.getItem=context.localStorage.get;
for(const name of ["panel","vfd","display"])vm.runInContext(fs.readFileSync("web/"+name+".js","utf8"),context);
vm.runInContext(`
const auto=rz50Strip.find(([id])=>id==="AUTO STBY");
assert.equal(auto[1]+auto[3]/2,100+13.5*31);
assert.ok(auto[1]+auto[3]<rz50Strip.find(([id])=>id==="MUTING")[1]);
assert.equal(wirelessDefaults.mode,"mirror");
assert.equal(wirelessDefaults.font,"matrix");
assert.deepEqual(wirelessFonts,dashboardFonts);
assert.equal(wirelessDefaults.inactive_brightness,0);
const dimmerSettings={...wirelessDefaults,dimmer_integration:true};
assert.equal(wirelessOpacity({wireless:wirelessDefaults,dimmer:"02"}),1);
assert.equal(wirelessOpacity({wireless:dimmerSettings}),1);
assert.equal(wirelessOpacity({wireless:dimmerSettings,dimmer:"00"}),1);
assert.equal(wirelessOpacity({wireless:dimmerSettings,dimmer:"01"}),0.5);
assert.equal(wirelessOpacity({wireless:dimmerSettings,dimmer:"02"}),0);
assert.equal(wirelessOpacity({wireless:{...dimmerSettings,dim00:15},dimmer:"00"}),0.85);
assert.equal(wirelessOpacity({wireless:{...dimmerSettings,dim02:0},dimmer:"02"}),1);
assert.equal(Object.keys(dashboardFonts).length,5);
assert.equal(wirelessDefaults.wrap,true);
for(const portrait of [false,true]){
 const label="Dolby Atmos / Dolby TrueHD";
 assert.equal(vfdRows(label,"-32.0",portrait,false).join("|"),label+"  -32.0");
 assert.ok(vfdRows(label,"-32.0",portrait,true).length>1);
 assert.equal(vfdRows(label,"-32.0",portrait,true).join(" "),label+" -32.0");
 assert.equal(vfdRows("DTS-HD Master Audio -32.0","",portrait,false).length,1);
}
const status={display:"DVD  -32.0",listening:"Dolby Surround",codec:"DTS-HD Master Audio"};
assert.equal(wirelessText(status,"mirror"),"DVD  -32.0");
const pair=String.fromCharCode(18,19);
const info={connected:true,power:"on",active:"10",display:pair+" Atmos",native_display:"    "+pair+" Atmos  ",mirror_message:true};
assert.equal(wirelessText(info,"mirror"),info.native_display);
const html=panelMarkup(info);
assert.ok(html.includes('data-cells="'+encodeURIComponent(info.native_display)+'"'));
assert.ok(html.includes(">    Dolby Atmos  </pre>"));
assert.ok(!html.includes(pair));
assert.equal(wirelessText({...info,native_display:"",display:"DD DSurr"},"mirror"),"DD DSurr");
assert.equal(readoutUnit("DVD -32.0   ","-32.0"),"dB");
for(const line of [info.native_display,pair+"Atmos/TrueHD",pair+" DD      5.1","    "+pair+" DSur   "," Game-Action  "]){
 const snapshot={...info,native_display:line,display:line.trim()};
 const opts={mode:"mirror",hide_volume:true};
 for(const overlay of [false,true])assert.equal(wirelessReadout(snapshot,opts,overlay).join("|"),line+"|");
 for(const font of Object.keys(wirelessFonts)){
  const marks=[],letters=[];
  const ctx={scale(){},beginPath(){},arc(x,y,r){this.fillRect(x-r,y-r,r*2,r*2)},fill(){},fillRect(...rect){if(marks.length<44&&line.includes(pair))marks.push(rect)},
   fillText(c,x){letters.push([c,x])}};
  drawVfd({clientWidth:83,clientHeight:200,getContext:()=>ctx},line,"",true,{font,native:true,wrap:true});
  assert.equal(marks.length,line.includes(pair)?44:0);
  if(marks.length){
   assert.ok(marks[0][2]<1);
   const advance=83*31/439;
   const dot=font==="block" ? .93 : font==="round" ? .85 : .88;
   const expected=(line.indexOf(pair)+(1.5-dot/2)/7+3*46/8/31*Math.tan(7*Math.PI/180))*advance;
   assert.ok(Math.abs(marks[0][0]-expected)<.01);
  }
  if(font==="mono"||font==="sans"){
   assert.equal(letters.map(v=>v[0]).join(""),line.replace(pair,"").replaceAll(" ",""));
   if(line.startsWith(pair+"Atmos"))assert.ok(Math.abs(letters[0][1]-2.5*83*31/439)<.01);
   if(line.startsWith(pair+" DD"))assert.ok(Math.abs(letters[0][1]-3.5*83*31/439)<.01);
  }
 }
}
assert.equal(wirelessText({...info,native_display:"",display:"DD Atmos",mirror_message:false},"mirror"),"DD Atmos");
const unicode={...info,native_display:"",display:"← ↑ ↓ →",panel_indicators:["CURSOR_LEFT","CURSOR_UP","CURSOR_DOWN","CURSOR_RIGHT"]};
assert.equal(wirelessText(unicode,"mirror"),unicode.display);
for(const id of unicode.panel_indicators)assert.ok(panelMarkup(unicode).includes('data-indicator="'+id+'"'));
assert.equal(wirelessText(status,"codec"),"DTS-HD Master Audio");
assert.equal(wirelessText(status,"listening"),pair+" Surround");
assert.equal(wirelessText({display:"DVD"},"codec"),"DVD");
for(const mode of ["codec","listening"]){
 for(const display of ["Volume -32.0","Setup","Muting","Stereo"]){
  assert.equal(wirelessText({...status,display,mirror_message:true},mode),display);
 }
 assert.equal(wirelessText({...status,mirror_message:false},mode),mode==="listening"?pair+" Surround":status[mode]);
}
const input={display:"Volume   -32.0",native_display:"Volume   -32.0",info:"DTS-HD     7.1",codec:"DTS-HD",listening:"DTS Neural:X",volume_db:"-32.0",fallback:"BD/DVD -32.0"};
for(const hide_volume of [true,false]){
 for(const overlay of [true,false]){
  const expected=hide_volume&&overlay?["Volume","-32.0"]:["DTS-HD     7.1",hide_volume?"":"-32.0"];
  assert.deepEqual(wirelessReadout(input,{mode:"info",hide_volume},overlay),expected);
  assert.deepEqual(wirelessReadout(input,{mode:"mirror",hide_volume},overlay),[input.native_display,""]);
 }
}
const factory={...input,codec:"PCM",listening:"Dolby Surround",labels:{codec:"PCM",listening:pair+" DSur"}};
assert.equal(wirelessText(factory,"listening"),pair+" DSur");
assert.equal(wirelessText(factory,"codec"),"PCM");
assert.equal(wirelessText({...factory,labels:{listening:"My Mix"}},"listening"),"My Mix");
const notice={...factory,display:"Dolby Surround",native_display:"",mirror_message:true,mode_notice:true};
assert.deepEqual(wirelessReadout(notice,{mode:"info",hide_volume:true},false),[pair+" DSur",""]);
for(const mode of ["listening","codec","info","mirror"]){
 const stopped={display:"",volume_db:"-32.0",fallback:"BD/DVD -32.0"};
 assert.deepEqual(wirelessReadout(stopped,{mode,hide_volume:true},false),["BD/DVD -32.0",""]);
}
assert.equal(wirelessText({codec:"Dolby Atmos / Dolby TrueHD"},"codec"),pair+" Atmos / "+pair+" TrueHD");
assert.equal(wirelessText({display:"Dolby Atmos"},"mirror"),"Dolby Atmos");
let reloads=0;
const saved=new Map();
const session={getItem:k=>saved.get(k),setItem:(k,v)=>saved.set(k,v),removeItem:k=>saved.delete(k)};
const versionCheck=displayVersionGuard("1",()=>reloads++,session);
assert.equal(versionCheck("1"),true);
assert.equal(versionCheck("2"),false);
assert.equal(versionCheck("2"),false);
assert.equal(reloads,1);
assert.equal(displayVersionGuard("1",()=>reloads++,session)("2"),true);
assert.equal(displayVersionGuard("2",()=>reloads++,session)("2"),true);
assert.equal(reloads,1);
assert.equal(readoutUnit("Atmos-32.0"),"dB");
assert.equal(readoutUnit("Volume -32.0 dB"),"");
assert.equal(readoutUnit("Setup", "-32.0"),"");
assert.equal(readoutUnit("Min","Min"),"");
assert.equal(vfdRows("Atmos -32.0","",false).join(" "),"Atmos -32.0");
assert.equal(vfdRows("DTS-HD Master Audio","-32.0",true).join(" "),"DTS-HD Master Audio -32.0");
assert.equal(vfdRows("Dolby Digital Plus","-32.0",false).join(" "),"Dolby Digital Plus -32.0");
for(let i=32;i<127;i++)assert.match(vfdFont[String.fromCharCode(i)],/^[a-f0-9]{10}$/);
for(const [w,h] of [[168,180],[360,220],[360,120],[1400,210]]){
 const ctx={scale(){},beginPath(){},arc(){},fill(){},fillRect(x,y,width,height){
  assert(x>=0&&y>=0&&x+width<=w+0.01&&y+height<=h+0.01);
  this.count++;
 },count:0,measureText(s){return {width:s.length*60}},fillText(text,x,y,limit){
  if(text==="dB"){
   assert(x>0&&x+limit<=w+.01&&y>0&&y<h);
   this.units++;
  }
 },units:0};
 const canvas={clientWidth:w,clientHeight:h,getContext(){return ctx}};
 for(const label of ["Atmos -32.0","Dolby Digital Plus","DTS-HD High Resolution","DTS Neural:X + THX Cinema","All Channel Stereo"]){
  const before=ctx.count;
  drawVfd(canvas,label,"-32.0",w<h);
  assert(ctx.count>before);
  for(const font of Object.keys(wirelessFonts))for(const wrap of [true,false]){
   const start=ctx.units;
   drawVfd(canvas,label,"-32.0",w<h,{font,wrap,unit:"dB",receiverStyle:true});
   assert.equal(ctx.units,start+1);
  }
 }
}
const pixels=Array.from({length:7},()=>Array(12).fill("0"));
dolbyPixels((x,y)=>pixels[y][x]="1");
assert.deepEqual(pixels.map(row=>row.join("")),["111110011111","100110011001","100010010001","100010010001","100010010001","100110011001","111110011111"]);
assert.match(dolbyMark,/<path fill-rule="evenodd"/);
assert.ok(!dolbyMark.includes("<rect"));
const fixedCells=(text,unit="")=>{
 const dots=[],suffix=[];
 const ctx={scale(){},fillRect(...r){dots.push(r)},fillText(...r){suffix.push(r)}};
 drawVfd({clientWidth:439,clientHeight:46,getContext:()=>ctx},text,"",false,
          {fixed:true,receiverStyle:true,native:true,unit});
 return {dots,suffix};
};
const padded=fixedCells("    "+pair+" DSur   ").dots;
const first=fixedCells(pair+" DD+     5.1").dots;
assert.equal(padded[0][0]-first[0][0],4*31);
assert.ok(Math.abs(first[22][0]-first[0][0]-31)<1e-8);
const volume=fixedCells("Volume   -32.0","dB");
assert.deepEqual(volume.dots,fixedCells("Volume   -32.0").dots);
assert.equal(volume.suffix[0][0],"dB");
assert.ok(volume.suffix[0][1]>Math.max(...volume.dots.map(([x,y,w])=>x+w)));
assert.deepEqual(fixedCells("D").dots,fixedCells("      D       ").dots);
for(const font of ["matrix","round"]){
 const points=[];
 const ctx={scale(){},beginPath(){},fill(){},arc(x,y,r){this.fillRect(x-r,y-r,r*2,r*2)},fillRect(...r){points.push(r)}};
 drawVfd({clientWidth:80,clientHeight:100,getContext:()=>ctx},"0","",false,{font,receiverStyle:true,text_color:"#123abc"});
 assert.equal(ctx.fillStyle,"#123abc");
 assert.equal(points.length,16);
 assert.ok(points[0][0]>points[4][0]&&(font==="round"?points[0][2]===points[0][3]:points[0][2]<points[0][3]));
}
// Lit pixels and dim pixels must share the same 14-cell geometry.
const grid=(line,font="matrix",brightness=60,show=true)=>{
 const dots=[],labels=[],ink=[];
 const ctx={scale(){},save(){},restore(){},translate(){},transform(...r){ink.push(r)},beginPath(){},clip(){},arc(x,y,r){this.fillRect(x-r,y-r,r*2,r*2)},fill(){},
  rect(...r){labels.push(r)},fillText(...r){ink.push(r)},measureText(){return {width:50}},
  fillRect(...r){dots.push([this.globalAlpha,...r])}};
 drawVfd({clientWidth:439,clientHeight:46,getContext:()=>ctx},line,"",false,
  {font,show_empty:show,inactive_brightness:brightness,receiverStyle:true,fixed:true,unit:line.startsWith("Volume")?"dB":""});
 return {dots:dots.filter(p=>p[0]===1||show),labels,ink};
};
for(const font of Object.keys(wirelessFonts)){
 const empty=grid("",font).dots;
 assert.equal(empty.length,14*5*7);
 assert.ok(empty.every(([alpha,x,y,w,h])=>alpha===.2&&x>=0&&x+w<=434&&y>=0&&y+h<=46));
 for(const line of ["Volume   -32.0","Stereo",pair+" Atmos",pair+" DSur","Game-RPG","DTS Neural:X","Playing"]){
  const {dots,labels,ink}=grid(line,font);
  const lit={dots:dots.filter(p=>p[0]===1),labels,ink};
  assert.deepEqual(grid(line,font,60,false),lit);
  assert.deepEqual(grid(line,font,0),lit);
  if(font==="matrix")assert.ok(lit.dots.every(p=>Math.abs(p[3]-.88*31/7)<1e-8));
  assert.equal(dots.length+labels.length*35,490);
  const positions=new Set(empty.map(p=>p.slice(1).join(",")));
  assert.ok(dots.every(p=>positions.has(p.slice(1).join(","))));
  assert.ok(labels.every(([x,y,w,h])=>x===0&&y===0&&Math.abs(w-5*31/7)<1e-8&&Math.abs(h-7*46/8)<1e-8));
 }
 assert.equal(grid("",font,0).dots.length,0);
 assert.equal(grid(pair,font,0).dots.length,44);
}
assert.equal(grid("j","matrix",0).dots.length,8);
const pure={...status,power:"on",pure_audio:true,display:"Pure Audio"};
assert.equal(wirelessReadout(pure,{mode:"codec"},true)[0],"Pure Audio");
assert(!panelMarkup({...pure,blackout:true}).includes("<pre"));
let pureView;
const pureController=displayController(view=>pureView=view,()=>{},()=>{});
pureController({...pure,blackout:true});assert.equal(pureView,"black");
pureController(pure);assert.equal(pureView,"panel");
let events=[],pending=null;
const controller=displayController((view,s)=>events.push([view,s.display]),(callback,ms)=>{
 assert.equal(ms,2000);pending=callback;return 1;
},()=>{pending=null});
const send=(power,wakeup,display)=>controller({power,wakeup,display});
send("on",0,"TV");assert.equal(events.at(-1)[0],"panel");
controller({power:"on",wakeup:0,wireless:{inactive_brightness:100}});assert.equal(events.at(-1)[0],"panel");
send("standby",0);assert.equal(events.at(-1)[0],"splash");
const shutdown=pending;
send("standby",0);assert.equal(pending,shutdown);
shutdown();assert.equal(events.at(-1)[0],"black");
send("on",1,"old");assert.equal(events.at(-1)[0],"splash");
send("on",1,"new");assert.equal(events.at(-1)[0],"splash");
pending();assert.equal(events.at(-1)[1],"new");
send("on",1,"repeat");assert.equal(events.at(-1)[0],"panel");
send("unknown",1);assert.equal(events.at(-1)[0],"black");
send("on",1,"reconnect");assert.equal(events.at(-1)[0],"panel");
send("on",2,"new boot");assert.equal(events.at(-1)[0],"splash");
send("standby",2);assert.equal(events.at(-1)[0],"splash");assert.ok(pending);
send("on",3,"startup");assert.equal(events.at(-1)[0],"splash");
send("unknown",3);assert.equal(events.at(-1)[0],"black");assert.equal(pending,null);
send("standby",3);assert.equal(events.at(-1)[0],"black");assert.equal(pending,null);
{
 const s={display:"DVD -32.0",volume_db:"-31.5",listening:"Dolby Surround",codec:"Dolby Atmos",wireless:{mode:"codec",hide_volume:true},volume_ms:3000};
 let task,shown;
 const render=volumeOverlay((view,state,overlay)=>{shown=wirelessReadout(state,state.wireless,overlay).join("|")},(fn,ms)=>{task=fn;return ms},()=>{task=null});
 render("panel",s);assert.equal(shown,"DVD|-31.5");
 render("panel",{...s,display:"Volume -31.5",volume_input:"DVD",mirror_message:true,volume_ms:1400});
 assert.equal(shown,"DVD|-31.5");task();assert.equal(shown,pair+" Atmos|");
 assert.equal(wirelessReadout(s,{mode:"listening",hide_volume:true},false).join("|"),pair+" Surround|");
 assert.equal(wirelessReadout({...s,display:"Setup",mirror_message:true},s.wireless,true).join("|"),"Setup|");
 assert.equal(wirelessReadout(s,{mode:"mirror",hide_volume:true},false).join("|"),"DVD -32.0|");
 render("panel",{...s,wireless:{mode:"mirror",hide_volume:true}});
 assert.equal(task,null);assert.equal(shown,"DVD -32.0|");
 render("panel",{...input,wireless:{mode:"info",hide_volume:true},volume_input:"BD/DVD",volume_ms:3000});
 assert.equal(shown,"BD/DVD|-32.0");task();assert.equal(shown,"DTS-HD     7.1|");
 render("panel",s);render("black",s);assert.equal(task,null);
}
`,context);
console.log("PASS: wireless modes, VFD fit, standby, startup and reconnect");
