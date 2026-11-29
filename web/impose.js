import {decode} from './image.js';
import {artwork} from './artwork.js';
import {requestImpose} from './request.js';
import {metrics} from './metrics.js';
import {download} from './download.js';

const $=id => document.getElementById(id);
const plates=['C','M','Y','K'];
const names={proof:'Composite proof',C:'Cyan plate',M:'Magenta plate',Y:'Yellow plate',K:'Black plate'};
const pieces=[];
let result, controller;

function setStatus(text) { $('imp-status').textContent=text; }

function card() {
    const element=document.createElement('fieldset');
    element.className='imp-piece';
    element.innerHTML=`<legend></legend>
<button type="button" class="imp-remove">Remove</button>
<label>Artwork <input type="file" accept="image/*" class="imp-file"></label>
<p class="imp-source"></p>
<div class="imp-grid">
<label>Finished width (mm) <input type="number" name="fw" min="1" max="512" value="60" required></label>
<label>Finished height (mm) <input type="number" name="fh" min="1" max="512" value="40" required></label>
<label>Bleed (mm) <input type="number" name="bleed" min="0" max="256" value="3" required></label>
<label>Quantity <input type="number" name="qty" min="1" max="6" value="1" required></label>
</div>
<label><input type="checkbox" name="rotate"> Allow 90° rotation</label>
<label><input type="checkbox" name="usecrop"> Artwork already includes bleed edges</label>
<div class="imp-crop" hidden><p>Crop of the finished frame in the artwork (source pixels):</p>
<div class="imp-grid">
<label>X <input type="number" name="cx" min="0" value="0" required disabled></label>
<label>Y <input type="number" name="cy" min="0" value="0" required disabled></label>
<label>Width <input type="number" name="cw" min="1" value="1" required disabled></label>
<label>Height <input type="number" name="ch" min="1" value="1" required disabled></label>
</div></div>
<fieldset><legend>Registration offsets (px, sheet feed direction)</legend>
<table><thead><tr><th>Plate</th><th>X</th><th>Y</th></tr></thead><tbody>
${plates.map(p => `<tr><th scope="row">${p}</th><td><input aria-label="${p} X" name="${p}x" type="number" min="-32" max="32" value="0" required></td><td><input aria-label="${p} Y" name="${p}y" type="number" min="-32" max="32" value="0" required></td></tr>`).join('')}
</tbody></table></fieldset>`;
    return element;
}

function prefillCrop(piece) {
    const x=Math.round(piece.raster.width*.1), y=Math.round(piece.raster.height*.1);
    const set=(name,value) => { piece.element.querySelector(`[name=${name}]`).value=value; };
    set('cx',x); set('cy',y);
    set('cw',piece.raster.width-2*x); set('ch',piece.raster.height-2*y);
}

function update() {
    pieces.forEach((piece,index) => {
        piece.element.querySelector('legend').textContent=`Piece ${index+1}`;
        piece.element.querySelector('.imp-remove').disabled=pieces.length<=1;
    });
    $('imp-add').disabled=pieces.length>=6;
}

function addPiece() {
    if(pieces.length>=6) return;
    const element=card();
    const piece={element,raster:artwork(pieces.length)};
    const source=element.querySelector('.imp-source');
    source.textContent=`Generated artwork · ${piece.raster.width} × ${piece.raster.height}`;
    element.querySelector('.imp-remove').onclick=() => {
        if(pieces.length<=1) return;
        pieces.splice(pieces.indexOf(piece),1);
        element.remove();
        update();
        invalidate();
    };
    element.querySelector('.imp-file').onchange=async event => {
        const file=event.target.files[0];
        if(!file) return;
        try {
            piece.raster=await decode(file);
            source.textContent=`${file.name} · ${piece.raster.width} × ${piece.raster.height}`;
            if(element.querySelector('[name=usecrop]').checked) prefillCrop(piece);
        } catch(error) { setStatus(error.message); }
    };
    element.querySelector('[name=usecrop]').onchange=event => {
        const on=event.target.checked;
        element.querySelector('.imp-crop').hidden=!on;
        element.querySelectorAll('.imp-crop input').forEach(input => { input.disabled=!on; });
        if(on) prefillCrop(piece);
    };
    pieces.push(piece);
    $('imp-pieces').append(element);
    update();
}

function gather() {
    const fields=new FormData($('imp-settings'));
    const numeric=key => Number(fields.get(key));
    const list=pieces.map(({element,raster}) => {
        const field=name => element.querySelector(`[name=${name}]`);
        const value=name => Number(field(name).value);
        const piece={width:value('fw'),height:value('fh'),bleed:value('bleed'),
            quantity:value('qty'),rotate:field('rotate').checked,
            offsets:plates.map(p => [value(`${p}x`),value(`${p}y`)]),image:raster};
        if(field('usecrop').checked) piece.crop=[value('cx'),value('cy'),value('cw'),value('ch')];
        return piece;
    });
    return {sheet:{width:numeric('width'),height:numeric('height'),ppm:numeric('ppm'),
                   margins:{top:numeric('margin-top'),right:numeric('margin-right'),
                            bottom:numeric('margin-bottom'),left:numeric('margin-left')}},
            settings:{black:numeric('black'),ink:numeric('ink'),cell:numeric('cell'),
                      paper:fields.get('paper')},
            pieces:list};
}

function invalidate() {
    controller?.abort();
    result=undefined;
    $('imp-results').hidden=true;
}

async function render() {
    invalidate();
    const pending=new AbortController();
    controller=pending;
    setStatus('Imposing…');
    try {
        const data=await requestImpose(gather(),pending.signal);
        if(pending.signal.aborted) return;
        result=data;
        $('imp-results').hidden=false;
        show();
        setStatus('Imposition ready.');
    } catch(error) {
        if(!pending.signal.aborted) setStatus(error.message);
    }
}

async function drawView() {
    if(!result) return;
    const view=$('imp-plate').value;
    $('imp-plate-name').textContent=names[view];
    const image=new Image();
    image.src=`data:image/png;base64,${result.images[view]}`;
    await image.decode();
    const canvas=$('imp-view');
    canvas.width=image.naturalWidth;
    canvas.height=image.naturalHeight;
    const context=canvas.getContext('2d');
    context.drawImage(image,0,0);
    if(!$('imp-guides').checked) return;
    const sheet=result.layout.sheet, ppm=sheet.pixelsPerMm;
    context.lineWidth=1;
    context.setLineDash([5,4]);
    context.strokeStyle='rgba(20,140,60,.9)';
    context.strokeRect(sheet.printableMm.x*ppm+.5,sheet.printableMm.y*ppm+.5,
                       sheet.printableMm.width*ppm-1,sheet.printableMm.height*ppm-1);
    for(const placement of result.layout.placements) {
        context.setLineDash([4,3]);
        context.strokeStyle='rgba(30,80,220,.9)';
        context.strokeRect(placement.framePx.x+.5,placement.framePx.y+.5,
                           placement.framePx.width-1,placement.framePx.height-1);
        context.setLineDash([]);
        context.strokeStyle='rgba(220,40,40,.95)';
        context.strokeRect(placement.cutPx.x+.5,placement.cutPx.y+.5,
                           placement.cutPx.width-1,placement.cutPx.height-1);
    }
}

function show() {
    drawView();
    metrics($('imp-readings'),result.coverage);
    $('imp-cuts').replaceChildren(...result.pieces.map(piece => {
        const figure=document.createElement('figure');
        const image=document.createElement('img');
        image.src=`data:image/png;base64,${piece.image}`;
        image.alt=`Piece ${piece.piece} copy ${piece.copy}`;
        const caption=document.createElement('figcaption');
        const mm=piece.cutMm, px=piece.cut;
        caption.textContent=`Piece ${piece.piece} · copy ${piece.copy}${piece.rotated?' · rotated 90°':''} · `
            +`${mm.width} × ${mm.height} mm (${px.width} × ${px.height} px) · `
            +`cut at ${mm.x}, ${mm.y} mm (px ${px.x}, ${px.y})`;
        figure.append(image,caption);
        return figure;
    }));
}

$('imp-settings').onsubmit=event => { event.preventDefault(); render(); };
$('imp-settings').oninput=() => { invalidate(); setStatus('Settings changed. Impose again.'); };
$('imp-add').onclick=() => { addPiece(); invalidate(); };
$('imp-plate').onchange=drawView;
$('imp-guides').onchange=drawView;
$('imp-save').onclick=() => { const view=$('imp-plate').value; download(result.images[view],'image/png',`imposition-${view}.png`); };
$('imp-bundle').onclick=() => download(result.zip,'application/zip','imposition.zip');
addPiece();
addPiece();
render();
