// Node-side check of the plate decode algorithm used by lenticular-plate.js.
// Browsers supply DecompressionStream/Response natively; here zlib stands in.
import { readFileSync } from 'node:fs';
import zlib from 'node:zlib';

function u32(bytes, o) {
  return (bytes[o] << 24 | bytes[o + 1] << 16 | bytes[o + 2] << 8 | bytes[o + 3]) >>> 0;
}
function paeth(a, b, c) {
  const p = a + b - c;
  const pa = Math.abs(p - a), pb = Math.abs(p - b), pc = Math.abs(p - c);
  return pa <= pb && pa <= pc ? a : (pb <= pc ? b : c);
}
function decode(path, width, height) {
  const bytes = readFileSync(path);
  let o = 8, bitDepth, colorType, wp = 0, hp = 0;
  const idat = [];
  while (o < bytes.length) {
    const len = u32(bytes, o);
    const kind = bytes.slice(o + 4, o + 8).toString();
    const start = o + 8;
    if (kind === 'IHDR') { wp = u32(bytes, start); hp = u32(bytes, start + 4); bitDepth = bytes[start + 8]; colorType = bytes[start + 9]; }
    if (kind === 'IDAT') idat.push(bytes.subarray(start, start + len));
    if (kind === 'IEND') break;
    o = start + len + 4;
  }
  if (bitDepth !== 8 || (colorType !== 0 && colorType !== 2)) throw new Error('unsupported');
  if (wp !== width || hp !== height) throw new Error(`size ${wp}x${hp} != ${width}x${height}`);
  const channels = colorType === 0 ? 1 : 3;
  const raw = zlib.inflateSync(Buffer.concat(idat));
  const stride = wp * channels;
  const pixels = new Uint8Array(stride * hp);
  let s = 0;
  for (let y = 0; y < hp; y++) {
    const filter = raw[s++];
    const row = y * stride, prev = row - stride;
    for (let x = 0; x < stride; x++) {
      const cur = raw[s++];
      const left = x >= channels ? pixels[row + x - channels] : 0;
      const up = y > 0 ? pixels[prev + x] : 0;
      const ul = y > 0 && x >= channels ? pixels[prev + x - channels] : 0;
      let v;
      if (filter === 0) v = cur;
      else if (filter === 1) v = cur + left;
      else if (filter === 2) v = cur + up;
      else if (filter === 3) v = cur + ((left + up) >> 1);
      else v = cur + paeth(left, up, ul);
      pixels[row + x] = v & 255;
    }
  }
  return new Uint8Array(wp * hp).map((_, i) => (pixels[i] < 128 ? 1 : 0));
}

const decoded = decode('/tmp/plate.png', 10, 8);
const expected = [...readFileSync('/tmp/plate.bin')];
const ok = JSON.stringify([...decoded]) === JSON.stringify(expected);
console.log('PNG decode cells', decoded.length, 'matches exported binary:', ok);
if (!ok) process.exit(1);
try { decode('/tmp/plate.png', 9, 8); console.log('FAIL: size mismatch not caught'); process.exit(1); }
catch (e) { console.log('size mismatch rejected:', e.message); }
console.log('Plate decode algorithm verified.');
