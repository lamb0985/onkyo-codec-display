const displayText=v=>String(v??"").replaceAll("\x12\x13","DD").replace(/[\x12\x13]/g,"?");
// Native FLD is a cell sequence, not a canonical mode name. Only legacy
// input-name fields use displayText's printable DD substitution.
const dolbyPair="\x12\x13";
function panelText(status){
 const value=status.native_display||status.display||"—";
 return value.includes(dolbyPair)?value:displayText(value);
}
const escapeHTML=v=>displayText(v).replace(/[&<>"']/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
const e=escapeHTML;

// Positions in the TX-RZ50 display diagram, relative to its 579 × 68 indicator strip.
const rz50Strip=[
 ["HEADPHONES",15,58,15,11,"Headphones"],["Z2",33,58,20,11],["Z3",55,58,20,11],
 ["BLUETOOTH",75,58,8,11,"Bluetooth"],["WIFI",83,58,14,11,"Wi-Fi"],
 ["NET",97,58,18,11],["USB",115,58,19,11],["HDMI",134,58,22,11],["DIGITAL",156,58,32,11],
 ["DOLBY",197,58,13,11,"Dolby"],["DTS",211,58,19,11],
 ["DSD",249,58,18,11],["PCM",267,58,20,11],
 ["SURR",287,58,30,11,"Dolby Surround"],["NEURAL:X",318,58,55,11,"DTS Neural:X"],
 ["THX",373,58,23,11],["RDS",396,58,20,11],["TUNED",417,58,29,11],
 ["FM ST",446,58,24,11],["SLEEP",470,58,27,11],["AUTO STBY",496,58,45,11],
 ["MUTING",551,58,23,11,"MUTE"]
];
const rz50Speakers=[
 ["HL",13,71,20,12],["AB",36,72,14,9],["HR",53,71,20,12],
 ["FL",13,84,20,12],["C",34,84,19,12],["FR",53,84,20,12],
 ["SL",13,97,20,12],["SW",34,97,19,12],["SR",53,97,20,12],
 ["SBL",13,110,20,13],["SBR",53,110,20,13]
];
const rz50Cursors=[
 ["CURSOR_LEFT",81,87,15,28,"Left cursor"],["CURSOR_RIGHT",539,87,15,28,"Right cursor"],
 ["CURSOR_UP",552,81,21,18,"Up cursor"],["CURSOR_DOWN",552,103,21,18,"Down cursor"]
];
// RZ50 panel artwork in the diagram's coordinate system. No raster enlargement.
// Native FLD 12 13: two 5×7 cells, with only the inner corner pixels lit.
const dolbyCells=["7f4141637f","7f6341417f"];
function dolbyPixels(draw){
 dolbyCells.forEach((cell,i)=>{
  for(let x=0;x<5;x++){
   const bits=parseInt(cell.slice(x*2,x*2+2),16);
   for(let y=0;y<7;y++)if(bits&(1<<y))draw(i*7+x,y);
  }
 });
}
// The status lamps are solid double-D marks. Only the FLD uses the pixel pair.
const dolbyMark='<path fill-rule="evenodd" d="M.4 1.3H12.6V9.7H.4Z M2 2.8V8.2C6.6 8.2 6.6 2.8 2 2.8Z M11 2.8V8.2C6.4 8.2 6.4 2.8 11 2.8Z"/>';
const dtsMark='<path fill-rule="evenodd" d="M4.55 1.45Q4.55 .65 5.35 .65h2.25v2.92h1.48V2.26l3.18-1.25v2.56h1.11v.76h-1.11v2.35q0 1.05 1.1 1.05h1.24c1.5 0 .35-1.15-.26-1.8-1.13-1.22-.35-2.36 1.13-2.36h3.67v.78h-.82c-1.63 0-.08 1.28.48 1.88 1.15 1.21.21 2.4-.89 2.4h-6.24q-2.59 0-2.59-2.28V4.33H7.6v3.4q0 .9-.9.9H3.98C-1.02 8.63-.94 3.57 3.98 3.57h.57z M4.55 4.34c-2.25 0-2.25 3.43-.34 3.43q.34 0 .34-.33z"/>';
const rz50Icons={
 HEADPHONES:'<path fill="none" stroke="currentColor" stroke-width="1.15" d="M1.8 8.9V6.6a5.7 5.7 0 0 1 11.4 0v2.3"/><rect x="1" y="6.4" width="2.1" height="3.9" rx=".65"/><rect x="11.9" y="6.4" width="2.1" height="3.9" rx=".65"/>',
 BLUETOOTH:'<path fill="none" stroke="currentColor" stroke-width="1" stroke-linecap="round" stroke-linejoin="round" d="M1.2 2.9L6 7.4 3.9 9.8V1.2L6 3.6 1.2 8.1"/>',
 WIFI:'<path fill="none" stroke="currentColor" stroke-width="1.45" stroke-linecap="round" d="M1.5 4.1Q7-.9 12.5 4.1M3.6 6.1Q7 3 10.4 6.1"/><circle cx="7" cy="8" r="1.17"/>',
 DOLBY:dolbyMark,DTS:dtsMark,
 THX:'<path d="M.6 1.2h19.7v.9H.6zM.6 8.9h19.7v.9H.6zM1 3h6v1.1H4.9v4H3.1v-4H1zM7.6 3h1.8v2h2.3V3h1.8v5.1h-1.8v-2H9.4v2H7.6zM14 3h2.05l1.3 1.7L18.7 3h2l-2.34 2.57 2.37 2.53h-2.1l-1.28-1.55-1.3 1.55H14l2.32-2.53z"/>'
};
function rz50Artwork(id,w,h,label){
 const word=(value,x,width,size=7.7)=>'<text x="'+x+'" y="'+(h/2+size*.35)+'" font-size="'+size+'" textLength="'+width+'" lengthAdjust="spacingAndGlyphs">'+value+'</text>';
 let face=rz50Icons[id];
 if(id==="SURR")face=dolbyMark+word("Surr",21,14,7.4);
 if(id==="NEURAL:X")face=dtsMark+word("Neural:X",37.5,33,7.4);
 if(id.startsWith("CURSOR_")){
  const vertical=id==="CURSOR_UP"||id==="CURSOR_DOWN";
  const pattern=vertical?["00100","01110","11111"]:["001","011","111","011","001"];
  const reverse=id==="CURSOR_DOWN"||id==="CURSOR_RIGHT";
  face=(reverse?pattern.slice().reverse():pattern).map((row,j)=>[...row].map((dot,i)=>{
   if(dot==="0")return "";
   const col=id==="CURSOR_RIGHT"?2-i:i;
   const x=(vertical ? .25 : .9)+col*4+(pattern.length-1-j)*.55;
   return '<rect x="'+x+'" y="'+(1+j*5.45)+'" width="3.05" height="4.35"/>';
  }).join("")).join("");
 }
 if(!face){
  const boxed=rz50Speakers.some(([key])=>key===id)&&id!=="AB";
  const inverse=id==="Z2"||id==="Z3"||id==="RDS";
  const border='<rect x=".8" y=".8" width="'+(w-1.6)+'" height="'+(h-1.6)+'" rx="1.1" fill="none" stroke="currentColor" stroke-width="1.05"/>';
  const text=word(label,w/2,boxed||inverse?Math.min(w-4,label.length*5.2):w-1.6,boxed?7.2:7.65);
  face=(boxed?border:"")+(inverse?'<rect x=".8" y="1" width="'+(w-1.6)+'" height="9"/><g class="knockout">'+text+'</g>':text);
 }
 return '<svg aria-hidden="true" viewBox="0 0 '+w+' '+h+'" fill="currentColor" text-anchor="middle">'+face+'</svg>';
}
function readoutUnit(text,level){
 text=text.trimEnd();
 // Signed FLD levels can run directly against a nine-byte input name.
 if(/\d\s*dB$/i.test(text))return "";
 if(level!=="Min" && level!=null && level!=="" && Number.isFinite(Number(level)) && text.endsWith(String(level)))return "dB";
 return /[+\-−]\d{1,2}\.\d$/.test(text)?"dB":"";
}
function panelMarkup(s,{dashboard=false,brightness=dashboard?100:s.wireless?.inactive_brightness}={}){
 if(s.blackout)return '<div class="display rz50 blackout"></div>';
 const online=s.connected&&s.power==="on";
 const active=new Set(online?(s.panel_indicators||[]):[]);
 brightness=Math.max(0,Math.min(100,Number(brightness)||0));
 const showInactive=brightness>0;
 const net=showInactive||rz50Cursors.some(([id])=>active.has(id));
 const lamp=([id,x,y,w,h,label=id])=>{
  const lit=active.has(id);
  if(!lit&&!showInactive)return "";
  const blink=lit&&(id==="MUTING"||s.panel_blink?.includes(id));
  const top=y-58;
  const rect="left:"+100*x/579+"%;top:"+100*top/68+"%;width:"+100*w/579+"%;height:"+100*h/68+"%;";
  return '<span class="indicator" style="'+rect+'"><span class="lamp'+(lit?' lit':'')+(blink?' blink':'')+
    '" aria-label="'+e((id==="MUTING"?"MUTING":label)+(lit?' active':' inactive'))+
    '" role="img" data-indicator="'+id+'">'+rz50Artwork(id,w,h,label)+'</span></span>';
 };
 const speakers=rz50Speakers.map(slot=>{
  if(slot[0]!=="AB")return lamp(slot);
  if(!active.has("AB"))return lamp(["A",36,72,7,9])+lamp(["B",43,72,7,9]);
  return lamp(slot);
 }).join("");
 const onlineText=s.connected&&s.power!=="standby";
 const empty=(dashboard&&!onlineText)||(!s.native_display&&
  (s.display===""||s.display==="—"||(dashboard&&!s.display)));
 const text=empty?"":onlineText?panelText(s):"—";
 const native=onlineText&&(!!s.native_display||text.includes(dolbyPair));
 // Keep control bytes out of HTML and provide readable fallback text.
 const cells=native?' data-cells="'+e(encodeURIComponent(text))+'"':"";
 const fallback=text.replaceAll(dolbyPair,"Dolby");
 const dim=brightness?' style="--inactive-opacity:'+brightness/300+'"':"";
 return '<div class="display rz50"'+dim+'><div class="rz50-face"><div class="signal-lamps">'+rz50Strip.map(lamp).join("")+'</div>'+
  '<div class="speaker-lamps">'+speakers+'</div>'+(net?'<div class="net-cursors">'+rz50Cursors.map(lamp).join("")+'</div>':'')+
  '</div><div class="display-center"><pre data-unit="'+readoutUnit(text,s.volume_db)+'"'+cells+'>'+e(fallback)+'</pre></div></div>';
}
// The server owns wireless settings; opening a display never writes preferences.
const dashboardFonts={matrix:"Dot matrix",round:"Onkyo matrix",block:"Block pixel",mono:"Studio mono",sans:"Clean sans"};
const wirelessFonts={...dashboardFonts,...{"roboto":"Roboto","open-sans":"Open Sans","lato":"Lato","montserrat":"Montserrat","poppins":"Poppins","inter":"Inter","oswald":"Oswald","bebas-neue":"Bebas Neue","orbitron":"Orbitron","rajdhani":"Rajdhani","audiowide":"Audiowide","exo-2":"Exo 2","share-tech-mono":"Share Tech Mono","space-mono":"Space Mono","ubuntu-mono":"Ubuntu Mono","ibm-plex-mono":"IBM Plex Mono","roboto-mono":"Roboto Mono","vt323":"VT323","press-start-2p":"Press Start 2P","fira-code":"Fira Code"}};
const wirelessDefaults={dimmer_integration:false,dim00:0,dim01:50,dim02:100,show_empty:false,inactive_brightness:0,mode:"mirror",font:"matrix",wrap:true,hide_volume:false,text_color:"#a4edb3",indicator_color:"#a4edb3",revision:0};
function wirelessText(status,mode){
 if(mode==="mirror")return panelText(status);
 const mapped=status.labels?.[mode];
 if(status.mirror_message){
  if(status.mode_notice&&status.labels?.listening){
   const shown=panelText(status);
   return shown.trim()===status.labels.listening?shown:status.labels.listening;
  }
  return panelText(status);
 }
 if(mapped)return mapped;
 if(!status[mode])return panelText(status);
 // Full names come from IFA, not FLD. Only translate actual Dolby labels,
 // never user-defined input names or arbitrary receiver notifications.
 return displayText(status[mode]).replace(/(^| \/ )Dolby (?=\S)/g,"$1"+dolbyPair+" ");
}
