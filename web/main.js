import {decode} from './image.js';
import {proofSettings} from './settings.js';
import {requestProof, listCalibrations, saveCalibration, listJobs, getJob}
    from './request.js';
import {metrics} from './metrics.js';
import {preview} from './plates.js';
import {download} from './download.js';
import {readCalibration, buildCalibrationForm} from './calibration.js';

const $ = id => document.getElementById(id);
const setStatus = text => { $('status').textContent = text; };
let input = {}, result, controller, importID = 0;

function show() {
    const plate = $('plate').value;
    preview($('image'), $('plate-name'), result, plate);
    if (result) metrics($('readings'), result.coverage);
    else $('readings').replaceChildren();
    $('save').disabled = $('bundle').disabled = !result;
}
function invalidate() { controller?.abort(); result = undefined; show(); }

async function render() {
    invalidate();
    const pending = new AbortController();
    controller = pending;
    setStatus('Making proof…');
    try {
        const data = await requestProof(input, proofSettings($('settings')), pending.signal);
        if (pending.signal.aborted) return;
        result = data;
        syncViewOptions();
        show();
        refreshJobs();
        setStatus(result.coverage.calibration
            ? `Calibrated proof ready · job ${result.job ?? 'saved'}.`
            : 'Proof ready.');
    } catch (error) { if (!pending.signal.aborted) setStatus(error.message); }
}

function syncViewOptions() {
    const gamutOption = $('plate').querySelector('option[value="gamut"]');
    const calibrated = Boolean(result?.coverage?.calibration);
    gamutOption.hidden = !calibrated;
    if (!calibrated && $('plate').value === 'gamut') $('plate').value = 'proof';
}

$('settings').onsubmit = event => { event.preventDefault(); render(); };
$('settings').oninput = () => { invalidate(); setStatus('Settings changed. Make a new proof.'); };
$('plate').onchange = show;
$('file').onchange = async event => {
    const file = event.target.files[0];
    if (!file) return;
    const id = ++importID;
    try {
        const raster = await decode(file);
        if (id !== importID) return;
        input = raster;
        $('source').textContent = `${file.name} · ${raster.width} × ${raster.height}`;
        render();
    } catch (error) { if (id === importID) setStatus(error.message); }
};
$('chart').onclick = () => {
    importID++; input = {}; $('file').value = '';
    $('source').textContent = 'Built-in color chart'; render();
};
$('save').onclick = () => {
    const plate = $('plate').value;
    download(result.images[plate], 'image/png', `proof-press-${plate}.png`);
};
$('bundle').onclick = () =>
    download(result.zip, 'application/zip', 'proof-press-plates.zip');

// Calibration switch: when off, the original continuous-tone path is used.
const calibrationSelect = $('settings').querySelector('[name="calibration"]');
$('settings').querySelector('[name="calibrated"]').onchange = event => {
    const on = event.target.checked;
    calibrationSelect.disabled = !on;
    $('calibration-panel').hidden = !on;
    if (!on) calibrationSelect.value = '';
    invalidate();
    setStatus(on ? 'Calibration enabled. Pick or save a record.'
                 : 'Calibration off. Continuous-tone model.');
};

async function refreshCalibrations() {
    try {
        const records = await listCalibrations();
        const current = calibrationSelect.value;
        calibrationSelect.innerHTML =
            '<option value="">Continuous-tone model (off)</option>'
            + records.map(record =>
                `<option value="${record.id}">${record.paper} · ${record.id}`
                + ` · blank ${record.blank.join(',')}</option>`).join('');
        if (records.some(record => record.id === current)) calibrationSelect.value = current;
    } catch (error) { setStatus(error.message); }
}

buildCalibrationForm($('calibration-steps'));
$('calibration-form').onsubmit = async event => {
    event.preventDefault();
    try {
        const document = readCalibration($('calibration-panel'));
        const saved = await saveCalibration(document);
        await refreshCalibrations();
        calibrationSelect.value = saved.id;
        setStatus(`Calibration ${saved.id} saved. Make a proof to use it.`);
    } catch (error) { setStatus(error.message); }
};

async function refreshJobs() {
    try {
        const jobs = await listJobs();
        $('job-select').innerHTML =
            '<option value="">Load a previously confirmed job…</option>'
            + jobs.map(job => {
                const cal = job.calibration ? job.calibration.id : 'continuous';
                return `<option value="${job.id}">${job.id} · ${cal}</option>`;
            }).join('');
        $('job-load').disabled = jobs.length === 0;
    } catch (error) { setStatus(error.message); }
}

$('job-load').onclick = async () => {
    const id = $('job-select').value;
    if (!id) return;
    try {
        result = await getJob(id);
        syncViewOptions();
        show();
        setStatus(`Retrieved confirmed job ${id} exactly as originally made.`);
    } catch (error) { setStatus(error.message); }
};

refreshCalibrations();
refreshJobs();
render();
