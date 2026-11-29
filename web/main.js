import {decode,decodeGray} from './image.js';
import {proofSettings} from './settings.js';
import {requestProof,requestMeasure} from './request.js';
import {metrics} from './metrics.js';
import {preview} from './plates.js';
import {download} from './download.js';
import {appliedLine,composeCorrections,review} from './measure.js';

const $=id => document.getElementById(id);
const setStatus=text => { $('status').textContent=text; };
let input={}, result, controller, importID=0;
let applied=null, pending=null, paper=null;
function show() {
    preview($('image'),$('plate-name'),result,$('plate').value);
    if(result) metrics($('readings'),result.coverage);
    else $('readings').replaceChildren();
    $('save').disabled=$('bundle').disabled=!result;
}
function invalidate() { controller?.abort(); result=undefined; show(); }
async function render() {
    invalidate();
    const pending_=new AbortController();
    controller=pending_;
    setStatus('Making proof…');
    try {
        const data=await requestProof(input,proofSettings($('settings'),applied),pending_.signal);
        if(pending_.signal.aborted) return;
        result=data; paper={width:data.width,height:data.height};
        show(); setStatus('Proof ready.');
    } catch(error) { if(!pending_.signal.aborted) setStatus(error.message); }
}
function resetRegistration() {
    applied=pending=paper=null;
    review($('review'),null);
    appliedLine($('applied-line'),null);
    $('apply').disabled=$('reject').disabled=true;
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
        input=raster; resetRegistration();
        $('source').textContent=`${file.name} · ${raster.width} × ${raster.height}`;
        render();
    } catch(error) { if(id===importID) setStatus(error.message); }
};
$('chart').onclick=() => { importID++; input={}; resetRegistration(); $('file').value=''; $('source').textContent='Built-in color chart'; render(); };
$('save').onclick=() => { const plate=$('plate').value; download(result.images[plate],'image/png',`proof-press-${plate}.png`); };
$('bundle').onclick=() => download(result.zip,'application/zip','proof-press-plates.zip');
$('measure-go').onclick=async () => {
    if(!paper) { setStatus('Make a proof first, then measure its scans.'); return; }
    const names=['C','M','Y','K'];
    const files=names.map(name => $('scan-'+name).files[0]);
    if(files.some(file => !file)) { setStatus('Choose one grayscale scan per plate.'); return; }
    setStatus('Reading scans…');
    try {
        const measurements={};
        for(const [index,name] of names.entries()) {
            const scan=await decodeGray(files[index]);
            if(scan.width!==paper.width||scan.height!==paper.height)
                throw new Error(`Scan ${name} is ${scan.width} × ${scan.height}; the paper is ${paper.width} × ${paper.height}.`);
            measurements[name]=scan.gray;
        }
        setStatus('Solving corrections…');
        const data=await requestMeasure(paper.width,paper.height,measurements);
        pending=data;
        review($('review'),data);
        $('apply').disabled=$('reject').disabled=false;
        setStatus('Corrections solved. Review the test print, then apply or reject.');
    } catch(error) {
        pending=null;
        review($('review'),null);
        $('apply').disabled=$('reject').disabled=true;
        setStatus(error.message);
    }
};
$('apply').onclick=() => {
    if(!pending) return;
    applied=composeCorrections(applied,pending.corrections);
    pending=null;
    review($('review'),null);
    $('apply').disabled=$('reject').disabled=true;
    appliedLine($('applied-line'),applied);
    render();
};
$('reject').onclick=() => {
    pending=null;
    review($('review'),null);
    $('apply').disabled=$('reject').disabled=true;
    setStatus('Measurement set rejected. The applied proof is unchanged.');
};
render();
