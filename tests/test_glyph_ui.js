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
