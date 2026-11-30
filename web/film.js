import { fromBase64 } from './bytes.js';
import { download } from './download.js';
import { fetchSampleFilm, requestFilm } from './film_request.js';
import { fillForm, filmPayload, rebuildColorRows, setLabelMap } from './film_settings.js';

const $ = id => document.getElementById(id);
const VIEW_NAMES = {
    proofA: 'Proof on substrate A', proofB: 'Proof on substrate B', mask: 'Failure map',
    W: 'White plate (pre-registration)', C: 'Cyan plate (pre-registration)',
    M: 'Magenta plate (pre-registration)', Y: 'Yellow plate (pre-registration)',
    K: 'Black plate (pre-registration)',
};

let filmResult;
let lastFailure;
let filmController;

function setStatus(text) { $('status').textContent = text; }

function showFilmView() {
    const view = $('film-view').value;
    const image = $('film-image');
    $('film-image').alt = VIEW_NAMES[view];
    const source = view === 'mask' && lastFailure ? lastFailure : filmResult;
    if (source) image.src = `data:image/png;base64,${source.images[view]}`;
    else image.removeAttribute('src');
    image.hidden = !source;
}

function renderReadings(failure) {
    const target = $('film-readings');
    if (!filmResult) {
        target.replaceChildren();
        return;
    }
    const lines = [];
    if (filmResult.ok) {
        lines.push(`Film qualified · white ink used ${filmResult.whiteUsed} byte-sum · color ink ${filmResult.colorUsed}`);
    } else {
        lines.push(`Not qualified · ${filmResult.failedCount} failing pixels · labels without recipe: ${filmResult.labelsWithoutRecipe.join(', ') || 'none'} · clear violations ${filmResult.clearViolations}`);
    }
    if (failure && failure !== filmResult) {
        lines.push(`Latest run NOT qualified · ${failure.failedCount} failing pixels · labels without recipe: ${failure.labelsWithoutRecipe.join(', ') || 'none'} · clear violations ${failure.clearViolations} (last qualified proof retained below)`);
    }
    lines.push('Per label: ' + filmResult.colors.map(color => {
        const recipe = color.feasible
            ? `W${color.recipe.W}/C${color.recipe.C}/M${color.recipe.M}/Y${color.recipe.Y}/K${color.recipe.K}`
            : 'no feasible recipe';
        return `#${color.label} ${recipe} (${color.failedPixels} fail)`;
    }).join(' · '));
    lines.push('Offsets: ' + Object.entries(filmResult.offsets).map(([name, offset]) => `${name}(${offset.join(',')})`).join(' '));
    target.replaceChildren(...lines.map(text => {
        const paragraph = document.createElement('p');
        paragraph.textContent = text;
        return paragraph;
    }));
}

function showFilmResult(data) {
    if (!data.ok) {
        lastFailure = data;
        if (filmResult && filmResult.ok) {
            setStatus('New job failed. Keeping the last qualified film proof; switch the view to Failure map to locate bad pixels.');
            renderReadings(data);
            showFilmView();
            return;
        }
    } else {
        lastFailure = undefined;
    }
    filmResult = data;
    showFilmView();
    renderReadings();
    $('film-save').disabled = $('film-bundle').disabled = !filmResult;
}

function invalidateFilm() {
    filmController?.abort();
    lastFailure = undefined;
    if (filmResult) {
        filmResult = undefined;
        showFilmView();
        renderReadings();
        $('film-save').disabled = $('film-bundle').disabled = true;
    }
}

async function runFilm() {
    invalidateFilm();
    const pending = new AbortController();
    filmController = pending;
    setStatus('Running film job…');
    try {
        const data = await requestFilm(filmPayload(), pending.signal);
        if (pending.signal.aborted) return;
        showFilmResult(data);
        if (data.ok) setStatus('Film job qualified. Proofs and five plates ready.');
    } catch (error) {
        if (!pending.signal.aborted) setStatus(error.message);
    }
}

async function decodeLabelMap(file) {
    if (file.size > 16 * 1024 * 1024) throw new Error('Choose an image under 16 MiB.');
    const bitmap = await createImageBitmap(file);
    try {
        const scale = Math.min(1, 512 / Math.max(bitmap.width, bitmap.height));
        const canvas = document.createElement('canvas');
        canvas.width = Math.max(1, Math.round(scale * bitmap.width));
        canvas.height = Math.max(1, Math.round(scale * bitmap.height));
        const context = canvas.getContext('2d', { willReadFrequently: true });
        context.drawImage(bitmap, 0, 0, canvas.width, canvas.height);
        const data = context.getImageData(0, 0, canvas.width, canvas.height).data;
        const labels = new Uint8Array(canvas.width * canvas.height);
        for (let index = 0; index < labels.length; index += 1) labels[index] = data[index * 4];
        return { width: canvas.width, height: canvas.height, labels };
    } finally {
        bitmap.close();
    }
}

$('film-settings').onsubmit = event => { event.preventDefault(); runFilm(); };
$('film-settings').oninput = () => { invalidateFilm(); setStatus('Film settings changed. Run the job again.'); };
$('film-view').onchange = showFilmView;

$('film-file').onchange = async event => {
    const file = event.target.files[0];
    if (!file) return;
    try {
        const map = await decodeLabelMap(file);
        setLabelMap(map.width, map.height, map.labels);
        const used = rebuildColorRows({ targetA: [128, 128, 128], toleranceA: 8, targetB: [128, 128, 128], toleranceB: 8 });
        $('film-source').textContent = `${file.name} · ${map.width} × ${map.height} · labels ${used.join(', ') || 'none'}`;
        invalidateFilm();
        setStatus('Label map loaded. Set the signed targets, then run the job.');
    } catch (error) {
        setStatus(error.message);
    }
};

$('film-sample').onclick = async () => {
    invalidateFilm();
    const pending = new AbortController();
    filmController = pending;
    setStatus('Loading sample film job…');
    try {
        const job = await fetchSampleFilm(pending.signal);
        if (pending.signal.aborted) return;
        setLabelMap(job.width, job.height, fromBase64(job.labels));
        fillForm(job);
        $('film-file').value = '';
        $('film-source').textContent = `Sample label map · ${job.width} × ${job.height} · red byte is the color number`;
        setStatus('Sample job loaded. Run the job or adjust settings first.');
    } catch (error) {
        if (!pending.signal.aborted) setStatus(error.message);
    }
};

$('film-save').onclick = () => {
    const view = $('film-view').value;
    const source = view === 'mask' && lastFailure ? lastFailure : filmResult;
    download(source.images[view], 'image/png', `proof-press-film-${view}.png`);
};
$('film-bundle').onclick = () => download(filmResult.zip, 'application/zip', 'proof-press-film-plates.zip');
