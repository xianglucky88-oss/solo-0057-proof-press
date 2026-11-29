import {fromBase64} from './bytes.js';

const COLORS = {black: '#c0392b', fine: '#1f6feb', hole: '#117a37'};
const LABELS = {black: 'blackable', fine: 'fine stroke', hole: 'keep-open hole'};

export class FilmEditor {
    constructor(canvas, count) {
        this.canvas = canvas;
        this.count = count;
        this.width = 0;
        this.height = 0;
        this.mask = new Uint8Array(0);
        this.marks = {black: new Set(), fine: new Set(), hole: new Set()};
        this.tool = 'black';
        this.canvas.addEventListener('click', event => this.click(event));
    }

    get ready() {
        return this.width > 0;
    }

    load(plate) {
        this.width = plate.width;
        this.height = plate.height;
        this.mask = fromBase64(plate.mask);
        this.marks = {black: new Set(), fine: new Set(), hole: new Set()};
        this.canvas.width = this.width;
        this.canvas.height = this.height;
        this.canvas.hidden = false;
        this.draw();
    }

    clear() {
        this.marks = {black: new Set(), fine: new Set(), hole: new Set()};
        if (this.ready) this.draw();
    }

    setTool(tool) {
        this.tool = tool;
    }

    cellAt(event) {
        const rect = this.canvas.getBoundingClientRect();
        const x = Math.floor((event.clientX - rect.left)
            * this.width / rect.width);
        const y = Math.floor((event.clientY - rect.top)
            * this.height / rect.height);
        if (x < 0 || y < 0 || x >= this.width || y >= this.height) return null;
        return y * this.width + x;
    }

    markedBy(index) {
        for (const [tool, set] of Object.entries(this.marks)) {
            if (set.has(index)) return tool;
        }
        return null;
    }

    click(event) {
        if (!this.ready) return;
        const index = this.cellAt(event);
        if (index === null) return;
        const existing = this.markedBy(index);
        if (existing) {
            this.marks[existing].delete(index);
        } else {
            if (!this.mask[index]) return;          // only openings can carry marks
            if (this.tool === 'black'
                && this.marks.black.size >= 16) return;
            this.marks[this.tool].add(index);
        }
        this.draw();
    }

    points(set) {
        return [...set].map(index => [index % this.width, Math.floor(index / this.width)]);
    }

    document(weights, lowThreshold, highThreshold, plate) {
        return {
            plate,
            weights,
            lowThreshold,
            highThreshold,
            blackable: this.points(this.marks.black),
            fine: this.points(this.marks.fine),
            holes: this.points(this.marks.hole),
        };
    }

    draw() {
        const ctx = this.canvas.getContext('2d');
        const image = ctx.createImageData(this.width, this.height);
        for (let index = 0; index < this.mask.length; index += 1) {
            // Film: openings render white, opaque cells render black.
            const tone = this.mask[index] ? 255 : 0;
            image.data[index * 4] = tone;
            image.data[index * 4 + 1] = tone;
            image.data[index * 4 + 2] = tone;
            image.data[index * 4 + 3] = 255;
        }
        ctx.putImageData(image, 0, 0);
        for (const [tool, set] of Object.entries(this.marks)) {
            ctx.fillStyle = COLORS[tool];
            for (const index of set) {
                const x = index % this.width;
                const y = Math.floor(index / this.width);
                ctx.fillRect(x, y, 1, 1);
            }
        }
        this.count.textContent =
            `Blackable ${this.marks.black.size}/16 · fine strokes `
            + `${this.marks.fine.size} · holes ${this.marks.hole.size}`;
    }
}

export function markLabel(tool) {
    return LABELS[tool];
}
