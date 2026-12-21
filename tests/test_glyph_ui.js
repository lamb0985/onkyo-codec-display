const fs=require("fs"),vm=require("vm"),assert=require("assert");
const source=fs.readFileSync("web/app.js","utf8");
assert(!source.includes("Insert Dolby logo"));
assert(!source.includes("insertGlyph"));
const context=vm.createContext({assert,document:{querySelector(){}}});
vm.runInContext(source.split("function toast(")[0]+`
assert.equal(displayText(String.fromCharCode(18,19)+" Atmos"),"DD Atmos");
assert.equal(displayText("[DD] Atmos"),"[DD] Atmos");
`,context);
console.log("PASS: unsafe glyph insertion removed; legacy readback safely rendered");

vm.runInContext(`
assert.equal(countLabel("Stereo   "),6);
assert.equal(countLabel("All Stereo"),10);
drafts.listening_modes.set("Stereo","New");
drafts.audio_codecs.set("PCM","PCM test");
assert.equal(pending().listening_modes.Stereo,"New");
assert.equal(pending().audio_codecs.PCM,"PCM test");
`,context);
const mappingView=source.slice(source.indexOf('if(page==="mappings")'),source.indexOf('if(page==="settings")'));
assert(mappingView.indexOf("<th>Factory Name</th>") < mappingView.indexOf("<th>Custom Name</th>"));
assert(mappingView.indexOf("<th>Custom Name</th>") < mappingView.indexOf("<th>Characters</th>"));
assert(mappingView.indexOf('test-map') < mappingView.indexOf('save-map'));
assert(mappingView.indexOf('save-map') < mappingView.indexOf('delete-map'));
assert(mappingView.indexOf('Add Padding to Names</label>') < mappingView.indexOf('Save All Changes</button>'));
assert(mappingView.includes('Restore Defaults</button>'));
console.log("PASS: mapping controls and cross-category drafts");

assert(source.includes("s.test_active"));
assert(source.includes("updateHeader();if(force"));
assert(source.includes("seq!==refreshSequence"));
console.log("PASS: temporary test control and status updates");
