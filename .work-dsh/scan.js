const fs = require('node:fs');
const zlib = require('node:zlib');
const file = process.argv[2];
const buf = fs.readFileSync(file);
const out = [];
let rest = buf, frames = 0;
// Multi-frame: декодируем кадр за кадром, пока данные не кончатся.
while (rest.length > 4) {
  try {
    const d = zlib.zstdDecompressSync(rest);
    out.push(d.toString('utf8'));
    frames++;
    break;
  } catch (e) { console.log('fail at frame', frames, e.message); break; }
}
const text = out.join('');
console.log('frames', frames, 'chars', text.length);
console.log('HEAD:', text.slice(0, 300).replace(/\n/g, ' | '));
const hits = text.split('\n').filter(l => /instruction budget|omitted/i.test(l));
console.log('budget hits', hits.length);
for (const h of hits.slice(0, 6)) console.log(' -', h.slice(0, 300));
