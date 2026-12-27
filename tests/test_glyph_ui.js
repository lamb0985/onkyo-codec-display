const fs=require("fs"),vm=require("vm"),assert=require("assert");
const source=fs.readFileSync("web/app.js","utf8");
assert(!source.includes("Insert Dolby logo"));
assert(!source.includes("insertGlyph"));
const context=vm.createContext({assert,TextEncoder,document:{querySelector(){}}});
vm.runInContext(fs.readFileSync("web/panel.js","utf8")+"\n"+source.split("function toast(")[0]+`
assert.equal(displayText(String.fromCharCode(18,19)+" Atmos"),"DD Atmos");
assert.equal(displayText("[DD] Atmos"),"[DD] Atmos");
`,context);
vm.runInContext("(async()=>{\n"+source.slice(source.indexOf("async function resetMapping("),source.indexOf("function render(){if(!state)return;"))+`
 const drafts={listening_modes:new Map([["mode","one"]]),audio_codecs:new Map([["codec","two"]])};
 let confirmed,request;
 function confirm(){return true}
 function post(path,data){request=[path,data.kind];return new Promise(resolve=>confirmed=resolve)}
 function render(){}
 const result=resetMapping("listening_modes","source-mappings","full names");
 assert.equal(request.join(":"),"source-mappings:listening_modes");
 confirmed(true);await result;
 assert.equal(drafts.listening_modes.size,0);
 assert.equal(drafts.audio_codecs.get("codec"),"two");
})()
`,context).catch(err=>{console.error(err);process.exitCode=1});
console.log("PASS: unsafe glyph insertion removed; legacy readback safely rendered");

vm.runInContext(`
assert.equal(countLabel("Stereo   "),6);
assert.equal(countLabel("All Stereo"),10);
assert.equal(countLabel("◗◖"),6);
assert.equal(countLabel("DꓷAtmos  "),9);
assert.equal(countLabel("◗◖Atmos"),11);
drafts.listening_modes.set("Stereo","New");
drafts.audio_codecs.set("PCM","PCM test");
assert.equal(pending().listening_modes.Stereo,"New");
assert.equal(pending().audio_codecs.PCM,"PCM test");
`,context);
const mappingView=source.slice(source.indexOf('if(page==="mappings")'),source.indexOf('if(page==="settings")'));
assert(mappingView.indexOf("<th>Factory Name") < mappingView.indexOf("<th>Custom Name"));
assert(mappingView.indexOf("<th>Custom Name") < mappingView.indexOf("<th>Bytes"));
assert(mappingView.indexOf('test-map') < mappingView.indexOf('save-map'));
assert(mappingView.indexOf('save-map') < mappingView.indexOf('delete-map'));
assert(!source.includes('Add Padding to Names'));
assert(!source.includes('add_padding'));
assert(mappingView.includes('Save All Changes</button>'));
for(const text of ["Reset to Default","Reset to Factory Name","Reset to ","Default Name","Listening Mode","Codec"])assert(mappingView.includes(text));
console.log("PASS: mapping controls and cross-category drafts");

assert(source.includes("s.test_active"));
assert(source.includes('updateHeader();if(page==="logs"'));
assert(source.includes("seq!==refreshSequence"));
console.log("PASS: temporary test control and status updates");

vm.runInContext(`
state={settings:{name_limit:10},logs:[]};
assert.equal(mappingLimit(),9);
assert.equal(mappingCount(countLabel("Stereo   ")),"6/9");
assert.equal(mappingCount(countLabel("All Stereo")),"10/9 (clips)");
state.settings.name_limit=8;
assert.equal(mappingLimit(),8);
`,context);
assert(!mappingView.includes('maxlength='));
const logFns=source.slice(source.indexOf("function logText()"),source.indexOf("let refreshSequence"));
vm.runInContext(logFns+`
state.logs=[{time:"now",message:"new event"}];
let element={_text:"old",scrollTop:400,clientHeight:100,scrollHeight:500,
  get textContent(){return this._text},
  set textContent(v){this._text=v;this.scrollTop=0;this.scrollHeight=600}
};
updateLogs(element);
assert.equal(element.scrollTop,600,"follow newest log at bottom");
element.scrollTop=150;
state.logs.push({time:"now",message:"another event"});
updateLogs(element);
assert.equal(element.scrollTop,150,"keep older reading position");
updateLogs(element);
assert.equal(element.scrollTop,150,"unchanged logs must not touch scroll");
`,context);
console.log("PASS: nine-byte mapping UI and sticky log scrolling");
const controlFn=source.slice(source.indexOf("let submittingMode="),source.indexOf("function render()"));
vm.runInContext(controlFn+
'let controls=receiverControls({connected:true,power:"on",active:"10",control_inputs:{"10":"CinemaBox","2B":"NET"}},{host:"receiver"});'+
'assert(controls.includes(\'id="power-on" class="primary" disabled\'));'+
'assert(controls.includes(\'id="power-off" class="danger">\'));'+
'assert(controls.includes(\'value="10" selected>CinemaBox\'));'+
'assert(controls.includes(\'value="2B">NET\'));'+
'controls=receiverControls({connected:true,power:"standby",control_inputs:{"10":"BD/DVD"}},{host:"receiver"});'+
'assert(controls.includes(\'id="receiver-input" disabled\'));'+
'assert(controls.includes(\'id="power-off" class="danger" disabled\'));',context);
assert(source.includes('post("receiver-control",{action:"power",value:"on"})'));
assert(source.includes('post("receiver-control",{action:"input",value})'));
console.log("PASS: dashboard power and input controls");
vm.runInContext(`
const remoteState={connected:true,power:"on",active:"10",control_inputs:{"10":"Volume"},volume_db:"-32.0",muted:true};
const remoteHTML=receiverControls(remoteState,{host:"receiver"});
const labels=Array.from(remoteHTML.matchAll(/<(?:button|span) [^>]*>([^<]+)<\\/(?:button|span)>/g),m=>m[1]);
assert.deepEqual(labels.slice(-21),["Power On","Power Off","Mute","Q. Menu","↑","Info","←","Enter","→","Setup","↓","Return","−","(SEL.)","+","−","(VOL.)","+","Movie/TV","Music","Game"]);
assert(remoteHTML.indexOf('id="receiver-mode"')<remoteHTML.indexOf('class="remote-keys"'));
assert(!remoteHTML.includes('id="receiver-volume"')&&!remoteHTML.includes('−32.0'));
assert(!remoteHTML.includes('id="dashboard-brightness"')&&!remoteHTML.includes('id="dashboard-show-empty"'));
assert.equal(fontOptions().match(/<option /g).length,5);
assert(fontOptions().includes("Onkyo matrix"));
assert(panelMarkup({connected:true,power:"standby",display:"—"},{dashboard:true}).includes('data-unit=""></pre>'));
assert(panelMarkup({connected:true,power:"on",native_display:"Volume   -32.0"},{dashboard:true}).includes('Volume   -32.0'));
assert(remoteHTML.includes('aria-pressed="true"'));
assert.equal(remoteHTML.match(/name="zone" disabled/g).length,2);
assert.equal(receiverControls({...remoteState,connected:false},{host:"receiver"}).match(/data-remote="[^"]+"[^>]* disabled/g).length,17);
assert.equal(receiverControls({...remoteState,power:"standby"},{host:"receiver"}).match(/data-remote="[^"]+"[^>]* disabled/g).length,17);
`,context);
console.log("PASS: remote key order, Main zone, readback and offline controls");

assert(!source.includes("section-help"));
assert(source.includes('help("Dynamic Input Naming Mode"'));
assert(source.includes('name="dynamic_naming"'));
assert(source.includes('dynamic_naming:f.dynamic_naming.checked'));
assert(source.includes('paused:!state.settings.paused'));
assert(source.indexOf("Core Options")<source.indexOf("Backup and restore"));
assert(source.indexOf("Backup and restore")<source.indexOf('name="auto_standby_fallback"'));
assert(source.includes('settingsHeading("Dynamic Input")')&&source.includes('root.innerHTML=dynamicInputForm(c)+'));
assert(!source.includes("<details"));
assert(!source.includes('Physical display width'));
assert(!source.includes('f.display_width'));
assert(!source.includes('Input name limit'));
assert(!source.includes('f.name_limit'));
assert(source.includes("Save All Changes','Saves pending edits"));
assert(source.includes("aria-expanded"));
console.log("PASS: per-feature help and hidden internal display width");

const timingFn=source.slice(source.indexOf("function mappedNameLabel("),source.indexOf("function render()"));
vm.runInContext(timingFn+`
const form={elements:{show_original_before_switch:{checked:false},show_display_type_briefly:{checked:false}}};
assert.equal(mappedNameLabel("CODEC"),"Show Audio Codec Name briefly");
assert.equal(mappedNameLabel("LISTENING_MODE"),"Show Listening Mode Name briefly");
bindDisplayTiming(form);
const a=form.elements.show_original_before_switch,b=form.elements.show_display_type_briefly;
a.checked=true;a.onchange();assert(a.checked&&!b.checked);
b.checked=true;b.onchange();assert(b.checked&&!a.checked);
b.checked=false;b.onchange();assert(!a.checked&&!b.checked);
`,context);
assert(source.includes('name="original_name_seconds"'));
assert(source.includes('name="display_type_seconds"'));
assert(source.includes('https://github.com/lamb0985/onkyo-codec-display'));
assert(fs.readFileSync("web/index.html","utf8").includes('https://github.com/lamb0985/onkyo-codec-display'));
console.log("PASS: exclusive display timing options and GitHub links");
vm.runInContext(`
const dimmerMarkup=dimmerControls();
assert(dimmerMarkup.includes("Dimmer integration"));
for(const [key,name] of [["dim00","Bright"],["dim01","Dim"],["dim02","Dark"]]){
 assert(dimmerMarkup.includes('for="wireless-'+key+'">'+name+'</label>'));
 assert(dimmerMarkup.includes('<select id="wireless-'+key+'">'));
 assert.equal((dimmerMarkup.match(/<option /g)||[]).length,63);
}
`,context);

const inputView=source.slice(source.indexOf('if(page==="inputs")'),source.indexOf('if(page==="mappings")'));
for(const view of [inputView,mappingView]){
  assert.equal((view.match(/help\('Actions',/g)||[]).length,1);
  assert(!/data-action="(?:save-input|restore|test|test-map|save-map|delete-map)"[^<]*>[^<]*<\/button>'\+help\(/.test(view));
}
assert(mappingView.includes("Test: previews")&&mappingView.includes("Save: saves")&&mappingView.includes("Delete: removes"));
assert(inputView.includes("Save: saves")&&inputView.includes("Restore: restores")&&inputView.includes("Test: temporarily"));
console.log("PASS: one Actions help per table, no per-row action help");

vm.runInContext(`
const panel=panelMarkup({connected:true,power:"on",display:"<Atmos>",panel_indicators:["DOLBY","HDMI","FL","FR","MUTING"]});
assert(panel.includes('aria-label="Dolby active"'));
assert(!panel.includes('data-indicator="DTS"'));
assert(!panel.includes('data-indicator="SW"'));
assert(panelMarkup({connected:true,power:"on",display:"Atmos-32.0"}).includes('data-unit="dB"'));
assert(panel.includes('class="lamp lit blink" aria-label="MUTING active"'));
assert(panel.includes('&lt;Atmos&gt;'));
assert.equal((panel.match(/class="lamp lit/g)||[]).length,5);
assert(!panelMarkup({connected:false,power:"unknown",display:"stale",panel_indicators:[]}).includes("stale"));
`,context);
const html=fs.readFileSync("web/index.html","utf8"),css=fs.readFileSync("web/style.css","utf8");
assert(html.includes('<div class="profile-controls"><button id="profile-button"'));
assert(html.indexOf('id="logout"')>html.indexOf('id="profile-button"'));
assert(html.includes('id="profile-file" type="file"'));
assert(css.includes('margin:0 auto;align-self:flex-start'));
assert(css.includes('grid-area:account'));
assert(source.includes('canvas.width=canvas.height=96'));
console.log("PASS: status indicator markup and account controls");

vm.runInContext(`
let modeControl=receiverControls({connected:true,power:"on",mode_source:["10","hdmi 1","pcm","48 khz","2.0 ch"],listening_modes:["Stereo","Dolby Surround"],current_listening_mode:"Stereo"},{host:"receiver"});
assert(modeControl.includes('value="Stereo" selected>Stereo'));
assert(modeControl.includes('value="Dolby Surround">Dolby Surround'));
assert(!modeControl.includes('value="Dolby Atmos"'));
assert(modeControl.indexOf('id="receiver-input"')<modeControl.indexOf('id="receiver-mode"'));
const pendingState={connected:true,power:"on",active:"10",control_inputs:{"10":"Volume"},control_pending:true,pending_mode:"Dolby Surround",mode_source:["10","hdmi 1","pcm","48 khz","2.0 ch"],listening_modes:["Stereo","Dolby Surround"],current_listening_mode:"Stereo",listening_mode:"Stereo",display:"Stereo   -32.0"};
const pendingControls=receiverControls(pendingState,{host:"receiver"});
assert(pendingControls.includes('value="10" selected>Volume'));
assert(pendingControls.includes('value="Dolby Surround" selected>Dolby Surround'));
assert(pendingControls.includes('Switching to Dolby Surround'));
assert.equal(dashboardStats(pendingState)[2][1],"Volume");
assert.equal(dashboardStats(pendingState)[1][1],"Stereo");
assert(panelMarkup(pendingState).includes("Stereo   -32.0"));
const initial={...pendingState,control_pending:false,pending_mode:null};
submittingMode={value:"Dolby Surround",source:JSON.stringify(initial.mode_source)};
assert(listeningModeOptions(initial).includes('value="Dolby Surround" selected>'));
assert(listeningModeOptions({...initial,mode_source:["01"]}).includes('value="Stereo" selected>'));
submittingMode=null;
assert(listeningModeOptions(initial).includes('value="Stereo" selected>'));
assert.equal(modeResult({...initial,control_result:"Listening mode not confirmed"}),"Listening mode not confirmed");
let standbyControl=receiverControls({connected:true,power:"standby",listening_mode:"Direct"},{host:"receiver"});
assert(standbyControl.includes('id="receiver-mode" data-source="null" disabled'));
assert(standbyControl.includes('Direct (current)'));
`,context);
assert(source.includes('new EventSource("/api/events")'));
assert(source.includes('if(!streamActive||Date.now()-lastStream>15000)refresh()'));
assert(source.includes('if(document.activeElement===el)continue'));
assert(source.includes('action:"listening-mode",value,source'));
console.log("PASS: source-filtered mode dropdown, current selection, standby and live-update fallback");

vm.runInContext(`
let sentModes=0,observations=[],finishPost;
function updateDashboard(){
  observations.push([listeningModeOptions(state.status),modeResult(state.status),panelMarkup(state.status)]);
}
function post(path,body){
  sentModes++;
  assert.equal(body.value,"Dolby Surround");
  return new Promise(resolve=>{finishPost=resolve});
}
(async()=>{
  state={status:initial,settings:{host:"receiver"}};
  const target={value:"Dolby Surround",dataset:{source:JSON.stringify(initial.mode_source)},blur(){updateDashboard()}};
  const sending=selectMode({target});
  assert.equal(sentModes,1);
  assert(observations[0][0].includes('value="Dolby Surround" selected'));
  assert(observations[0][1].includes("Switching to"));
  assert(observations[0][2].includes("Stereo   -32.0"));
  state.status=pendingState;
  finishPost(true);
  await sending;
  assert(observations.at(-1)[0].includes('value="Dolby Surround" selected'));
  state.status={...initial,control_result:"Listening mode not confirmed"};
  updateDashboard();
  assert(observations.at(-1)[0].includes('value="Stereo" selected'));
  assert.equal(observations.at(-1)[1],"Listening mode not confirmed");
})()
`,context).then(()=>console.log("PASS: immediate selection, blur, pending state and rollback on failure.")).catch(err=>{console.error(err);process.exitCode=1});
