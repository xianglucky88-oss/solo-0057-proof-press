import { toBase64 } from './bytes.js';

const PLATES = ['W', 'C', 'M', 'Y', 'K'];
const COLOR_PLATES = ['C', 'M', 'Y', 'K'];
const MAX_COLORS = 16;

let labelMap = { width: 0, height: 0, labels: new Uint8Array(0) };

export function currentLabels() {
    return labelMap;
}

function triple(fields, prefix) {
    return ['r', 'g', 'b'].map(channel => fields.get(prefix + channel)).map(Number);
}

function integerList(fields, plate) {
    const amounts = [];
    for (const slot of [1, 2]) {
        const raw = fields.get(`lvl${plate}${slot}`);
        if (raw !== null && raw.trim() !== '') amounts.push(Number(raw));
    }
    return amounts;
}

function readColorRows() {
    const rows = [...document.querySelectorAll('#film-colors tbody tr')];
    return rows.map(row => {
        const fields = row.querySelectorAll('input');
        const value = index => Number(fields[index].value);
        return {
            label: Number(row.dataset.label),
            targetA: [value(0), value(1), value(2)],
            toleranceA: value(3),
            targetB: [value(4), value(5), value(6)],
            toleranceB: value(7),
        };
    });
}

export function filmPayload() {
    if (!labelMap.width || !labelMap.height) {
        throw new Error('Load a label map before running the job.');
    }
    const fields = new FormData(document.getElementById('film-settings'));
    const used = new Set(labelMap.labels);
    used.delete(0);
    const colors = readColorRows().filter(color => used.has(color.label));
    if (!colors.length) throw new Error('Label map has no color pixels (only clear film).');
    const levels = {};
    for (const plate of COLOR_PLATES) levels[plate] = integerList(fields, plate);
    const offsets = PLATES.map(plate => [Number(fields.get(`off${plate}x`)), Number(fields.get(`off${plate}y`))]);
    return {
        width: labelMap.width,
        height: labelMap.height,
        labels: toBase64(labelMap.labels),
        baseA: triple(fields, 'baseA'),
        baseB: triple(fields, 'baseB'),
        white: triple(fields, 'white'),
        colors,
        levels,
        offsets,
    };
}

function rgbCells(values, tolerance) {
    return values.map(value => `<input type="number" min="0" max="255" value="${value}" required>`).join('')
        + `<input type="number" min="0" max="255" value="${tolerance}" required>`;
}

function colorRow(color) {
    const row = document.createElement('tr');
    row.dataset.label = color.label;
    row.innerHTML = `<th scope="row">${color.label}</th>`
        + rgbCells(color.targetA, color.toleranceA)
        + rgbCells(color.targetB, color.toleranceB);
    return row;
}

export function setColorRows(colors) {
    const body = document.querySelector('#film-colors tbody');
    body.replaceChildren(...colors.map(colorRow));
}

export function rebuildColorRows(defaultColor) {
    const used = [...new Set(labelMap.labels)].filter(label => label !== 0).sort((a, b) => a - b);
    if (used.length > MAX_COLORS) {
        throw new Error(`Label map uses ${used.length} color numbers; at most ${MAX_COLORS} are allowed.`);
    }
    const previous = new Map(readColorRows().map(color => [color.label, color]));
    setColorRows(used.map(label => previous.get(label) ?? {
        label,
        targetA: defaultColor.targetA, toleranceA: defaultColor.toleranceA,
        targetB: defaultColor.targetB, toleranceB: defaultColor.toleranceB,
    }));
    return used;
}

export function setLabelMap(width, height, labels) {
    labelMap = { width, height, labels: new Uint8Array(labels) };
}

export function fillForm(job) {
    const fields = document.getElementById('film-settings');
    const assign = (name, value) => { const input = fields.elements[name]; if (input) input.value = value; };
    const putTriple = (prefix, values) => ['r', 'g', 'b'].forEach((channel, index) => assign(prefix + channel, values[index]));
    putTriple('baseA', job.baseA);
    putTriple('baseB', job.baseB);
    putTriple('white', job.white);
    for (const plate of COLOR_PLATES) {
        const amounts = job.levels[plate] ?? [];
        assign(`lvl${plate}1`, amounts[0] ?? '');
        assign(`lvl${plate}2`, amounts[1] ?? '');
    }
    PLATES.forEach((plate, index) => {
        assign(`off${plate}x`, job.offsets[index][0]);
        assign(`off${plate}y`, job.offsets[index][1]);
    });
    setColorRows(job.colors);
}
