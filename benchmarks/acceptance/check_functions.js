// Only receives functions produced by the local engine from fixed, synthetic fixtures.
// No untrusted source inputs or host functions are exposed to the context.
'use strict';
const vm = require('node:vm');
const readline = require('node:readline');
const assert = require('node:assert/strict');
const input = readline.createInterface({input: process.stdin});
for (const token of ['uncaughtException','unhandledRejection']) {
  process.on(token, () => process.exit(1));
}
input.on('line', (line) => {
  try {
    const [code,name,pairs] = JSON.parse(line);
    // A requested identifier such as 'process' is legitimate at the declaration.
    // Keep rejecting references to environment globals anywhere in the function body.
    const body = code.replace(/^function [a-zA-Z_]\w*\(/, '(');
    if (!/^[a-zA-Z_]\w*$/.test(name) || code.length > 12000 || /\b(import|require|process|eval|constructor|prototype|__proto__)\b/.test(body)) throw Error('not a test function');
    const args = JSON.stringify(pairs.map(([a])=>a));
    const actual = JSON.parse(vm.runInNewContext(
      '"use strict";\n'+code+'\n;JSON.stringify('+args+'.map(xs => '+name+'(...xs)))',Object.create(null),
      {timeout:200,contextCodeGeneration:{strings:false,wasm:false}}));
    for (let i=0; i<pairs.length; i++) {
      const expected = pairs[i][1];
      if (typeof expected === "number" && typeof actual[i] === "number" &&
          Math.abs(expected-actual[i]) < 1e-8 * Math.max(1,Math.abs(expected))) continue;
      assert.deepStrictEqual(actual[i],expected);
    }
    console.log("pass");
  } catch (e) {
    console.log('miss '+String(e).slice(0,200).replace(/[\r\n]/g, ' '));
  }
});
