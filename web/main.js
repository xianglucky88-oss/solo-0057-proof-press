import {decode} from './image.js';
import {proofSettings} from './settings.js';
import {requestProof, requestPlate, requestRetouch} from './request.js';
import {metrics, retouchMetrics} from './metrics.js';
import {preview} from './plates.js';
import {download} from './download.js';
import {FilmEditor} from './retouch.js';

const $ = id => document.getElementById(id);
const setStatus = text => { $('status').textContent = text; };
let input = {}, result, retouchResult, controller, importID = 0;
const editor = new FilmEditor($('film'), $('mark-count'));
const retouchViews = ['retouchFilm', 'lowPlate', 'highPlate', 'proofLow',
    'proofHigh'];

function show() {
    const view = $('plate').value;
    const data = retouchViews.includes(view) ? retouchResult : result;
    preview($('image'), $('plate-name'), data, view);
    if (retouchResult && retouchViews.includes(view)) {
        retouchMetrics($('readings'), retouchResult.coverage);
    } else if (result) {
        metrics($('readings'), result.coverage);
    } else {
        $('readings').replaceChildren();
    }
    $('save').disabled = !data;
    $('bundle').disabled = !result;
}

function invalidate() {
    controller?.abort();
    result = undefined;
    show();
}

function setRetouchResult(data) {
    retouchResult = data;
    for (const option of $('plate').options) {
        if (retouchViews.includes(option.value)) option.disabled = false;
    }
    $('retouch-bundle').hidden = false;
    $('plate').value = 'retouchFilm';
    show();
}

function clearRetouchResult() {
    retouchResult = undefined;
    for (const option of $('plate').options) {
        if (retouchViews.includes(option.value)) option.disabled = true;
    }
    $('retouch-bundle').hidden = true;
    if (retouchViews.includes($('plate').value)) $('plate').value = 'proof';
}

async function render() {
    invalidate();
    clearRetouchResult();
    const pending = new AbortController();
    controller = pending;
    setStatus('Making proof…');
    try {
        const data = await requestProof(input, proofSettings($('settings')),
            pending.signal);
        if (pending.signal.aborted) return;
        result = data;
        show();
        setStatus('Proof ready.');
        loadFilm();
    } catch (error) {
        if (!pending.signal.aborted) setStatus(error.message);
    }
}

async function loadFilm() {
    const plate = $('retouch').elements.plate.value;
    $('retouch-status').textContent = 'Loading pre-registration film…';
    try {
        const data = await requestPlate(input, proofSettings($('settings')),
            plate);
        editor.load(data);
        $('retouch-status').textContent =
            'Film ready. Mark openings, set the kernel and thresholds.';
    } catch (error) {
        $('retouch-status').textContent = error.message;
    }
}

function kernelValues() {
    return [...$('weights').querySelectorAll('input')]
        .map(field => Number(field.value))
        .reduce((rows, value, index) => {
            if (index % 3 === 0) rows.push([]);
            rows[rows.length - 1].push(value);
            return rows;
        }, []);
}

async function submitRetouch(event) {
    event.preventDefault();
    if (!editor.ready) {
        $('retouch-status').textContent = 'Wait for the film to load first.';
        return;
    }
    const form = $('retouch').elements;
    const document = editor.document(kernelValues(),
        Number(form.lowThreshold.value), Number(form.highThreshold.value),
        form.plate.value);
    $('retouch-status').textContent = 'Solving the retouch film…';
    try {
        const data = await requestRetouch(input,
            proofSettings($('settings')), document);
        setRetouchResult(data);
        editor.draw();
        setStatus('Retouch film ready; both exposure proofs were simulated.');
        $('retouch-status').textContent =
            `Retouch film ready with ${data.coverage.blacked} blacked opening(s).`;
    } catch (error) {
        // The existing proof stays available; this order cannot be patched.
        $('retouch-status').textContent = error.message;
        setStatus('Retouch impossible; the current proof was kept.');
    }
}

$('settings').onsubmit = event => { event.preventDefault(); render(); };
$('settings').oninput = () => {
    invalidate();
    clearRetouchResult();
    setStatus('Settings changed. Make a new proof.');
};
$('plate').onchange = show;
$('retouch').elements.plate.onchange = loadFilm;
$('retouch').querySelectorAll('input[name="tool"]').forEach(radio => {
    radio.onchange = () => editor.setTool(radio.value);
});
$('clear-marks').onclick = () => {
    editor.clear();
    clearRetouchResult();
    $('retouch-status').textContent = 'Marks cleared.';
};
$('retouch').onsubmit = submitRetouch;
$('file').onchange = async event => {
    const file = event.target.files[0];
    if (!file) return;
    const id = ++importID;
    try {
        const raster = await decode(file);
        if (id !== importID) return;
        input = raster;
        $('source').textContent =
            `${file.name} · ${raster.width} × ${raster.height}`;
        render();
    } catch (error) {
        if (id === importID) setStatus(error.message);
    }
};
$('chart').onclick = () => {
    importID++;
    input = {};
    $('file').value = '';
    $('source').textContent = 'Built-in color chart';
    render();
};
$('save').onclick = () => {
    const view = $('plate').value;
    const data = retouchViews.includes(view) ? retouchResult : result;
    download(data.images[view], 'image/png', `proof-press-${view}.png`);
};
$('bundle').onclick = () =>
    download(result.zip, 'application/zip', 'proof-press-plates.zip');
$('retouch-bundle').onclick = () =>
    download(retouchResult.zip, 'application/zip',
        `proof-press-retouch-${retouchResult.coverage.plate}.zip`);
render();
