// Tokenises dialogs with the TextMate grammar (vscode-textmate + oniguruma
// when installed) and checks the scopes the grammar is supposed to give.
// Usage: node test.js   (run `npm install vscode-textmate vscode-oniguruma` first)
const fs = require('fs'), path = require('path');
const vsctm = require('vscode-textmate'), onig = require('vscode-oniguruma');
const wasm = fs.readFileSync(require.resolve('vscode-oniguruma/release/onig.wasm')).buffer;
const lib = onig.loadWASM(wasm).then(() => ({
  createOnigScanner: (p) => new onig.OnigScanner(p),
  createOnigString: (s) => new onig.OnigString(s),
}));
const registry = new vsctm.Registry({
  onigLib: lib,
  loadGrammar: async (scope) => scope === 'source.libero'
    ? vsctm.parseRawGrammar(fs.readFileSync(path.join(__dirname, 'syntaxes/libero.tmLanguage.json'), 'utf8'), 'x.json')
    : null,
});
const want = [
  ['! note', 'comment.line.exclamation.libero'],
  ['-source=turnstile', 'meta.preprocessor.option.libero'],
  ['Locked:', 'entity.name.type.state.libero'],
  ['    (--) Coin   -> Unlocked', 'constant.other.event-number.libero'],
  ['    (--) Coin   -> Unlocked', 'keyword.operator.next-state.libero'],
  ['          + Count-Coin', 'entity.name.function.module.libero'],
  ['    <Parent>', 'entity.other.inherited-class.superstate.libero'],
];
registry.loadGrammar('source.libero').then((g) => {
  let bad = 0;
  for (const [line, scope] of want) {
    const toks = g.tokenizeLine(line).tokens;
    const ok = toks.some((t) => t.scopes.includes(scope));
    if (!ok) { bad++; console.log('FAIL', JSON.stringify(line), 'lacks', scope); }
  }
  // '->' must not be an option line
  const t = g.tokenizeLine('    (--) Go -> X').tokens;
  if (t.some((x) => x.scopes.includes('meta.preprocessor.option.libero'))) { bad++; console.log('FAIL -> read as option'); }
  console.log(bad ? 'vscode grammar FAILED' : 'vscode grammar ok');
  process.exit(bad ? 1 : 0);
});
