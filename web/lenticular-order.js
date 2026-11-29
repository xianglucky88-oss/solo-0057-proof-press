import {toBase64} from './bytes.js';

const ANGLES = 2;

function number(value, fallback) {
    const parsed = Number(value);
    return Number.isInteger(parsed) ? parsed : fallback;
}

/* Target RGB grids: upload a PNG per angle or paste a flat JSON cell list. */

export async function targetFromFile(file, width, height) {
    if (file.size > 16 * 1024 * 1024) throw new Error('Choose an image under 16 MiB.');
    const bitmap = await createImageBitmap(file);
    try {
        const canvas = document.createElement('canvas');
        canvas.width = width;
        canvas.height = height;
        const ctx = canvas.getContext('2d');
        ctx.drawImage(bitmap, 0, 0, width, height);
        const data = ctx.getImageData(0, 0, width, height).data;
        const cells = [];
        for (let i = 0; i < width * height; i += 1) {
            cells.push([data[i * 4], data[i * 4 + 1], data[i * 4 + 2]]);
        }
        return cells;
    } finally {
        bitmap.close();
    }
}

function parseTargetText(text, cellCount) {
    const values = JSON.parse(text);
    if (!Array.isArray(values) || values.length !== cellCount) {
        throw new Error(`Target needs ${cellCount} RGB triples.`);
    }
    return values.map((triple) => {
        if (!Array.isArray(triple) || triple.length !== 3
            || triple.some((v) => !Number.isInteger(v) || v < 0 || v > 255)) {
            throw new Error('Target entries must be integer RGB triples.');
        }
        return triple.map(Number);
    });
}

/* Sampling tables: one JSON array per angle, one entry per target cell. */

function parseSamples(text, width, height) {
    const table = JSON.parse(text);
    const cellCount = width * height;
    if (!Array.isArray(table) || table.length !== cellCount) {
        throw new Error(`Sampling table needs ${cellCount} cell entries.`);
    }
    return table.map((entries, index) => {
        if (!Array.isArray(entries) || entries.length < 1 || entries.length > 5) {
            throw new Error(`Cell ${index} needs 1-5 samples.`);
        }
        const tx = index % width;
        const ty = Math.floor(index / width);
        const seen = new Set();
        return entries.map((entry) => {
            const x = number(entry.x, NaN);
            const y = number(entry.y, NaN);
            const weight = number(entry.weight, NaN);
            if (![x, y, weight].every(Number.isInteger)) {
                throw new Error(`Cell ${index} samples need integer x, y, weight.`);
            }
            if (weight < 1 || weight > 16) {
                throw new Error(`Cell ${index} weights must be 1-16.`);
            }
            if (Math.max(Math.abs(x - tx), Math.abs(y - ty)) > 1) {
                throw new Error(`Cell ${index} sample leaves its 3×3 window.`);
            }
            const key = `${x},${y}`;
            if (seen.has(key)) throw new Error(`Cell ${index} repeats a position.`);
            seen.add(key);
            return {x, y, weight};
        });
    });
}

function defaultSamples(width, height) {
    // Each target cell samples its own registered position at equal weight.
    const table = [];
    for (let y = 0; y < height; y += 1) {
        for (let x = 0; x < width; x += 1) {
            table.push([{x, y, weight: 1}]);
        }
    }
    return table;
}

function readTolerance(form, cellCount) {
    const mode = form.elements['tolMode'].value;
    const single = [
        number(form.elements['tolR'].value, 0),
        number(form.elements['tolG'].value, 0),
        number(form.elements['tolB'].value, 0),
    ];
    if (single.some((v) => v < 0 || v > 255)) {
        throw new Error('Tolerance must be between 0 and 255.');
    }
    if (mode === 'single') return single;
    const perCell = JSON.parse(form.elements['tolGrid'].value);
    if (!Array.isArray(perCell) || perCell.length !== cellCount) {
        throw new Error(`Per-cell tolerance needs ${cellCount} triples.`);
    }
    return perCell.map((triple) => {
        if (!Array.isArray(triple) || triple.length !== 3
            || triple.some((v) => !Number.isInteger(v) || v < 0 || v > 255)) {
            throw new Error('Tolerance entries must be integer channel triples.');
        }
        return triple.map(Number);
    });
}

export async function buildOrder(state, form) {
    const width = number(form.elements['width'].value, NaN);
    const height = number(form.elements['height'].value, NaN);
    if (![width, height].every((v) => Number.isInteger(v) && v >= 1 && v <= 512)) {
        throw new Error('Sheet width and height must be integers from 1 to 512.');
    }
    const cellCount = width * height;
    const offset = [
        number(form.elements['offsetX'].value, 0),
        number(form.elements['offsetY'].value, 0),
    ];
    const tolerance = readTolerance(form, cellCount);
    const angles = [];
    for (let angle = 0; angle < ANGLES; angle += 1) {
        const targetText = state.targets[angle];
        const samplesText = state.samples[angle];
        let target;
        if (targetText instanceof File) {
            target = await targetFromFile(targetText, width, height);
        } else if (typeof targetText === 'string' && targetText.trim()) {
            target = parseTargetText(targetText, cellCount);
        } else {
            throw new Error(`Angle ${angle + 1} needs a target image or RGB list.`);
        }
        const samples = samplesText && samplesText.trim()
            ? parseSamples(samplesText, width, height)
            : defaultSamples(width, height);
        angles.push({target, samples, tolerance});
    }
    const order = {
        width,
        height,
        paper: form.elements['paper'].value,
        offset,
        angles,
    };
    if (state.plateBytes) {
        order.plate = toBase64(state.plateBytes);
    }
    return order;
}
