// Build-time syntax highlighting for <rh-code-block highlighting="prerendered" language="...">.
// rh-code-block's client highlighter only knows a few languages (no Python), so we tokenize with
// prism-esm here and emit the <pre><code> markup the element styles with the RHDS Prism theme.
// Usage: node prerender.mjs in.html out.html
import { readFileSync, writeFileSync } from 'node:fs';
import { Prism } from 'prism-esm';

const [, , src, dst] = process.argv;
const prism = new Prism({ manual: true });
const decode = s => s.replace(/&lt;/g, '<').replace(/&gt;/g, '>').replace(/&amp;/g, '&');

const block = /(<rh-code-block\b[^>]*highlighting="prerendered"[^>]*language="([\w-]+)"[^>]*>\s*)<script type="text\/plain">([\s\S]*?)<\/script>/g;
const html = readFileSync(src, 'utf8');
const langs = new Set([...html.matchAll(block)].map(m => m[2]));
for (const lang of langs) {
  (await import(`prism-esm/components/prism-${lang}.js`)).loader(prism);
}
let n = 0;
const out = html.replace(block, (_, open, lang, code) => {
  n++;
  const tokens = prism.highlight(decode(code), prism.languages[lang], lang);
  return `${open}<pre class="language-${lang}"><code class="language-${lang}">${tokens}</code></pre>`;
});
writeFileSync(dst, out);
console.log(`prerendered ${n} code block(s): ${[...langs].join(', ')}`);
