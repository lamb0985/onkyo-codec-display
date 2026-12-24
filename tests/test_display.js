const fs=require("fs"),vm=require("vm"),assert=require("node:assert/strict");
const context=vm.createContext({assert,URLSearchParams,window:{devicePixelRatio:2},location:{search:""},localStorage:new Map()});
context.localStorage.setItem=context.localStorage.set;
context.localStorage.getItem=context.localStorage.get;
for(const name of ["panel","vfd","display"])vm.runInContext(fs.readFileSync("web/"+name+".js","utf8"),context);
vm.runInContext(`
assert.equal(wirelessMode(),"mirror");
assert.equal(wirelessAppearance().font,"matrix");
assert.equal(wirelessAppearance().wrap,true);
saveWirelessAppearance({font:"sans",wrap:false});
assert.equal(wirelessAppearance().font,"sans");
assert.equal(wirelessAppearance().wrap,false);
location.search="?font=round&wrap=1";
assert.equal(wirelessAppearance().font,"round");
assert.equal(wirelessAppearance().wrap,true);
location.search="?font=constructor&wrap=0";
assert.equal(wirelessAppearance().font,"matrix");
location.search="";
for(const portrait of [false,true]){
 const label="Dolby Atmos / Dolby TrueHD";
 assert.equal(vfdRows(label,"-32.0",portrait,false).join("|"),label+"  -32.0");
 assert.ok(vfdRows(label,"-32.0",portrait,true).length>1);
 assert.equal(vfdRows(label,"-32.0",portrait,true).join(" "),label+" -32.0");
 assert.equal(vfdRows("DTS-HD Master Audio -32.0","",portrait,false).length,1);
}
saveWirelessMode("codec");
assert.equal(wirelessMode(),"codec");
location.search="?mode=listening";
assert.equal(wirelessMode(),"listening");
location.search="?mode=other";
assert.equal(wirelessMode(),"codec");
const status={display:"DVD  -32.0",listening:"Dolby Surround",codec:"DTS-HD Master Audio"};
assert.equal(wirelessText(status,"mirror"),"DVD  -32.0");
assert.equal(wirelessText(status,"codec"),"DTS-HD Master Audio");
assert.equal(wirelessText(status,"listening"),"Dolby Surround");
assert.equal(wirelessText({display:"DVD"},"codec"),"DVD");
for(const mode of ["codec","listening"]){
 for(const display of ["Volume -32.0","Setup","Muting","Stereo"]){
  assert.equal(wirelessText({...status,display,mirror_message:true},mode),display);
 }
 assert.equal(wirelessText({...status,mirror_message:false},mode),status[mode]);
}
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
   drawVfd(canvas,label,"-32.0",w<h,{font,wrap,unit:"dB"});
   assert.equal(ctx.units,start+1);
  }
 }
}
let events=[],pending=null;
const controller=displayController((view,s)=>events.push([view,s.display]),(callback,ms)=>{
 assert.equal(ms,2000);pending=callback;return 1;
},()=>{pending=null});
const send=(power,wakeup,display)=>controller({power,wakeup,display});
send("on",0,"TV");assert.equal(events.at(-1)[0],"panel");
send("standby",0);assert.equal(events.at(-1)[0],"black");
send("on",1,"old");assert.equal(events.at(-1)[0],"splash");
send("on",1,"new");assert.equal(events.at(-1)[0],"splash");
pending();assert.equal(events.at(-1)[1],"new");
send("on",1,"repeat");assert.equal(events.at(-1)[0],"panel");
send("unknown",1);assert.equal(events.at(-1)[0],"black");
send("on",1,"reconnect");assert.equal(events.at(-1)[0],"panel");
send("on",2,"new boot");assert.equal(events.at(-1)[0],"splash");
send("standby",2);assert.equal(events.at(-1)[0],"black");assert.equal(pending,null);
send("on",3,"startup");assert.equal(events.at(-1)[0],"splash");
send("unknown",3);assert.equal(events.at(-1)[0],"black");assert.equal(pending,null);
`,context);
console.log("PASS: wireless modes, VFD fit, standby, startup and reconnect");
