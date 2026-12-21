const fs = require("fs"), vm = require("vm"), assert = require("assert");
const source = fs.readFileSync("web/app.js", "utf8").split("function toast(")[0];
const context = vm.createContext({assert, document:{querySelector(){}}, toast:()=>{}});
vm.runInContext(source + `
state={settings:{name_limit:10}};
assert.equal(glyphLength("[DD] Atmos"),8);
assert.equal(glyphLength(String.fromCharCode(18,19)+" Atmos"),8);
const field={value:"Atmos",focus(){},setSelectionRange(){},closest(){return null}};
insertGlyph(field);assert.equal(field.value,"[DD] Atmos");
field.value="Dolby Surr";insertGlyph(field);assert.equal(field.value,"[DD] Surr");
field.value="1234567890";insertGlyph(field);assert.equal(field.value,"1234567890");
insertGlyph(field);assert.equal(field.value,"1234567890");
`, context);
console.log("PASS: Dolby glyph picker and character count");
