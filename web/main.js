import {decode} from './image.js';
import {proofSettings} from './settings.js';
import {requestProof} from './request.js';
import {metrics} from './metrics.js';
import {preview} from './plates.js';
import {download} from './download.js';
import {drawZone, clearZone} from './zone.js';

const $=id => document.getElementById(id);
const setStatus=text => { $('status').textContent=text; };
let input={}, result, controller, importID=0;

const fineList = $('fine-list');
function addFineRow(values = [50, 50, 20, 8]) {
    const row = document.createElement('div');
    row.className = 'fine-row quad';
    for (const value of values) {
        const field = document.createElement('input');
        field.type = 'number';
        field.min = '1';
        field.value = String(value);
        field.required = true;
        row.appendChild(field);
    }
    const remove = document.createElement('button');
    remove.type = 'button';
    remove.className = 'remove-fine';
    remove.textContent = 'Remove';
    remove.onclick = () => { row.remove(); invalidate(); };
    row.appendChild(remove);
    fineList.appendChild(row);
}
$('add-fine').onclick = () => { addFineRow(); invalidate(); };
addFineRow();

function refreshOverlay() {
    if (result) drawZone($('overlay'), $('image'), proofSettings($('settings')), input);
    else clearZone($('overlay'));
}

function show() {
    preview($('image'),$('plate-name'),result,$('plate').value);
    if(result) {
        metrics($('readings'),result.coverage);
        drawZone($('overlay'), $('image'), proofSettings($('settings')), input);
    } else {
        $('readings').replaceChildren();
        clearZone($('overlay'));
    }
    $('save').disabled=$('bundle').disabled=!result;
}
function invalidate() { controller?.abort(); result=undefined; show(); }
async function render() {
    invalidate();
    const pending=new AbortController();
    controller=pending;
    setStatus('Making proof…');
    try {
        const data=await requestProof(input,proofSettings($('settings')),pending.signal);
        if(pending.signal.aborted) return;
        result=data; show(); setStatus('Proof ready.');
    } catch(error) { if(!pending.signal.aborted) setStatus(error.message); }
}
$('settings').onsubmit=event => { event.preventDefault(); render(); };
$('settings').oninput=() => { invalidate(); setStatus('Settings changed. Make a new proof.'); };
$('zone-on').onchange=() => { invalidate(); setStatus('Zone toggled. Make a new proof.'); };
$('plate').onchange=show;
$('image').onload=refreshOverlay;
window.addEventListener('resize', refreshOverlay);
$('file').onchange=async event => {
    const file=event.target.files[0];
    if(!file) return;
    const id=++importID;
    try {
        const raster=await decode(file);
        if(id!==importID) return;
        input=raster;
        $('source').textContent=`${file.name} · ${raster.width} × ${raster.height}`;
        render();
    } catch(error) { if(id===importID) setStatus(error.message); }
};
$('chart').onclick=() => { importID++; input={}; $('file').value=''; $('source').textContent='Built-in color chart'; render(); };
$('save').onclick=() => { const plate=$('plate').value; download(result.images[plate],'image/png',`proof-press-${plate}.png`); };
$('bundle').onclick=() => download(result.zip,'application/zip','proof-press-plates.zip');
render();
