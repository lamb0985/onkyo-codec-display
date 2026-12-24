const displayText=v=>String(v??"").replaceAll("\x12\x13","DD").replace(/[\x12\x13]/g,"?");
const escapeHTML=v=>displayText(v).replace(/[&<>"']/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
const e=escapeHTML;
function panelMarkup(s){
 const active=new Set(s.connected&&s.power==="on"?(s.panel_indicators||[]):[]);
 const lamp=(id,label=id)=>'<span class="lamp'+(active.has(id)?' lit':'')+(id==="MUTING"&&active.has(id)?' blink':'')+'" aria-label="'+e(label+(active.has(id)?' active':' not confirmed active'))+'">'+e(label)+'</span>';
 return '<div class="display"><div class="speaker-lamps">'+[["HL","AB","HR"],["FL","C","FR"],["SL","SW","SR"],["SBL","","SBR"]].flat().map(id=>id?lamp(id):'<span></span>').join("")+'</div><div class="display-center"><div class="signal-lamps">'+["Z2","Z3","NET","USB","HDMI","DIGITAL"].map(id=>lamp(id)).join("")+'</div><div class="signal-lamps">'+[["DOLBY","Dolby"],["DTS","DTS"],["DSD","DSD"],["PCM","PCM"],["SURR","Surr"],["NEURAL:X","Neural:X"],["THX","THX"]].map(([id,label])=>lamp(id,label)).join("")+'</div><pre>'+e(s.connected&&s.power!=="standby"?(s.display||"—"):"—")+'</pre></div><div class="status-lamps">'+["RDS","TUNED","FM ST","SLEEP","AUTO STBY","MUTING"].map(id=>lamp(id)).join("")+'</div></div>';
}

// Each browser chooses its own output without changing the receiver or the mappings.
const wirelessModes=["mirror","listening","codec"];
function wirelessMode(){
 const query=new URLSearchParams(location.search).get("mode");
 if(wirelessModes.includes(query))return query;
 try{
  const saved=localStorage.getItem("ocd-wireless-mode");
  if(wirelessModes.includes(saved))return saved;
 }catch{}
 return "mirror";
}
function saveWirelessMode(mode){
 if(!wirelessModes.includes(mode))return;
 try{localStorage.setItem("ocd-wireless-mode",mode)}catch{}
}
const wirelessFonts={matrix:"Dot matrix",round:"Round dots",block:"Block pixel",mono:"Studio mono",sans:"Clean sans"};
function wirelessAppearance(){
 const query=new URLSearchParams(location.search);
 const read=key=>{
  if(query.has(key))return query.get(key);
  try{return localStorage.getItem("ocd-wireless-"+key)}catch{return null}
 };
 const font=read("font");
 return {font:Object.prototype.hasOwnProperty.call(wirelessFonts,font)?font:"matrix",wrap:read("wrap")!=="0"};
}
function saveWirelessAppearance({font,wrap}){
 if(!Object.prototype.hasOwnProperty.call(wirelessFonts,font))return;
 try{
  localStorage.setItem("ocd-wireless-font",font);
  localStorage.setItem("ocd-wireless-wrap",wrap?"1":"0");
 }catch{}
}
function wirelessText(status,mode){
 if(mode==="mirror")return displayText(status.display||"—");
 return displayText(status[mode]||"—");
}
