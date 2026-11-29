// Headless checks for the browser FilmEditor with a minimal DOM stub.
// Run with: node tests/test_editor.mjs
import assert from 'node:assert/strict';
import {readFileSync, writeFileSync, rmSync} from 'node:fs';

const root = new URL('../', import.meta.url);
// Materialise a stub for the single browser-only dependency, then load the
// editor source as an ES module from a temporary sibling file.
writeFileSync(new URL('web/bytes.stub.js', root),
    'export function fromBase64(text){return Uint8Array.from(Buffer.from(text,"base64"));}');
const source = readFileSync(new URL('web/retouch.js', root), 'utf8')
    .replace("from './bytes.js'", "from './bytes.stub.js'");
const editorPath = new URL('web/retouch.stub.mjs', root);
writeFileSync(editorPath, source);

class CanvasStub {
    constructor() { this.width = 0; this.height = 0; this.hidden = true; }
    addEventListener() {}
    getContext() {
        return {
            createImageData: (w, h) =>
                ({data: new Uint8ClampedArray(w * h * 4)}),
            putImageData() {}, fillRect() {},
        };
    }
}

const {FilmEditor} = await import(editorPath);
const mask = new Uint8Array([255, 0, 255, 0, 255, 255]); // 3 columns x 2 rows
const plate = {width: 3, height: 2,
    mask: Buffer.from(mask).toString('base64')};
const editor = new FilmEditor(new CanvasStub(), {textContent: ''});
editor.load(plate);
assert.equal(editor.ready, true);
assert.equal(editor.canvas.width, 3);

// Only the three openings can be marked; the cap never exceeds availability.
for (const index of [0, 2, 4, 5]) editor.marks.black.add(index);
assert.equal(editor.marks.black.size, 4);
assert.ok([...editor.marks.black].every(index => mask[index] === 255));

// Fine strokes and holes can share cells with blackable openings.
editor.marks.fine.add(2);
editor.marks.hole.add(5);
const document = editor.document(
    [[1, 1, 1], [1, 1, 1], [1, 1, 1]], 6, 4, 'K');
assert.equal(document.lowThreshold, 6);
assert.equal(document.highThreshold, 4);
assert.equal(document.plate, 'K');
assert.deepEqual(document.weights[1], [1, 1, 1]);
assert.deepEqual(document.fine, [[2, 0]]);
assert.deepEqual(document.holes, [[2, 1]]);
assert.deepEqual(document.blackable, [[0, 0], [2, 0], [1, 1], [2, 1]]);

// Marks are erased by category lookup, independently of the active tool.
editor.setTool('hole');
assert.equal(editor.markedBy(2), 'black');
editor.marks.black.delete(2);
assert.equal(editor.markedBy(2), 'fine');
editor.marks.fine.delete(2);
assert.equal(editor.markedBy(2), null);

// Clearing resets every category.
editor.clear();
assert.equal(editor.marks.black.size + editor.marks.fine.size
    + editor.marks.hole.size, 0);

rmSync(editorPath);
rmSync(new URL('web/bytes.stub.js', root));
console.log('Film editor headless checks passed.');
