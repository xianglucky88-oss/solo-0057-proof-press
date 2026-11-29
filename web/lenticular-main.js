import {download} from './download.js';
import {fromBase64, toBase64} from './bytes.js';
import {buildOrder} from './lenticular-order.js';
import {postLenticular} from './lenticular-request.js';

const $ = (id) => document.getElementById(id);
const ANGLE_LABELS = ['角度一', '角度二'];
const state = {
    targets: [null, null],
    samples: ['', ''],
    plateBytes: null,
};
let result;
let lastDownloadable;
let controller;

function setStatus(text, isError = false) {
    const node = $('status');
    node.textContent = text;
    node.style.color = isError ? '#8a1f2d' : '';
}

function buildAngleInputs() {
    const holder = $('angleBoxes');
    holder.replaceChildren();
    ANGLE_LABELS.forEach((label, angle) => {
        const fieldset = document.createElement('fieldset');
        fieldset.innerHTML = `<legend>${label}</legend>`;
        const targetLabel = document.createElement('label');
        targetLabel.textContent = '目标 RGB 图（PNG，按纸面格数）';
        const targetFile = document.createElement('input');
        targetFile.type = 'file';
        targetFile.accept = 'image/png,image/*';
        targetFile.addEventListener('change', () => {
            state.targets[angle] = targetFile.files[0] || null;
        });
        targetLabel.append(targetFile);
        const jsonLabel = document.createElement('label');
        jsonLabel.textContent = '目标 RGB 三元组 JSON（与图片二选一）';
        const targetText = document.createElement('textarea');
        targetText.rows = 2;
        targetText.placeholder = '[[r,g,b], ...] 每格一个';
        targetText.addEventListener('change', () => {
            state.targets[angle] = targetText.value;
        });
        jsonLabel.append(targetText);
        const sampleLabel = document.createElement('label');
        sampleLabel.textContent = '采样表 JSON（留空＝每格自采权重 1）';
        const sampleText = document.createElement('textarea');
        sampleText.rows = 3;
        sampleText.placeholder = '[ [{x,y,weight}, ...], ... ] 每格 1-5 点，3×3 内，权重 1-16';
        sampleText.addEventListener('change', () => {
            state.samples[angle] = sampleText.value;
        });
        sampleLabel.append(sampleText);
        fieldset.append(targetLabel, jsonLabel, sampleLabel);
        holder.append(fieldset);
    });
}

function renderReadings() {
    const readings = $('readings');
    readings.replaceChildren();
    if (!result) return;
    result.angles.forEach((report, angle) => {
        const row = document.createElement('p');
        const head = `${ANGLE_LABELS[angle]}：${report.pass ? '全部在允差内' : `${report.failures.length} 格超差`}`;
        row.textContent = head;
        row.style.color = report.pass ? '#2c6b3f' : '#8a1f2d';
        readings.append(row);
        report.failures.slice(0, 12).forEach((failure) => {
            const detail = document.createElement('p');
            const [x, y] = failure.cell;
            const channels = failure.channels
                .map((c, i) => `${'RGB'[i]} ${c.observed}/${c.target}±${c.tolerance}`)
                .join(' · ');
            detail.textContent = `  超差格 (${x},${y})：${channels}`;
            readings.append(detail);
        });
        if (report.failures.length > 12) {
            const more = document.createElement('p');
            more.textContent = `  其余 ${report.failures.length - 12} 格见工单响应。`;
            readings.append(more);
        }
    });
}

function showView() {
    const view = $('view').value;
    const image = $('image');
    if (!result) {
        image.hidden = true;
        image.removeAttribute('src');
        return;
    }
    image.src = `data:image/png;base64,${result.images[view]}`;
    image.hidden = false;
    const names = {plate: '套准前黑版', proof0: '角度一校样', proof1: '角度二校样'};
    image.alt = names[view];
}

function reflectResult(data) {
    result = data;
    lastDownloadable = data;
    $('save').disabled = $('bundle').disabled = !data;
    $('summary').textContent = data
        ? `模式：${data.solved ? '求解最优黑版' : '导入版校样'} · 黑格数 ${data.inkCells} · `
          + `整体 ${data.pass ? '合格' : '不合格'}`
        : '';
    renderReadings();
    showView();
}

async function run() {
    controller?.abort();
    const pending = new AbortController();
    controller = pending;
    setStatus(state.plateBytes ? '正在对导入版打样…' : '正在求解最少黑格黑版…');
    try {
        const order = await buildOrder(state, $('orderForm'));
        const data = await postLenticular(order, pending.signal);
        if (pending.signal.aborted) return;
        reflectResult(data);
        setStatus(data.pass ? '校样合格。' : '校样完成，但存在超差图格。', !data.pass);
    } catch (error) {
        if (pending.signal.aborted) return;
        setStatus(error.message, true);
    }
}

$('orderForm').addEventListener('submit', (event) => {
    event.preventDefault();
    run();
});
$('view').addEventListener('change', showView);
$('orderForm').elements['tolMode'].addEventListener('change', (event) => {
    const perCell = event.target.value === 'grid';
    $('singleTol').hidden = perCell;
    $('gridTolWrap').hidden = !perCell;
});
$('plateFile').addEventListener('change', async (event) => {
    const file = event.target.files[0];
    if (!file) return;
    state.plateBytes = new Uint8Array(await file.arrayBuffer());
    $('clearPlate').disabled = false;
    setStatus(`已载入导入版 ${file.name}，点击求解 / 校样。`);
});
$('clearPlate').addEventListener('click', () => {
    state.plateBytes = null;
    $('plateFile').value = '';
    $('clearPlate').disabled = true;
    setStatus('已恢复求解模式。');
});
$('save').addEventListener('click', () => {
    const view = $('view').value;
    download(lastDownloadable.images[view], 'image/png', `lenticular-${view}.png`);
});
$('bundle').addEventListener('click', () => {
    download(lastDownloadable.zip, 'application/zip', 'lenticular-proofs.zip');
});
$('exportOrder').addEventListener('click', async () => {
    try {
        const order = await buildOrder(state, $('orderForm'));
        delete order.plate;
        const bytes = new TextEncoder().encode(JSON.stringify(order, null, 2));
        download(toBase64(bytes), 'application/json', 'lenticular-order.json');
    } catch (error) {
        setStatus(error.message, true);
    }
});
$('orderFile').addEventListener('change', async (event) => {
    const file = event.target.files[0];
    if (!file) return;
    try {
        const order = JSON.parse(new TextDecoder().decode(await file.arrayBuffer()));
        if (!order || !Array.isArray(order.angles) || order.angles.length !== 2) {
            throw new Error('工单必须包含两个角度。');
        }
        if (!Array.isArray(order.offset) || order.offset.length !== 2) {
            throw new Error('工单偏移必须是两个整数。');
        }
        const form = $('orderForm');
        form.elements['width'].value = order.width;
        form.elements['height'].value = order.height;
        form.elements['paper'].value = order.paper;
        form.elements['offsetX'].value = order.offset[0];
        form.elements['offsetY'].value = order.offset[1];
        const perCell = Array.isArray(order.angles[0].tolerance[0]);
        form.elements['tolMode'].value = perCell ? 'grid' : 'single';
        $('singleTol').hidden = perCell;
        $('gridTolWrap').hidden = !perCell;
        if (perCell) {
            form.elements['tolGrid'].value = JSON.stringify(order.angles[0].tolerance);
        } else {
            const [r, g, b] = order.angles[0].tolerance;
            form.elements['tolR'].value = r;
            form.elements['tolG'].value = g;
            form.elements['tolB'].value = b;
        }
        order.angles.forEach((angle, index) => {
            state.targets[index] = JSON.stringify(angle.target);
            state.samples[index] = JSON.stringify(angle.samples);
        });
        const textareas = $('angleBoxes').querySelectorAll('textarea');
        order.angles.forEach((angle, index) => {
            textareas[index * 2].value = JSON.stringify(angle.target);
            textareas[index * 2 + 1].value = JSON.stringify(angle.samples);
        });
        setStatus('已导入工单，点击求解 / 校样。');
    } catch (error) {
        setStatus(`工单导入失败：${error.message}`, true);
    }
});

buildAngleInputs();
setStatus('填写工单后求解黑版。');
