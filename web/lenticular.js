import {fetchDemo, gradeOrder, solveOrder} from './lenticular-api.js';
import {buildOrder, fillForm} from './lenticular-order.js';
import {fromBase64, downloadBytes, readJsonFile} from './lenticular-util.js';
import {decodePlateFile} from './lenticular-plate.js';
import {buildZip} from './lenticular-zip.js';

const $ = id => document.getElementById(id);
const setStatus = text => { $('status').textContent = text; };
const STORAGE_KEY = 'lenticular.lastPlate';

let order = null;
let result = null;       // last successful (passing or graded) result kept for download
let busy = false;

function showImage(imgId, base64) {
    const img = $(imgId);
    if (base64) img.src = `data:image/png;base64,${base64}`;
    else img.removeAttribute('src');
    img.hidden = !base64;
}

function renderResult(data) {
    result = data;
    showImage('img-angle0', data.images.angle0);
    showImage('img-angle0-marked', data.images['angle0-marked']);
    showImage('img-angle1', data.images.angle1);
    showImage('img-angle1-marked', data.images['angle1-marked']);
    showImage('img-plate', data.images.plate);
    $('save-plate').disabled = $('save-proofs').disabled = false;
    renderReadings(data);
    persistPlate(data);
}

function renderReadings(data) {
    const box = $('readings');
    box.replaceChildren();
    const summary = document.createElement('p');
    const total = data.reports.reduce((sum, report) => sum + report.failures, 0);
    const label = total === 0 ? '合格' : `超差 ${total} 格`;
    summary.innerHTML = `黑格数 <strong>${data.black}</strong> · 状态 <span class="badge ${total === 0 ? 'ok' : 'bad'}">${label}</span>`;
    if (data.solver) {
        summary.append(` · 搜索节点 ${data.solver.nodes} · 连通分量 ${data.solver.components}`);
    }
    box.append(summary);
    data.reports.forEach((report, angleIndex) => {
        const title = document.createElement('p');
        const cls = report.failures === 0 ? 'pass' : 'fail';
        title.className = cls;
        title.textContent = `角度${angleIndex === 0 ? '一' : '二'}：${report.failures === 0 ? '全部在容差内' : `${report.failures} 格超差，最大超出 ${report.maximum_gap}`}`;
        box.append(title);
        const failures = report.cells.map((cell, index) => ({cell, index})).filter(item => !item.cell.ok);
        if (failures.length) {
            const table = document.createElement('table');
            table.className = 'cell-table';
            table.innerHTML = '<thead><tr><th>格号</th><th>实测 RGB</th><th>目标 RGB</th><th>容差</th></tr></thead>';
            const body = document.createElement('tbody');
            for (const {cell, index} of failures.slice(0, 12)) {
                const row = document.createElement('tr');
                row.innerHTML = `<td>${index}</td><td>${cell.observed.join(',')}</td>`
                    + `<td>${cell.target.join(',')}</td><td>${cell.tolerance.join(',')}</td>`;
                body.append(row);
            }
            table.append(body);
            box.append(table);
            if (failures.length > 12) {
                const more = document.createElement('p');
                more.className = 'hint';
                more.textContent = `仅显示前 12 个超差格，共 ${failures.length} 个。`;
                box.append(more);
            }
        }
    });
}

function persistPlate(data) {
    try {
        localStorage.setItem(STORAGE_KEY, JSON.stringify({
            grid: data.grid,
            plate: data.images.plate,
            black: data.black,
        }));
    } catch { /* storage may be unavailable; downloads still work this session */ }
}

function clearViews() {
    ['img-angle0', 'img-angle0-marked', 'img-angle1', 'img-angle1-marked', 'img-plate']
        .forEach(id => showImage(id, null));
    $('save-plate').disabled = $('save-proofs').disabled = true;
    $('readings').replaceChildren();
}

async function runSolve() {
    if (busy) return;
    busy = true;
    setStatus('正在构建工单并求解…');
    try {
        order = await buildOrder($('setup'), order);
        $('order-info').textContent = `工单 ${order.width} × ${order.height} 格 · 偏移 (${order.offset.join(', ')})`;
        const {ok, data} = await solveOrder(order);
        if (!ok) {
            // No shared feasible plate: keep the previous downloadable plate.
            const exhausted = /node budget|预算/i.test(data.error || '');
            setStatus(`${exhausted ? '搜索超出节点预算' : '无解'}：${data.error}。已保留上次可下载的黑版。`);
            $('hint').textContent = exhausted
                ? '请缩小网格、放宽容差或减少采样耦合后重试。'
                : '两角度无法共用一张合格黑版，可放宽容差或检查采样表后重试。';
            return;
        }
        renderResult(data);
        setStatus(data.passed ? '求解完成，两角度全部在容差内。' : '求解结束但仍有超差格。');
        $('hint').textContent = '';
    } catch (error) {
        setStatus(error.message);
    } finally {
        busy = false;
    }
}

async function runGrade(plateBytes) {
    if (busy || !order) {
        if (!order) setStatus('请先载入或构建一份工单，再导入黑版。');
        return;
    }
    busy = true;
    setStatus('正在用导入黑版复算两角度校样…');
    try {
        const {data} = await gradeOrder(order, plateBytes);
        renderResult(data);
        const total = data.reports.reduce((sum, report) => sum + report.failures, 0);
        setStatus(total === 0 ? '导入黑版合格，两角度均在容差内。' : `导入黑版有 ${total} 格超差，已用红色标出。`);
    } catch (error) {
        setStatus(error.message);
    } finally {
        busy = false;
    }
}

function loadOrderDocument(doc) {
    order = doc;
    fillForm($('setup'), doc);
    clearViews();
    $('order-info').textContent = `工单 ${doc.width} × ${doc.height} 格 · 偏移 (${doc.offset.join(', ')})`;
    setStatus('工单已载入，点击“求解最少黑格合格版”。');
}

$('solve').onclick = event => { event.preventDefault(); runSolve(); };
$('demo').onclick = async () => {
    setStatus('正在载入内置示例…');
    try { loadOrderDocument(await fetchDemo()); }
    catch (error) { setStatus(error.message); }
};
$('order-file').onchange = async event => {
    const file = event.target.files[0];
    if (!file) return;
    try { loadOrderDocument(await readJsonFile(file)); }
    catch (error) { setStatus(error.message); }
};
$('export-order').onclick = () => {
    if (!order) { setStatus('没有可导出的工单。'); return; }
    downloadBytes(new TextEncoder().encode(JSON.stringify(order, null, 2)),
        'application/json', 'lenticular-work-order.json');
};
$('plate-file').onchange = async event => {
    const file = event.target.files[0];
    if (!file) return;
    try {
        const plateBytes = await decodePlateFile(file, order ? order.width : 0, order ? order.height : 0);
        await runGrade(plateBytes);
    } catch (error) {
        setStatus(error.message);
    }
};
$('save-plate').onclick = () => {
    if (result) downloadBytes(fromBase64(result.images.plate), 'image/png', 'black-plate.png');
};
$('save-proofs').onclick = () => {
    if (!result) return;
    const entries = [
        { name: 'angle-front.png', bytes: fromBase64(result.images.angle0) },
        { name: 'angle-side.png', bytes: fromBase64(result.images.angle1) },
        { name: 'angle-front-marked.png', bytes: fromBase64(result.images['angle0-marked']) },
        { name: 'angle-side-marked.png', bytes: fromBase64(result.images['angle1-marked']) },
        { name: 'black-plate.png', bytes: fromBase64(result.images.plate) },
    ];
    const url = URL.createObjectURL(buildZip(entries));
    const anchor = document.createElement('a');
    anchor.href = url;
    anchor.download = 'lenticular-proofs.zip';
    anchor.click();
    setTimeout(() => URL.revokeObjectURL(url), 30000);
};

// Restore the last downloadable plate purely for the download controls.
(function restore() {
    try {
        const saved = JSON.parse(localStorage.getItem(STORAGE_KEY));
        if (saved && saved.plate) {
            showImage('img-plate', saved.plate);
            $('save-plate').disabled = false;
            $('hint').textContent = '已恢复上次保留的黑版（仅用于下载）；导入或求解后会刷新校样。';
        }
    } catch { /* ignore corrupted storage */ }
})();

fetchDemo().then(loadOrderDocument).catch(error => setStatus(error.message));
