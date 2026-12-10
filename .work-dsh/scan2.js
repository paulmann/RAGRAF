const fs = require('node:fs');
const zlib = require('node:zlib');
const file = process.argv[2];
const buf = fs.readFileSync(file);
const chunks = [];
const dec = zlib.createZstdDecompress();
dec.on('data', c => chunks.push(c));
dec.on('error', e => { console.log('STREAM_ERR', e.message); });
dec.on('end', () => {
  const text = Buffer.concat(chunks).toString('utf8');
  console.log('chars', text.length, 'lines', text.split('\n').length);
  const hits = text.split('\n').filter(l => /instruction budget|omitted/i.test(l));
  console.log('budget hits', hits.length);
  for (const h of hits.slice(0, 5)) console.log(' -', h.slice(0, 320));
});
dec.end(buf);
