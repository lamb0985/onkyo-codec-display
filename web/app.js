const $=s=>document.querySelector(s);let dashboardFace,state=null,page="dashboard",mapping="listening_modes",filter="";
const dimmerLevels=[["dim00","Bright"],["dim01","Dim"],["dim02","Dark"]];
const drafts={listening_modes:new Map(),audio_codecs:new Map()};
const countLabel=v=>new TextEncoder().encode(String(v).trimEnd()).length;
const mappingLimit=()=>Math.min(9,state.settings.name_limit);
const mappingCount=n=>n+"/"+mappingLimit()+(n>mappingLimit()?" (clips)":"");
const help=(label,text)=>'<button type="button" class="feature-help" aria-label="Help: '+e(label)+'" aria-expanded="false" data-help="'+e(text)+'">?</button>';
const fieldHelp=(label,text)=>'<span class="help-label">'+e(label)+help(label,text)+'</span>';
const pending=()=>Object.fromEntries(Object.entries(drafts).map(([kind,rows])=>[kind,Object.fromEntries(rows)]));
const avatarSymbols={person:"👤",receiver:"▣"};
function updateAvatar(){
 const profile=state.profile||{},image=$("#avatar-image"),symbol=$("#avatar-symbol");
 const url=profile.avatar?"/api/avatar?v="+encodeURIComponent(profile.avatar):"";
 if(url&&image.getAttribute("src")!==url)image.src=url;
 if(!url)image.removeAttribute("src");
 image.hidden=!url;symbol.hidden=!!url;
 symbol.textContent=avatarSymbols[profile.icon]||Array.from(state.auth.AUTH_USER||"?")[0].toUpperCase();
}
function resizeAvatar(file){
 return new Promise((resolve,reject)=>{
  if(!["image/png","image/jpeg","image/webp"].includes(file.type)||file.size>10*1024*1024){reject(Error("Choose a PNG, JPEG or WebP image under 10 MB"));return}
  const url=URL.createObjectURL(file),img=new Image();
  img.onload=()=>{try{
   const canvas=document.createElement("canvas");canvas.width=canvas.height=96;
   const side=Math.min(img.naturalWidth,img.naturalHeight);
   if(!side)throw Error("Invalid picture");
   canvas.getContext("2d").drawImage(img,(img.naturalWidth-side)/2,(img.naturalHeight-side)/2,side,side,0,0,96,96);
   resolve(canvas.toDataURL("image/png").split(",")[1]);
  }catch(err){reject(err)}finally{URL.revokeObjectURL(url)}};
  img.onerror=()=>{URL.revokeObjectURL(url);reject(Error("Unable to decode picture"))};img.src=url;
 });
}
function toast(text){const el=$("#toast");el.textContent=text;el.style.display="block";clearTimeout(window.toastTimer);window.toastTimer=setTimeout(()=>el.style.display="none",3500)}
async function apiFetch(path,options){const r=await fetch(path,options);if(r.status===401){location.replace("/login");throw Error("Sign in required")}return r}
async function post(path,data){try{const r=await apiFetch("/api/"+path,{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify(data)});const a=await r.json();if(!r.ok)throw Error(a.error||r.status);toast(path==="action"||path==="receiver-control"?"Action queued; check receiver and logs":"Saved");await refresh(path!=="receiver-control"&&!(path==="settings"&&"paused" in data));return true}catch(err){toast(err.message);return false}}
function updateHeader(){if(!state)return;const s=state.status,c=state.settings;$("#version").textContent=state.version;$("#logout").hidden=!state.auth.REQUIRE_AUTH||!!state.local_access;updateAvatar();$("#receiver").textContent=s.model+" · "+(c.host||"Receiver not configured");$("#connection").textContent=c.paused?"Monitoring paused":s.connected?"Connected":"Disconnected";$("#connection").classList.toggle("online",s.connected);$("#pause").textContent=c.paused?"Resume":"Pause";
const operation=$("#operation");operation.textContent=({monitoring:"Monitoring",paused:"Paused",testing:"Testing",menu_protection:"Menu protection",settling:"Waiting for stability",transition:"Showing original name",display_brief:"Showing mapped name",test_failed:"Test failed",disconnected:"Disconnected",waiting:"Waiting"})[s.operation]||"Waiting";operation.hidden=c.paused;operation.title=s.message||"";if(s.test_pending)operation.textContent="Test queued";else if(s.test_active)operation.textContent="Testing";else if(s.test_cleanup)operation.textContent=s.operation==="menu_protection"?"Menu protection":"Test ending";}
let submittingMode=null;
function pendingMode(s){
 return s.pending_mode||(submittingMode&&submittingMode.source===JSON.stringify(s.mode_source)?submittingMode.value:null);
}
function modeResult(s){
 const mode=pendingMode(s);
 return mode?"Switching to "+mode+"…":s.control_result||"";
}
async function selectMode(ev){
 const value=ev.target.value,source=JSON.parse(ev.target.dataset.source);
 if(!value||submittingMode)return;
 // Blur refreshes the dropdown. Preserve the selection across that refresh
 // and any in-flight state events, without falsifying the receiver readout.
 submittingMode={value,source:JSON.stringify(source)};
 ev.target.blur();
 if(page==="dashboard"&&state)updateDashboard();
 try{await post("receiver-control",{action:"listening-mode",value,source})}
 finally{
  submittingMode=null;
  if(page==="dashboard"&&state)updateDashboard();
 }
}
function listeningModeOptions(s){
 const modes=s.listening_modes||[],current=pendingMode(s)||s.current_listening_mode||s.listening_mode||"";
 const placeholder=current&&!modes.includes(current)?current+" (current)":"Select listening mode";
 return '<option value="" disabled'+(!modes.includes(current)?' selected':'')+'>'+e(placeholder)+'</option>'+
  modes.map(mode=>'<option value="'+e(mode)+'"'+(mode===current?' selected':'')+'>'+e(mode)+'</option>').join("");
}
const remoteKeys=[
 ["mute","Mute","Mute","mute"],["quick","Q. Menu","Quick Menu"],["up","↑","Up","arrow"],["info","Info","Info"],
 ["left","←","Left","arrow"],["enter","Enter","Enter","enter"],["right","→","Right","arrow"],
 ["setup","Setup","Setup"],["down","↓","Down","arrow"],["return","Return","Return"],
 ["input-down","−","Previous input","step"],[null,"(SEL.)"],["input-up","+","Next input","step"],
 ["volume-down","−","Volume down","step"],[null,"(VOL.)"],["volume-up","+","Volume up","step"],
 ["movie","Movie/TV","Movie/TV"],["music","Music","Music"],["game","Game","Game"]
];
function remoteMarkup(s,disabled,known){
 const blocked=disabled||(known!=="on"?" disabled":"");
 const keys=remoteKeys.map(([key,label,title,style])=>key?
  '<button type="button" data-remote="'+key+'" class="'+(style||"")+'" aria-label="'+title+'"'+
  (key==="mute"?' aria-pressed="'+(s.muted===true)+'"':"")+blocked+'>'+label+'</button>':
  '<span class="key-label">'+label+'</span>').join("");
 return '<div class="remote"><div class="remote-keys" role="group" aria-label="Main zone remote">'+
  '<button id="power-on" class="primary"'+(disabled||(known==="on"?" disabled":""))+'>Power On</button>'+
  '<button id="power-off" class="danger"'+(disabled||(known==="standby"?" disabled":""))+'>Power Off</button>'+
  keys+'</div><div class="remote-zones" role="radiogroup" aria-label="Zone">'+
  '<label><input type="radio" name="zone" checked>Main</label>'+
  '<label title="Main zone only"><input type="radio" name="zone" disabled>Zone 2</label>'+
  '<label title="Main zone only"><input type="radio" name="zone" disabled>Zone 3</label></div></div>';
}
const dashboardDefaults={inactive_brightness:100,show_empty:true};
function dashboardAppearance(){
 try{
  const saved=JSON.parse(localStorage.getItem("ocd-dashboard-appearance"));
  if(typeof saved?.show_empty==="boolean"&&Number.isInteger(saved.inactive_brightness)&&
     saved.inactive_brightness>=0&&saved.inactive_brightness<=100)return saved;
 }catch{}
 return {...dashboardDefaults};
}
let dashboardDisplay=dashboardAppearance();
function percentSelect(id){
 const options=Array.from({length:21},(_,i)=>'<option value="'+i*5+'">'+i*5+'%</option>').join("");
 return '<select id="'+id+'">'+options+'</select>';
}
function syncPercent(select,value){
 const old=select.querySelector("[data-legacy]");
 if(select.value===String(value)&&(!old||value%5))return;
 // Preserve legacy percentages until the user chooses a new value.
 old?.remove();
 if(value%5){
  const option=new Option(value+"% (saved)",value);
  option.dataset.legacy="";
  option.disabled=true;
  select.add(option);
 }
 select.value=value;
}
function inactiveControls(scope){
 const id=scope+"-brightness",empty=scope+"-show-empty";
 return '<div class="field"><label for="'+id+'">'+fieldHelp("Inactive Icon Brightness","Adjust inactive icons and empty dots. Zero hides both.")+'</label>'+percentSelect(id)+'</div>'+
  '<div class="wireless-wrap"><label for="'+empty+'"><input type="checkbox" id="'+empty+'"> <span>Show Empty Characters<span id="'+empty+'-hint" hidden> · Raise brightness to see them</span></span></label>'+
  help("Show Empty Characters","Show the dim dot pattern in unused display positions.")+'</div>';
}
function showBrightnessHint(scope){
 $("#"+scope+"-show-empty-hint").hidden=!$("#"+scope+"-show-empty").checked||$("#"+scope+"-brightness").value!=="0";
}
function syncInactive(scope,appearance){
 syncPercent($("#"+scope+"-brightness"),appearance.inactive_brightness);
 $("#"+scope+"-show-empty").checked=appearance.show_empty;
 showBrightnessHint(scope);
}
function bindInactive(scope){
 const local=scope==="dashboard",select=$("#"+scope+"-brightness");
 function change(edit){
  if(!local)return saveWireless(edit);
  Object.assign(dashboardDisplay,edit);
  try{localStorage.setItem("ocd-dashboard-appearance",JSON.stringify(dashboardDisplay))}catch{}
  updateDashboardPanel(state.status);
 }
 select.onchange=()=>{
  showBrightnessHint(scope);
  change({inactive_brightness:Number(select.value)});
 };
 $("#"+scope+"-show-empty").onchange=ev=>{
  showBrightnessHint(scope);
  change({show_empty:ev.target.checked});
 };
 if(local)syncInactive(scope,dashboardDisplay);
}
function receiverControls(s,c){
 const disabled=(c.paused||!c.host||s.control_pending||pendingMode(s))?" disabled":"";
 const known=s.connected?s.power:"unknown";
 const inputs=Object.entries(s.control_inputs||{});
 return '<div class="receiver-controls" id="receiver-control-panel">'+
 '<div class="receiver-selectors"><div class="field"><div class="help-label"><label for="receiver-input">Input</label>'+help("Input","Switches the receiver to the selected main-zone input. Works with automatic naming off. Resume monitoring before using receiver controls.")+'</div><select id="receiver-input"'+disabled+(known==="standby"?" disabled":"")+'><option value=""'+(!inputs.some(([id])=>id===s.active)?" selected":"")+'>Select input</option>'+inputs.map(([id,name])=>'<option value="'+e(id)+'"'+(id===s.active?" selected":"")+'>'+e(name)+'</option>').join("")+'</select></div>'+
 '<div class="field"><div class="help-label"><label for="receiver-mode">Listening Mode</label>'+help("Listening Mode","Options are filtered by input codec and channel count for the TX-RZ50. Speaker layout and receiver settings may further restrict them. The receiver confirms the actual mode.")+'</div><select id="receiver-mode" data-source="'+e(JSON.stringify(s.mode_source||null))+'"'+disabled+(known!=="on"||!s.mode_source||!s.listening_modes?.length?" disabled":"")+'>'+listeningModeOptions(s)+'</select></div>'+
 '<p id="control-result" class="muted" role="status">'+e(modeResult(s))+'</p></div>'+
 remoteMarkup(s,disabled,known)+'</div>';
}
let sendingRemote=false;
async function pressRemote(value){
 if(sendingRemote)return;
 sendingRemote=true;
 try{
  const r=await apiFetch("/api/receiver-control",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({action:"remote",value})});
  if(!r.ok)throw Error((await r.json()).error||r.status);
 }catch(err){toast(err.message)}
 finally{sendingRemote=false}
}
function namingStatus(enabled,paused){
 if(!enabled)return paused?"Automatic naming is off. Monitoring is paused.":"Automatic naming is off. Monitoring continues.";
 return paused?"Naming remains enabled. Automatic updates wait for Resume.":"Automatic naming is active for enabled inputs.";
}
function mappedNameLabel(mode){
 return mode==="CODEC"?"Show Audio Codec Name briefly":"Show Listening Mode Name briefly";
}
function bindDisplayTiming(form){
 const input=form.elements.show_original_before_switch,type=form.elements.show_display_type_briefly;
 input.onchange=()=>{if(input.checked)type.checked=false};
 type.onchange=()=>{if(type.checked)input.checked=false};
}
function dashboardStats(s){
 return [["Audio format",s.audio_format,"The source audio codec reported by the receiver."],["Listening mode",s.current_listening_mode||s.listening_mode,"The processing mode currently selected on the receiver."],["Active input",s.control_inputs?.[s.active]||state.inputs[s.active]?.factory_name||s.active,"The currently selected main-zone input."],["Output channels",s.output_channels,"The receiver-reported output speaker channel configuration."]];
}
function dashboardFont(){
 try{
  const saved=localStorage.getItem("ocd-dashboard-font");
  if(Object.prototype.hasOwnProperty.call(dashboardFonts,saved))return saved;
 }catch{}
 return "matrix";
}
function fontOptions(){
 return Object.entries(dashboardFonts).map(([id,name])=>'<option value="'+id+'">'+name+'</option>').join("");
}
function dimmerControls(){
 return '<div class="wireless-wrap"><label for="wireless-dimmer"><input id="wireless-dimmer" type="checkbox"> Dimmer integration</label>'+
  help("Dimmer integration","Follow the receiver’s DIMMER button on all wireless displays. 0% leaves the display unchanged. 100% makes it black until the level changes.")+'</div>'+
  '<div id="wireless-dimmer-levels" hidden>'+dimmerLevels.map(([key,label])=>
   '<div class="row"><label for="wireless-'+key+'">'+label+'</label>'+
   percentSelect("wireless-"+key)+'</div>').join("")+'</div>';
}
function updateWireless(){
 if(wirelessPending||!$("#wireless-mode"))return;
 const appearance={...wirelessDefaults,...state.wireless};
 const {mode,font,wrap,hide_volume,text_color,indicator_color}=appearance;
 if($("#wireless-text-color").value!==text_color)$("#wireless-text-color").value=text_color;
 if($("#wireless-indicator-color").value!==indicator_color)$("#wireless-indicator-color").value=indicator_color;
 syncInactive("wireless",appearance);
 $("#wireless-dimmer").checked=appearance.dimmer_integration;
 $("#wireless-dimmer-levels").hidden=!appearance.dimmer_integration;
 for(const [key] of dimmerLevels){
  syncPercent($("#wireless-"+key),appearance[key]);
 }
 $("#wireless-hide-volume").disabled=mode==="mirror";
 const choice=$("#wireless-mode"),type=$("#wireless-font"),wordWrap=$("#wireless-wrap");
 if(choice.value!==mode)choice.value=mode;
 if(type.value!==font)type.value=font;
 if(wordWrap.checked!==wrap)wordWrap.checked=wrap;
 $("#wireless-hide-volume").checked=!!hide_volume;
 const description={
  mirror:"Match the dashboard, including temporary messages.",
  info:"Show the input codec and channel count as on the receiver’s INFO screen.",
  codec:"Show the full audio codec. Temporary receiver messages take priority.",
  listening:"Show the full listening mode. Temporary receiver messages take priority."
 }[mode];
 if($("#wireless-description").textContent!==description)$("#wireless-description").textContent=description;
}
function saveWireless(change){
 ++wirelessPending;
 $("#wireless-status").textContent="Saving…";
 wirelessQueue=wirelessQueue.then(async()=>{
  try{
   const r=await apiFetch("/api/wireless",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify(change)});
   const result=await r.json();
   if(!r.ok||!result.wireless)throw Error(result.error||"Not saved");
   if(result.wireless.revision>=(state.wireless?.revision??0))state.wireless=result.wireless;
  }catch(err){
   toast("Wireless update failed: "+err.message);
   await refresh();
  }finally{
   if(!--wirelessPending&&page==="wireless"){
    $("#wireless-status").textContent="";
    updateWireless();
   }
  }
 });
}
function drawDashboardReadout(){
 const canvas=$("#front-panel .vfd");
 if(!canvas)return;
 const readout=$("#front-panel pre");
 const native=!!readout.dataset.cells;
 const label=native?decodeURIComponent(readout.dataset.cells):readout.textContent;
 drawVfd(canvas,label,"",false,{...dashboardDisplay,font:$("#dashboard-font").value,wrap:false,unit:readout.dataset.unit,native,fixed:true,receiverStyle:true});
}
function updateDashboardPanel(s){
 const front=$("#front-panel"),markup=panelMarkup(s,{dashboard:true,brightness:dashboardDisplay.inactive_brightness});
 // Estimated TX-RZ50 brightness, independent of wireless dimming percentages.
 const brightness={"00":1,"01":0.5,"02":0.25}[s.dimmer]??1;
 front.style.setProperty("--dashboard-brightness",brightness);
 const key=dashboardDisplay.show_empty+":"+markup;
 if(front.dataset.markup===key)return;
 front.innerHTML=markup;
 front.dataset.markup=key;
 if(s.blackout)return;
 const canvas=document.createElement("canvas");
 canvas.className="vfd";
 canvas.setAttribute("aria-hidden","true");
 front.querySelector(".display-center").append(canvas);
 drawDashboardReadout();
}
function updateDashboard(){
 const s=state.status,c=state.settings,front=$("#front-panel");
 if(!front){render();return}
 updateDashboardPanel(s);
 $("#receiver-message").textContent=s.message||"";
 document.querySelectorAll(".stats .stat strong").forEach((el,i)=>{el.textContent=displayText(dashboardStats(s)[i][1]||"—")});
 const template=document.createElement("template");template.innerHTML=receiverControls(s,c);
 for(const id of ["power-on","power-off","receiver-input","receiver-mode"]){
  const el=$("#"+id),next=template.content.querySelector("#"+id);
  if(!el||!next)continue;
  if(el.tagName==="SELECT"){
   if(document.activeElement===el)continue;
   if(el.innerHTML!==next.innerHTML)el.innerHTML=next.innerHTML;
   el.value=next.value;
   if(id==="receiver-mode")el.dataset.source=next.dataset.source;
  }
  // Do not mutate a focused select's options/source while the user is choosing.
  // Backend validation rejects the old source if it changed in the meantime.
  el.disabled=next.disabled;
 }
 for(const key of document.querySelectorAll("[data-remote]")){
  const next=template.content.querySelector('[data-remote="'+key.dataset.remote+'"]');
  key.disabled=next.disabled;
  if(key.dataset.remote==="mute")key.setAttribute("aria-pressed",next.getAttribute("aria-pressed"));
 }
 $("#control-result").textContent=modeResult(s);
 updateReceiverFace(s,dashboardFace);
}
async function resetMapping(kind,path,label){
 const tab=kind==="listening_modes"?"Listening modes":"Audio codecs";
 if(confirm("Reset "+tab+" to "+label+"? Unsaved edits in this tab will be discarded.")&&await post(path,{kind})){
  drafts[kind].clear();render();
 }
}
function settingsHeading(title){
 return '<div class="panel-heading"><h2>'+title+'</h2><div class="row"><button class="primary" type="submit" form="settings-form">Save Settings</button>'+help("Save Settings","Applies this page’s settings without restarting OCD.")+'</div></div>';
}
function dynamicInputForm(c){
 return '<form id="settings-form" class="panel">'+settingsHeading("Dynamic Input")+
 '<div class="row"><label><input name="dynamic_naming" type="checkbox" '+(c.dynamic_naming?'checked':'')+'> Enable Dynamic Input Naming</label>'+help('Enable Dynamic Input Naming','Rename enabled inputs automatically. Turning this off leaves receiver monitoring and both displays running.')+'</div>'+
 '<p class="muted" id="naming-status" aria-live="polite">'+namingStatus(c.dynamic_naming,c.paused)+'</p>'+
 '<div class="field"><div class="help-label"><label for="naming-mode">Dynamic Input Naming Mode</label>'+help("Dynamic Input Naming Mode","Choose Listening mode for the active processing mode, or Audio codec for the source audio format. This changes the input name, not the dashboard mirror.")+'</div><select id="naming-mode" name="priority"><option value="LISTENING_MODE" '+(c.priority==="LISTENING_MODE"?"selected":"")+'>Listening mode</option><option value="CODEC" '+(c.priority==="CODEC"?"selected":"")+'>Audio codec</option></select></div><div class="row display-timing"><label><input name="show_original_before_switch" type="checkbox" '+(c.show_original_before_switch?"checked":"")+'> Show Input Name briefly</label>'+help('Show Input Name briefly','Shows the saved original input name for the selected duration before switching to the mapped name. Selecting this turns off the other timing option.')+'<label class="duration"><input name="original_name_seconds" type="number" min="1" max="300" step="1" required aria-label="Input name duration in seconds" value="'+e(c.original_name_seconds??1)+'"> seconds</label></div><div class="row display-timing"><label><input name="show_display_type_briefly" type="checkbox" '+(c.show_display_type_briefly?"checked":"")+'> <span id="mapped-name-label">'+mappedNameLabel(c.priority)+'</span></label>'+help('Show mapped name briefly','Shows each changed codec or listening-mode alias for the selected duration, then restores the saved original input name. Selecting this turns off Show Input Name briefly.')+'<label class="duration"><input name="display_type_seconds" type="number" min="1" max="300" step="1" required aria-label="Mapped name duration in seconds" value="'+e(c.display_type_seconds??1)+'"> seconds</label></div><div class="row"><label><input name="menu_protection" type="checkbox" '+(c.menu_protection?"checked":"")+'> Protect Setup Menus</label>'+help('Protect Setup Menus','Waits for a normal receiver display before automatic naming, then checks the live display again. If the receiver does not push a display update, Pause then Resume after leaving the menu.')+'</div><p class="muted">The receiver shows up to nine name bytes before clipping.</p></form>';
}
function bindDynamicInput(){
 const timingForm=$("#settings-form");
 timingForm.elements.dynamic_naming.onchange=()=>{$("#naming-status").textContent=namingStatus(timingForm.elements.dynamic_naming.checked,state.settings.paused)};
 bindDisplayTiming(timingForm);
 timingForm.elements.priority.onchange=()=>{$("#mapped-name-label").textContent=mappedNameLabel(timingForm.elements.priority.value)};
 timingForm.onsubmit=ev=>{
  ev.preventDefault();
  const f=ev.target.elements;
  post("settings",{dynamic_naming:f.dynamic_naming.checked,priority:f.priority.value,
   show_original_before_switch:f.show_original_before_switch.checked,original_name_seconds:Number(f.original_name_seconds.value),
   show_display_type_briefly:f.show_display_type_briefly.checked,display_type_seconds:Number(f.display_type_seconds.value),
   menu_protection:f.menu_protection.checked});
 };
}
function render(){if(!state)return;dashboardFace?.dispose();dashboardFace=null;closeHelp();updateHeader();const s=state.status,c=state.settings;
const root=$("#content");
if(page==="wireless"){
 root.innerHTML='<div class="panel wireless-options">'+
 '<label for="wireless-mode">'+fieldHelp("Display mode","INFO shows the incoming format, not the speaker layout. Mirror follows the receiver’s current line.")+'</label><select id="wireless-mode">'+
 '<option value="mirror">Mirror Dashboard</option>'+
 '<option value="listening">Listening Mode</option>'+
 '<option value="codec">Audio Codec</option>'+
 '<option value="info">INFO - Input Format</option></select>'+
 '<p class="muted" id="wireless-description"></p>'+
 '<label for="wireless-font">'+fieldHelp("Font","The display scales to each screen automatically.")+'</label><select id="wireless-font">'+
 fontOptions()+'</select>'+
 '<div class="row wireless-colors">'+
 '<label for="wireless-text-color">'+fieldHelp("Text color","Main readout, Dolby glyph and dB label.")+'</label><input type="color" id="wireless-text-color">'+
 '<label for="wireless-indicator-color">'+fieldHelp("Indicator color","Speakers, arrows and non-red icons. Red indicators stay red.")+'</label><input type="color" id="wireless-indicator-color">'+
 '<button id="wireless-reset-colors">Reset colors</button></div>'+
 inactiveControls("wireless")+dimmerControls()+
 '<div class="wireless-wrap"><label for="wireless-wrap"><input type="checkbox" id="wireless-wrap"> Word wrap</label>'+
 help("Word wrap","Split long names across lines. Native display lines stay on one row.")+'</div>'+
 '<div class="wireless-wrap"><label for="wireless-hide-volume"><input type="checkbox" id="wireless-hide-volume"> Hide volume unless volume is changed</label>'+
 help("Hide volume unless volume is changed","Show input and volume for three seconds after an adjustment. Mirror always follows the receiver.")+'</div>'+
 '<p class="muted">Changes apply to every wireless display connected to this OCD server.</p>'+
 '<span role="status" id="wireless-status"></span>'+
 '<a class="wireless-launch" id="wireless-launch" href="/display">Open full screen</a>'+
 '<p class="muted">Tap the display to enter or exit full screen. Use Back to return here.</p></div>';
 bindInactive("wireless");
 $("#wireless-dimmer").onchange=ev=>{
  $("#wireless-dimmer-levels").hidden=!ev.target.checked;
  saveWireless({dimmer_integration:ev.target.checked});
 };
 for(const [key] of dimmerLevels){
  const select=$("#wireless-"+key);
  select.onchange=()=>saveWireless({[key]:Number(select.value)});
 }
 $("#wireless-mode").onchange=ev=>saveWireless({mode:ev.target.value});
 $("#wireless-text-color").onchange=ev=>saveWireless({text_color:ev.target.value});
 $("#wireless-indicator-color").onchange=ev=>saveWireless({indicator_color:ev.target.value});
 $("#wireless-reset-colors").onclick=()=>saveWireless({text_color:wirelessDefaults.text_color,indicator_color:wirelessDefaults.indicator_color});
 $("#wireless-font").onchange=ev=>saveWireless({font:ev.target.value});
 $("#wireless-wrap").onchange=ev=>saveWireless({wrap:ev.target.checked});
 $("#wireless-hide-volume").onchange=ev=>saveWireless({hide_volume:ev.target.checked});
 updateWireless();
}
if(page==="dashboard"){root.innerHTML='<a class="banner-link" href="https://github.com/lamb0985/onkyo-codec-display" target="_blank" rel="noopener noreferrer" aria-label="OCD on GitHub"><img class="banner" src="/banner.png" alt="OCD receiver display banner"></a><div class="panel"><div class="panel-heading"><h2>Emulated Receiver Display'+help("Emulated Receiver Display","Bright indicators show reported status. Dim icons mark inactive or unreported positions.")+'</h2><button type="button" id="receiver-view">Zoom display</button></div>'+receiverFace()+
 '<div class="display-options" id="dashboard-appearance">'+inactiveControls("dashboard")+'<label for="dashboard-font">Font <select id="dashboard-font">'+fontOptions()+'</select></label></div><div class="muted" id="receiver-message">'+e(s.message)+'</div>'+receiverControls(s,c)+'</div><div class="stats">'+dashboardStats(s).map(([a,b,h])=>'<div class="stat"><label>'+fieldHelp(a,h)+'</label><strong>'+e(b||"—")+'</strong></div>').join("")+'</div>';
 $("#receiver-control-panel").onclick=ev=>{const key=ev.target.closest("[data-remote]");if(key&&!key.disabled)pressRemote(key.dataset.remote)};$("#power-on").onclick=()=>post("receiver-control",{action:"power",value:"on"});$("#power-off").onclick=()=>post("receiver-control",{action:"power",value:"standby"});$("#receiver-input").onchange=ev=>{const value=ev.target.value;ev.target.blur();if(value)post("receiver-control",{action:"input",value})};$("#receiver-mode").onchange=selectMode;for(const id of ["receiver-input","receiver-mode"])$("#"+id).addEventListener("blur",()=>{if(page==="dashboard"&&state)updateDashboard()});
 bindInactive("dashboard");const font=$("#dashboard-font");font.value=dashboardFont();font.onchange=()=>{try{localStorage.setItem("ocd-dashboard-font",font.value)}catch{}drawDashboardReadout()};
 dashboardFace=bindReceiverFace();updateDashboardPanel(s);updateReceiverFace(s,dashboardFace)}
if(page==="inputs"){root.innerHTML=dynamicInputForm(c)+'<div class="panel"><h2>Input names</h2>'+'<p class="muted">Original names are captured automatically. Edit them to set the restoration name. Test lasts 10 seconds; Restore turns off automatic naming.</p><button class="danger" id="restore-all">Restore all original names</button>'+help('Restore all original names','Restores all saved original input names and turns off automatic naming until you enable it in Dynamic Input above.')+'<div class="table-wrap"><table><thead><tr><th>Input</th><th>Factory'+help('Factory','Receiver factory input name.')+'</th><th>Original name'+help('Original name','Saved user input name used during restoration. Edit and Save to change it.')+'</th><th>Current'+help('Current','Current receiver input name reported by OCD.')+'</th><th>Last applied'+help('Last applied','Last alias written by OCD.')+'</th><th>Enabled'+help('Enabled','Turns automatic renaming on or off for this input; Save applies the change.')+'</th><th>Actions'+help('Actions','Save: saves this input’s original name and enabled state. Restore: restores the saved original name and turns off automatic naming. Test: temporarily displays a supplied test name for 10 seconds.')+'</th></tr></thead><tbody>'+Object.entries(state.inputs).map(([id,v])=>'<tr data-id="'+e(id)+'"><td>'+e(id)+'</td><td>'+e(v.factory_name)+'</td><td><input class="original" maxlength="'+c.name_limit+'" value="'+e(v.original_name||"")+'" placeholder="Not captured"></td><td class="live-current">'+e(v.current_name||"—")+'</td><td class="live-applied">'+e(v.last_applied_name||"—")+'</td><td><input class="enabled" type="checkbox" '+(v.enabled?"checked":"")+'></td><td><button data-action="save-input">Save</button> <button data-action="restore">Restore</button> <button data-action="test">Test</button></td></tr>').join("")+'</tbody></table></div></div>';bindDynamicInput();$("#restore-all").onclick=()=>{if(confirm("Restore all captured input names and turn off automatic naming?"))post("action",{id:"all",action:"restore"})}}
if(page==="mappings"){
 const column=mapping==="listening_modes"?"Listening Mode":"Audio Codec";
 const rows=Object.entries(state.mappings[mapping]).sort().map(([name,label])=>{
  const value=drafts[mapping].get(name)??label;
  const count=countLabel(value);
  const template=state.default_names?.[mapping]?.[name]??"—";
  const factory=state.factory_names?.[mapping]?.[name]??"Not documented";
  return '<tr data-name="'+e(name)+'"><td>'+e(name)+'</td><td>'+e(template)+'</td><td>'+e(factory)+'</td><td><input class="mapping-value"  value="'+e(value.trimEnd())+'"></td><td class="glyph-count'+(count>mappingLimit()?' clipped':'')+'" title="UTF-8 bytes excluding trailing spaces; the receiver shows up to 9 bytes before clipping">'+mappingCount(count)+'</td><td><button data-action="test-map">Test</button> <button data-action="save-map">Save</button> <button data-action="delete-map" class="danger">Delete</button></td></tr>';
 }).join("");
 root.innerHTML='<div class="panel"><h2>Display name mappings</h2>'+'<div class="row"><button data-map="listening_modes" class="'+(mapping==="listening_modes"?"primary":"")+'">Listening modes</button>'+help('Listening modes','Shows aliases for the receiver processing modes.')+'<button data-map="audio_codecs" class="'+(mapping==="audio_codecs"?"primary":"")+'">Audio codecs</button>'+help('Audio codecs','Shows aliases for input audio formats.')+'</div><div class="row"><input id="new-name" placeholder="Reported audio or mode"><input id="new-label"  placeholder="Display name"><button id="add-map" class="primary">Add mapping</button>'+help('Add mapping','Adds a reported codec or listening mode and its custom display alias to the selected table.')+'<button id="save-all" class="primary">Save All Changes</button>'+help('Save All Changes','Saves pending edits in both mapping tables.')+'<button id="reset-maps">Reset to Default</button>'+help('Reset to Default','Use this tab’s template names. Rows without a template keep their saved names.')+'<button id="reset-factory">Reset to Factory Name</button>'+help('Reset to Factory Name','Use known receiver names in this tab only.')+'<button id="reset-source">Reset to '+(mapping==="listening_modes"?"Listening Mode":"Codec")+'</button>'+help('Reset to source','Copy the full first column into Custom Name for this tab only.')+'</div><div class="table-wrap"><table><thead><tr><th>'+column+'</th><th>Default Name</th><th>Factory Name'+help('Factory Name','Onkyo documented factory display name, if known.')+'</th><th>Custom Name'+help('Custom Name','Editable alias sent to the receiver without trailing spaces.')+'</th><th>Bytes'+help('Bytes','Counts UTF-8 bytes excluding trailing spaces. The TX-RZ50 clips after nine name bytes; some printable Unicode glyphs may not render.')+'</th><th>Actions'+help('Actions','Test: previews the unsaved alias on the active input for 10 seconds. Menu protection may delay cleanup. Save: saves only this mapping row. Delete: removes this mapping after confirmation.')+'</th></tr></thead><tbody>'+rows+'</tbody></table></div></div>';
 $("#save-all").onclick=async()=>{const changes=pending();if(await post("mappings-bulk",{changes})){Object.values(drafts).forEach(x=>x.clear());render()}};
 $("#add-map").onclick=()=>post("mappings",{kind:mapping,name:$("#new-name").value,label:$("#new-label").value});
 $("#reset-maps").onclick=()=>resetMapping(mapping,"default-mappings","default names");
 $("#reset-factory").onclick=()=>resetMapping(mapping,"factory-mappings","factory names");
 $("#reset-source").onclick=()=>resetMapping(mapping,"source-mappings","the full first-column names");
}
if(page==="settings"){
 root.innerHTML='<div class="panel core-options"><form id="settings-form">'+settingsHeading("Core Options")+
 '<div class="grid">'+[["host","Receiver IP / hostname","Network address of your receiver. Leave blank until configured."],["port","eISCP port","Receiver control TCP port. The usual Onkyo port is 60128."]].map(([key,label,h])=>'<div class="field"><div class="help-label"><label for="core-'+key+'">'+e(label)+'</label>'+help(label,h)+'</div><input id="core-'+key+'" form="settings-form" name="'+key+'" '+(key==="host"?"":'type="number" min="1" max="65535" required')+' value="'+e(c[key])+'"></div>').join("")+'</div>'+
 '<div class="field"><label for="audio-poll">'+fieldHelp("Audio polling interval","How often OCD checks the audio format when the receiver sends no update. Shorter intervals detect changes sooner. Default: 2 seconds.")+'</label>'+
 '<div class="row"><input type="range" class="inactive-brightness" id="audio-poll" form="settings-form" name="audio_poll_seconds" min="2" max="60" step="1" value="'+e(c.audio_poll_seconds??2)+'">'+
 '<output class="inactive-brightness-value" for="audio-poll" id="audio-poll-value">'+e(c.audio_poll_seconds??2)+' s</output></div></div>'+'</form>'+
 '<hr><form id="auth-form"><h3>WebUI authentication</h3>'+'<div class="row"><label><input name="REQUIRE_AUTH" type="checkbox" '+(state.auth.REQUIRE_AUTH?"checked":"")+'> Require authentication</label>'+help('Require authentication','Requires a signed-in session for the WebUI and API.')+'</div><div class="field"><label for="local-subnets">Skip login on local subnets</label><input id="local-subnets" name="local_subnets" placeholder="192.168.1.0/24, 192.168.10.0/24" value="'+e((state.auth.local_subnets||[]).join(", "))+'"><p class="muted">Direct connections only. Separate private subnets with commas. Leave blank to require login everywhere. Never include a proxy or gateway.</p></div><div class="grid"><div class="field"><div class="help-label"><label>Username</label>'+help('Username','Username used to sign in to OCD.')+'</div><input name="AUTH_USER" autocomplete="username" value="'+e(state.auth.AUTH_USER)+'"></div><div class="field"><div class="help-label"><label>New password</label>'+help('New password','Enter a new sign-in password or leave blank to keep the existing password.')+'</div><input name="AUTH_PSWD" type="password" autocomplete="new-password" placeholder="Leave blank to retain current password"></div></div><p class="muted">Credentials are stored in auth.json, excluded from exports and logs. Change default credentials and use a trusted LAN or HTTPS.</p><button class="primary" type="submit">Save authentication</button>'+help('Save authentication','Applies authentication settings. You may need to sign in again.')+'</form><hr><h3>Backup and restore</h3>'+'<p class="muted">Export configuration or import a backup for this receiver.</p><div class="row"><button id="export-config">Export config</button>'+help('Export config','Downloads settings, mappings and input names, excluding authentication credentials.')+'<input id="import-file" type="file" accept=".json,application/json"><button id="import-config">Import config</button>'+help('Import config','Replaces current settings and mappings with the selected JSON backup after confirmation.')+'</div><hr><div class="row"><label><input form="settings-form" name="auto_standby_fallback" type="checkbox" '+(c.auto_standby_fallback?"checked":"")+'> Show AUTO STBY when the receiver does not report it</label>'+help('AUTO STBY','Enable only if Auto Standby is on. A reported On or Off overrides this fallback.')+'</div></div>';
 const timingForm=$("#settings-form");
 timingForm.elements.audio_poll_seconds.oninput=ev=>{$("#audio-poll-value").textContent=ev.target.value+" s"};
 timingForm.onsubmit=ev=>{
  ev.preventDefault();
  const fields=ev.target.elements;
  post("settings",{host:fields.host.value,port:Number(fields.port.value),
   audio_poll_seconds:fields.audio_poll_seconds.valueAsNumber,auto_standby_fallback:fields.auto_standby_fallback.checked});
 };
 $("#auth-form").onsubmit=async ev=>{ev.preventDefault();const f=ev.target;if(!confirm("Apply authentication changes? You may need to sign in again."))return;const data={REQUIRE_AUTH:f.REQUIRE_AUTH.checked,AUTH_USER:f.AUTH_USER.value,local_subnets:f.local_subnets.value.split(/[\s,;]+/).filter(Boolean)};if(f.AUTH_PSWD.value)data.AUTH_PSWD=f.AUTH_PSWD.value;try{const r=await apiFetch("/api/auth",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify(data)});const a=await r.json();if(!r.ok)throw Error(a.error||r.status);toast("Authentication updated; reloading");location.reload()}catch(err){toast(err.message)}};
 $("#export-config").onclick=async()=>{const res=await apiFetch("/api/export");if(!res.ok){toast("Export failed");return}const a=document.createElement("a");a.href=URL.createObjectURL(await res.blob());a.download="ocd-config.json";a.click();URL.revokeObjectURL(a.href)};
 $("#import-config").onclick=async()=>{try{const f=$("#import-file").files[0];if(!f)throw Error("Select a configuration file");if(confirm("Replace current settings and mappings?"))post("import",JSON.parse(await f.text()))}catch(err){toast(err.message)}}}
if(page==="logs"){root.innerHTML='<div class="panel"><h2>Live logs</h2>'+'<div class="row"><input id="log-filter" placeholder="Filter logs" value="'+e(filter)+'">'+help('Filter logs','Shows only log entries matching this text.')+'<button id="capture-fld">Capture FLD</button>'+help('Capture FLD','Record incoming display and audio frames for up to three minutes, without sending commands.')+'<button id="copy-log">Copy logs</button>'+help('Copy logs','Copies the currently filtered log entries to the clipboard.')+'<button id="download-log">Download</button>'+help('Download logs','Downloads the currently filtered log entries as a text file.')+'</div><pre class="logs" id="log-content">'+e(logText())+'</pre></div>';$("#capture-fld").onclick=()=>post("fld-capture",{enabled:!state.status.capturing});updateCapture();$("#log-filter").oninput=ev=>{filter=ev.target.value;updateLogs($("#log-content"))};$("#log-content").scrollTop=$("#log-content").scrollHeight;$("#copy-log").onclick=async()=>{try{await navigator.clipboard.writeText(logText());toast("Copied")}catch{toast("Clipboard unavailable; use Download")}};$("#download-log").onclick=()=>{const a=document.createElement("a");a.href=URL.createObjectURL(new Blob([logText()],{type:"text/plain"}));a.download="ocd.log";a.click();URL.revokeObjectURL(a.href)}}
}
function updateCapture(){
 const button=$("#capture-fld");
 if(!button)return;
 const active=!!state.status.capturing;
 button.textContent=active?"Stop FLD capture":"Capture FLD";
 button.setAttribute("aria-pressed",String(active));
}
function logText(){return state.logs.map(x=>"["+x.time+"] "+x.message).filter(x=>x.toLowerCase().includes(filter.toLowerCase())).join("\n")}
function updateLogs(el){
 const next=logText();if(el.textContent===next)return;
 const top=el.scrollTop,follow=el.scrollHeight-el.clientHeight-top<=4;
 el.textContent=next;el.scrollTop=follow?el.scrollHeight:top;
}
let wirelessPending=0,wirelessQueue=Promise.resolve();
let refreshSequence=0,streamActive=false,lastStream=0,eventStream=null;
function applyState(next,force=false){
 // A snapshot already in flight can precede an acknowledged edit.
 if(state?.wireless&&next.wireless&&next.wireless.revision<state.wireless.revision)next.wireless=state.wireless;
 state=next;updateHeader();if(page==="logs"&&$("#log-content")){updateCapture();updateLogs($("#log-content"))}
 else if(force||!$("#content").children.length)render();
 else if(page==="dashboard")updateDashboard();
 else if(page==="wireless")updateWireless();
 else if(page==="inputs"){
   $("#naming-status").textContent=namingStatus($("#settings-form").elements.dynamic_naming.checked,next.settings.paused);
  document.querySelectorAll('#content tr[data-id]').forEach(row=>{
   const input=state.inputs[row.dataset.id];if(!input)return;
   row.querySelector(".live-current").textContent=displayText(input.current_name||"—");
   row.querySelector(".live-applied").textContent=displayText(input.last_applied_name||"—");
  });
 }
}
async function refresh(force=false){
 const seq=++refreshSequence;
 try{
  const r=await apiFetch("/api/state");if(!r.ok)throw Error("API unavailable");
  const next=await r.json();if(seq!==refreshSequence){if(force&&state)applyState(state,true);return}
  applyState(next,force);
 }catch(err){if(seq!==refreshSequence)return;$("#connection").textContent="Offline";$("#connection").classList.remove("online")}
}
function startLiveState(){
 if(typeof EventSource!=="function")return;
 try{eventStream=new EventSource("/api/events")}catch(err){streamActive=false;return}
 eventStream.addEventListener("state",ev=>{
  try{const next=JSON.parse(ev.data);streamActive=true;lastStream=Date.now();++refreshSequence;applyState(next)}
  catch(err){streamActive=false}
 });
 eventStream.addEventListener("ping",()=>{streamActive=true;lastStream=Date.now()});
 eventStream.addEventListener("auth",()=>{eventStream.close();location.replace("/login")});
 eventStream.onerror=()=>{streamActive=false;refresh()};
}

$("#nav").onclick=ev=>{const b=ev.target.closest("[data-page]");if(!b)return;page=b.dataset.page;document.querySelectorAll("#nav button").forEach(x=>x.classList.toggle("active",x===b));$("#title").textContent=b.textContent.trim().replace(/^\S+\s/,"");render()}
let removePicture=false;
$("#profile-button").onclick=()=>{
 if(!state)return;
 removePicture=false;$("#profile-icon").value=state.profile?.icon||"initial";
 $("#profile-file").value="";$("#profile-remove").disabled=!state.profile?.avatar;
 $("#profile-dialog").showModal();
};
$("#profile-cancel").onclick=()=>$("#profile-dialog").close();
$("#profile-remove").onclick=()=>{removePicture=true;$("#profile-file").value="";$("#profile-remove").disabled=true;};
$("#profile-file").onchange=()=>{removePicture=false;};
$("#profile-form").onsubmit=async ev=>{
 ev.preventDefault();const save=ev.submitter;if(save)save.disabled=true;
 try{
  const file=$("#profile-file").files[0];
  const data={icon:$("#profile-icon").value};
  if(file)data.image=await resizeAvatar(file);else if(removePicture)data.image=null;
  if(await post("profile",data))$("#profile-dialog").close();
 }catch(err){toast(err.message)}finally{if(save)save.disabled=false}
};
$("#logout").onclick=async()=>{try{const r=await apiFetch("/api/logout",{method:"POST",headers:{"Content-Type":"application/json"},body:"{}"});if(!r.ok)throw Error("Logout failed");location.replace("/login")}catch(err){toast(err.message)}};
$("#pause").onclick=()=>post("settings",{paused:!state.settings.paused});
$("#content").onclick=async ev=>{const b=ev.target.closest("button");if(!b)return;if(b.dataset.map){mapping=b.dataset.map;render();return}const tr=b.closest("tr");if(!tr)return;const action=b.dataset.action,id=tr.dataset.id,name=tr.dataset.name;if(action==="save-input"){const original=tr.querySelector(".original").value;post("inputs",{id,enabled:tr.querySelector(".enabled").checked,...(original?{original_name:original}:{})})}if(action==="restore"&&confirm("Restore this input and turn off automatic naming?"))post("action",{id,action});if(action==="test"){const name=prompt("Test display name (maximum "+state.settings.name_limit+" UTF-8 bytes)");if(name)post("action",{id,action,name})}if(action==="test-map"){const value=tr.querySelector(".mapping-value").value;const preview=(value===name||state.default_names?.[mapping]?.[name]===value||state.factory_names?.[mapping]?.[name]===value)&&/^[ -~]+$/.test(value)?value.slice(0,mappingLimit()).trimEnd():value;post("action",{id:"active",action:"test",name:preview})}if(action==="save-map"){const kind=mapping;if(await post("mappings",{kind,name,label:tr.querySelector(".mapping-value").value})){drafts[kind].delete(name);render()}}if(action==="delete-map"&&confirm("Delete mapping?")){const kind=mapping;if(await post("mappings",{kind,name,delete:true})){drafts[kind].delete(name);render()}}};
$("#content").addEventListener("input",ev=>{if(ev.target.matches(".mapping-value")){const count=ev.target.closest("tr")?.querySelector(".glyph-count");const n=countLabel(ev.target.value);drafts[mapping].set(ev.target.closest("tr").dataset.name,ev.target.value);if(count){count.textContent=mappingCount(n);count.classList.toggle("clipped",n>mappingLimit())}}});
let activeHelp=null;
function closeHelp(){
 const popup=$("#feature-help-popup");
 if(activeHelp)activeHelp.setAttribute("aria-expanded","false");
 activeHelp=null;
 if(popup)popup.hidden=true;
}
document.addEventListener("click",ev=>{
 const b=ev.target.closest(".feature-help"),popup=$("#feature-help-popup");
 if(!b){if(!popup.contains(ev.target))closeHelp();return;}
 if(activeHelp===b){closeHelp();return;}
 closeHelp();activeHelp=b;b.setAttribute("aria-expanded","true");
 popup.textContent=b.dataset.help;popup.hidden=false;
 const anchor=b.getBoundingClientRect(),box=popup.getBoundingClientRect();
 popup.style.left=Math.max(8,Math.min(anchor.left,window.innerWidth-box.width-8))+"px";
 popup.style.top=Math.max(8,anchor.bottom+box.height+8<=window.innerHeight?anchor.bottom+6:anchor.top-box.height-6)+"px";
});
document.addEventListener("keydown",ev=>{if(ev.key==="Escape"&&activeHelp){const b=activeHelp;closeHelp();b.focus()}});
window.addEventListener("resize",closeHelp);
window.addEventListener("resize",drawDashboardReadout);
window.addEventListener("scroll",closeHelp,true);
refresh(true);startLiveState();
// EventSource reconnects itself. Poll only when streaming is unavailable or
// when a proxy has stopped delivering the heartbeat.
setInterval(()=>{if(!streamActive||Date.now()-lastStream>15000)refresh()},3000);
window.addEventListener("pagehide",()=>eventStream?.close());
window.addEventListener("pageshow",ev=>{if(ev.persisted){streamActive=false;startLiveState();refresh()}});


