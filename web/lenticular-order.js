// Builds the work order document from form state and decoded assets.
import {decodeGrid, readJsonFile} from './lenticular-util.js';

function parseRgb(text, label) {
    const parts = text.split(',').map(value => Number(value.trim()));
    if (parts.length !== 3 || parts.some(value => !Number.isInteger(value) || value < 0 || value > 255)) {
        throw new Error(`${label} 需要三个 0–255 的整数，例如 248,246,240。`);
    }
    return parts;
}

export async function buildOrder(form, loaded = null) {
    const width = Number(form.width.value);
    const height = Number(form.height.value);
    const cells = width * height;
    const defaultTolerance = Number(form.tolerance.value);
    const order = {
        width, height,
        paper: parseRgb(form.paper.value, '纸基 RGB'),
        ink: parseRgb(form.ink.value, '黑墨 RGB'),
        offset: [Number(form.dx.value), Number(form.dy.value)],
        angles: [],
    };
    for (let angle = 0; angle < 2; angle += 1) {
        const targetFile = form[`target${angle}`].files[0];
        const samplesFile = form[`samples${angle}`].files[0];
        const toleranceFile = form[`tolerance${angle}`].files[0];
        const fallback = loaded && loaded.angles[angle];

        // File inputs override whatever the loaded order carries; when they are
        // left empty we keep reusing the loaded order's data unchanged.
        let target;
        if (targetFile) target = await decodeGrid(targetFile, width, height);
        else if (fallback && loaded.width === width && loaded.height === height) {
            target = fallback.target;
        } else {
            throw new Error(`请为角度${angle === 0 ? '一' : '二'}选择目标图。`);
        }

        let samples;
        if (samplesFile) samples = await readJsonFile(samplesFile);
        else if (fallback && loaded.width === width && loaded.height === height) {
            samples = fallback.samples;
        } else {
            throw new Error(`请为角度${angle === 0 ? '一' : '二'}选择采样表 JSON。`);
        }

        let tolerance = defaultTolerance;
        if (toleranceFile) {
            const rgb = await decodeGrid(toleranceFile, width, height);
            tolerance = [];
            for (let i = 0; i < cells; i += 1) {
                tolerance.push(rgb[i * 3], rgb[i * 3 + 1], rgb[i * 3 + 2]);
            }
        } else if (fallback) {
            tolerance = fallback.tolerance;
        }
        order.angles.push({target, tolerance, samples});
    }
    return order;
}

// Fill the form fields (not file inputs) from an imported or demo document.
export function fillForm(form, order) {
    form.width.value = order.width;
    form.height.value = order.height;
    form.dx.value = order.offset[0];
    form.dy.value = order.offset[1];
    form.paper.value = order.paper.join(',');
    form.ink.value = order.ink.join(',');
    const first = order.angles[0];
    if (typeof first.tolerance === 'number') form.tolerance.value = first.tolerance;
    else if (Array.isArray(first.tolerance) && first.tolerance.length === 3) {
        form.tolerance.value = first.tolerance[0];
    } else {
        form.tolerance.value = 5;
    }
}
