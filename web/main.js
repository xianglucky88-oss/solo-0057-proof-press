import {decode} from './image.js';
import {proofSettings} from './settings.js';
import {requestProof} from './request.js';
import {metrics} from './metrics.js';
import {preview} from './plates.js';
import {download} from './download.js';

const $=id => document.getElementById(id);
const setStatus=text => { $('status').textContent=text; };
let input={}, result, controller, importID=0;
function show() {
    preview($('image'),$('plate-name'),result,$('plate').value);
    if(result) metrics($('readings'),result.coverage);
    else $('readings').replaceChildren();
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
$('plate').onchange=show;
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
