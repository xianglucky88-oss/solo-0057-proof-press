import {decode} from './image.js';
import {toBase64} from './bytes.js';
import {download} from './download.js';

const $ = id => document.getElementById(id);
const setStatus = text => { $('status').textContent = text; };
const FILE_KEYS = ['plate_c', 'plate_m', 'plate_y', 'plate_k', 'proof'];
const files = {};
let result;

for (const key of FILE_KEYS) {
    $(key).addEventListener('change', async event => {
        const file = event.target.files[0];
        if (!file) {
            delete files[key];
            return;
        }
        const bitmap = await decode(file);                 // validates + learns dimensions
        const bytes = new Uint8Array(await file.arrayBuffer());
        files[key] = {width: bitmap.width, height: bitmap.height, pngBase64: toBase64(bytes)};
        $('source').textContent = Object.keys(files).length === FILE_KEYS.length
            ? `五张来件已载入 · ${bitmap.width} × ${bitmap.height}`
            : `已载入 ${Object.keys(files).length} / ${FILE_KEYS.length} 张`;
    });
}

function jobSettings(form) {
    const f = new FormData(form);
    const num = key => Number(f.get(key));
    return {
        paper: f.get('paper'),
        offsets: [
            [num('cx'), num('cy')], [num('mx'), num('my')],
            [num('yx'), num('yy')], [num('kx'), num('ky')],
        ],
        direction: f.get('direction'),
        ratios: [num('rc'), num('rm'), num('ry'), num('rk')],
        ink_limit: num('ink_limit'),
    };
}

function showImage() {
    if (!result) return;
    const blob = result.images[$('view').value];
    if (!blob) {
        $('image').hidden = true;
        return;
    }
    $('image').src = `data:image/png;base64,${blob}`;
    $('image').hidden = false;
}
$('view').addEventListener('change', showImage);

function renderVerdict() {
    const box = $('verdict');
    box.replaceChildren();
    if (!result) return;
    const head = document.createElement('h2');
    head.textContent = {
        retain: '结论：四张全留，照原样返印',
        remake: `结论：重制 ${result.remade_plate} 版（其余三张保留原文件与偏移）`,
        impossible: '结论：全留与单版重制均不成立，保留先前签样',
    }[result.verdict];
    box.appendChild(head);
    const msg = document.createElement('p');
    msg.textContent = result.message;
    box.appendChild(msg);
    if (result.failure) {
        const f = result.failure;
        const p = document.createElement('p');
        p.className = 'fault';
        p.textContent = `全留首个不合格像素 (${f.x}, ${f.y})：${
            f.reason === 'color'
                ? `通道 ${f.channel} 合成 ${f.got} / 签样 ${f.want}`
                : `总墨 ${f.got} 超过上限 ${f.want}`}`;
        box.appendChild(p);
    }
    if (result.verdict === 'impossible' && result.block) {
        const b = result.block;
        const reasonText = {
            color: '无任何墨量档可满足该点色差',
            ink_limit: '满足色差的墨量均突破总墨上限',
            chain: '本点局部可着色，但上游可达墨量产生的拖影档无法与之衔接',
        }[b.reason] || b.reason;
        const up = b.upstream_x === null ? '纸边（无上游格）'
            : `上游像素 (${b.upstream_x}, ${b.upstream_y})`;
        const p = document.createElement('p');
        p.className = 'fault';
        p.textContent = `单版重制首个走纸断点：试 ${b.plate} 版、走纸线 #${b.feed_line} 第 ${b.step} 格、像素 (${b.x}, ${b.y})；${reasonText}；${up}，可达拖影档 [${(b.reachable_drag_values || []).join(', ')}]。`;
        box.appendChild(p);
    }
    if (result.coverage) {
        const c = document.createElement('p');
        const names = ['C', 'M', 'Y', 'K'];
        c.textContent = `各版直接墨均值 ${result.coverage.means
            .map((v, i) => `${names[i]} ${v.toFixed(1)}%`).join(' · ')} · 峰值总墨 ${result.coverage.peak_ink.toFixed(1)}%`;
        $('readings').replaceChildren(c);
    }
    $('save_plate').disabled = result.verdict !== 'remake';
    $('save_bundle').disabled = result.verdict !== 'remake';
}

$('job').addEventListener('submit', async event => {
    event.preventDefault();
    if (Object.keys(files).length !== FILE_KEYS.length) {
        setStatus('请先选齐四张灰版和一张 RGB 签样。');
        return;
    }
    const dimensions = new Set(Object.values(files).map(f => `${f.width}x${f.height}`));
    if (dimensions.size !== 1) {
        setStatus('五张来件必须是同一尺寸；当前检测到多种尺寸。');
        return;
    }
    const body = {
        plate_c: files.plate_c.pngBase64,
        plate_m: files.plate_m.pngBase64,
        plate_y: files.plate_y.pngBase64,
        plate_k: files.plate_k.pngBase64,
        proof: files.proof.pngBase64,
        settings: jobSettings($('job')),
    };
    setStatus('复算中…');
    try {
        const response = await fetch('/api/repro', {
            method: 'POST', headers: {'Content-Type': 'application/json'},
            body: JSON.stringify(body),
        });
        const data = await response.json();
        if (!response.ok) throw new Error(data.error ?? `HTTP ${response.status}`);
        result = data;
        $('view').innerHTML = '';
        for (const [value, label] of [
            ['retained_proof', '全留合成（四版现状）'],
            ['remade_proof', '重制后合成'],
        ]) {
            if (!result.images[value]) continue;
            const option = document.createElement('option');
            option.value = value;
            option.textContent = label;
            $('view').appendChild(option);
        }
        showImage();
        renderVerdict();
        setStatus('复算完成。');
    } catch (error) {
        setStatus(error.message);
    }
});

$('save_plate').addEventListener('click', () => download(
    result.plate_png, 'image/png', `remade-${result.remade_plate}-plate.png`));
$('save_bundle').addEventListener('click', () => {
    download(toBase64(new TextEncoder().encode(result.recompute.record_json)),
             'application/json', 'recompute-bundle.json');
    download(toBase64(new TextEncoder().encode(result.recompute.script)),
             'text/x-python', 'recompute.py');
});
