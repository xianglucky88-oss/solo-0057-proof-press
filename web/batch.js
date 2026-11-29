import {postJSON, imageURL, savePNG, saveZip} from './batchapi.js';

const $=id => document.getElementById(id);
const setStatus=(target,text) => { target.textContent=text; };

let orderDoc=null, previewData=null, planData=null, verifyData=null;
let actualRecord=null, token=null, selected=0, drawing=null;
const cached={};

function parseOrder() {
    const text=$('order').value.trim();
    if(!text) throw new Error('Paste the delivery order JSON first.');
    try { return JSON.parse(text); } catch(error) { throw new Error('Delivery order is not valid JSON.'); }
}

function protection() {
    if(!previewData) return undefined;
    return previewData.sheets.map(sheet => ({
        regions: sheet.regions.map(region => {
            const out={x:region.x,y:region.y,width:region.width,height:region.height};
            if(region.tolerance) out.tolerance=region.tolerance;
            return out;
        }),
        tolerance: sheet.tolerance
    }));
}

function request(document) {
    const protect=protection();
    return protect ? {...document, protect} : document;
}

async function planRun() {
    setStatus($('order-status'),'Planning…');
    try {
        orderDoc=parseOrder();
        planData=await postJSON('/api/plan',request(orderDoc));
        token=planData.token;
        renderPlan(planData);
        if(planData.feasible) {
            $('actual').value=JSON.stringify({orientations:planData.orientations,
                cleaning_gaps:planData.cleaning_gaps ?? []},null,2);
        }
        setStatus($('order-status'),planData.message);
    } catch(error) { setStatus($('order-status'),error.message); }
}

async function previewOrder() {
    setStatus($('order-status'),'Preparing reading-direction views…');
    try {
        orderDoc=parseOrder();
        previewData=await postJSON('/api/preview',request(orderDoc));
        for(const key of Object.keys(cached)) delete cached[key];
        fillPicker();
        selectSheet(0);
        fillDefaults();
        $('sheet-picker').disabled=false;
        $('view-kind').disabled=false;
        $('add-region').disabled=$('clear-regions').disabled=false;
        $('board').hidden=false;
        setStatus($('order-status'),`${previewData.sheets.length} sheets loaded.`);
    } catch(error) { setStatus($('order-status'),error.message); }
}

async function verifyRun() {
    setStatus($('actual-status'),'Replaying the actual run…');
    try {
        actualRecord=JSON.parse($('actual').value.trim() || '{}');
        const body=token ? {...actualRecord,token} : {...actualRecord,...request(parseOrder())};
        verifyData=await postJSON('/api/verify',body);
        renderVerify(verifyData);
        $('download-zip').disabled=false;
        setStatus($('actual-status'),verifyData.passed
            ? 'All sheets within tolerance.'
            : `${verifyData.violations} out-of-tolerance location(s).`);
    } catch(error) { setStatus($('actual-status'),error.message); }
}

function fillDefaults() {
    if(!previewData) return;
    const record={orientations:previewData.sheets.map(sheet => sheet.orientation),
                  cleaning_gaps:[]};
    $('actual').value=JSON.stringify(record,null,2);
    setStatus($('actual-status'),'Prefilled with the first allowed direction per sheet.');
}

function fillPicker() {
    const picker=$('sheet-picker');
    picker.replaceChildren(...previewData.sheets.map(sheet => {
        const option=document.createElement('option');
        option.value=String(sheet.number-1);
        option.textContent=`${sheet.number}. ${sheet.name} · ${sheet.width} × ${sheet.height}`;
        return option;
    }));
}

function selectSheet(index) {
    if(!previewData) return;
    selected=Math.max(0,Math.min(index,previewData.sheets.length-1));
    $('sheet-picker').value=String(selected);
    const sheet=previewData.sheets[selected];
    $('rx').max=sheet.width-1; $('ry').max=sheet.height-1;
    $('rw').max=sheet.width; $('rh').max=sheet.height;
    $('view-kind').value=Object.keys(sheet.images).includes('composite') ? 'composite' : $('view-kind').value;
    renderRegionList();
    redraw();
    showView();
}

function loadImage(sheet) {
    if(cached[sheet.number]) return cached[sheet.number];
    const image=new Image();
    image.src=imageURL(sheet.images.composite);
    cached[sheet.number]=image;
    return image;
}

function redraw() {
    const sheet=previewData.sheets[selected];
    const canvas=$('board');
    const image=loadImage(sheet);
    const paint=() => {
        const scale=Math.max(1,Math.min(6,Math.floor(640/Math.max(sheet.width,sheet.height))));
        canvas.width=sheet.width*scale;
        canvas.height=sheet.height*scale;
        const ctx=canvas.getContext('2d');
        ctx.imageSmoothingEnabled=false;
        if(image.complete && image.naturalWidth) ctx.drawImage(image,0,0,canvas.width,canvas.height);
        const sx=canvas.width/sheet.width, sy=canvas.height/sheet.height;
        ctx.lineWidth=1;
        ctx.strokeStyle='#8a2531';
        ctx.setLineDash([4,3]);
        for(const region of sheet.regions) {
            ctx.strokeRect(region.x*sx,region.y*sy,region.width*sx,region.height*sy);
        }
        ctx.setLineDash([]);
        ctx.strokeStyle='#255c33';
        if(drawing) {
            const x=Math.min(drawing.anchor.x,drawing.point.x);
            const y=Math.min(drawing.anchor.y,drawing.point.y);
            const w=Math.abs(drawing.point.x-drawing.anchor.x)+1;
            const h=Math.abs(drawing.point.y-drawing.anchor.y)+1;
            ctx.strokeRect(x*sx,y*sy,w*sx,h*sy);
        }
    };
    if(image.complete && image.naturalWidth) paint();
    else image.addEventListener('load',paint,{once:true});
}

function showView() {
    const sheet=previewData.sheets[selected];
    const kinds=Object.keys(sheet.images);
    const picker=$('view-kind');
    picker.replaceChildren(...kinds.map(kind => {
        const option=document.createElement('option');
        option.value=kind; option.textContent=kind;
        return option;
    }));
    if(!kinds.includes(picker.value)) picker.value=kinds[0];
    const view=$('view');
    view.src=imageURL(sheet.images[picker.value]);
    view.alt=`${sheet.name} ${picker.value}`;
    view.hidden=false;
    $('save-view').disabled=false;
}

function canvasPoint(event) {
    const sheet=previewData.sheets[selected];
    const canvas=$('board');
    const rect=canvas.getBoundingClientRect();
    const x=(event.clientX-rect.left)/rect.width*sheet.width;
    const y=(event.clientY-rect.top)/rect.height*sheet.height;
    return {x:Math.max(0,Math.min(sheet.width-1,Math.floor(x))),
            y:Math.max(0,Math.min(sheet.height-1,Math.floor(y)))};
}

function beginDraw(event) {
    if(!previewData) return;
    const point=canvasPoint(event);
    drawing={anchor:point,point};
    $('board').setPointerCapture?.(event.pointerId);
    redraw();
}

function moveDraw(event) {
    if(!drawing) return;
    drawing.point=canvasPoint(event);
    redraw();
}

function endDraw(event) {
    if(!drawing) return;
    drawing.point=canvasPoint(event);
    const {anchor,point}=drawing;
    $('rx').value=Math.min(anchor.x,point.x);
    $('ry').value=Math.min(anchor.y,point.y);
    $('rw').value=Math.abs(point.x-anchor.x)+1;
    $('rh').value=Math.abs(point.y-anchor.y)+1;
    drawing=null;
    redraw();
}

function addRegion() {
    if(!previewData) return;
    const sheet=previewData.sheets[selected];
    const x=Number($('rx').value), y=Number($('ry').value);
    const width=Number($('rw').value), height=Number($('rh').value);
    const tolerance=[Number($('tol-r').value),Number($('tol-g').value),Number($('tol-b').value)];
    if(![x,y,width,height].every(Number.isInteger) || width<1 || height<1 ||
       x<0 || y<0 || x>=sheet.width || y>=sheet.height ||
       x+width>sheet.width || y+height>sheet.height) {
        setStatus($('reader-status'),'Enter bounds inside the card.');
        return;
    }
    if(tolerance.some(value => !Number.isInteger(value) || value<0 || value>255)) {
        setStatus($('reader-status'),'Allowances must be 0–255 gray levels per channel.');
        return;
    }
    sheet.regions.push({x,y,width,height,tolerance});
    renderRegionList(); redraw();
    setStatus($('reader-status'),'Region added. Plan again to include it.');
}

function clearRegions() {
    if(!previewData) return;
    previewData.sheets[selected].regions=[];
    renderRegionList(); redraw();
    setStatus($('reader-status'),'Sheet regions cleared. Plan again to include it.');
}

function renderRegionList() {
    const sheet=previewData.sheets[selected];
    const list=$('region-list');
    if(!sheet.regions.length) {
        list.innerHTML='<p class="note">No protected regions on this sheet.</p>';
        return;
    }
    const items=sheet.regions.map((region,index) => {
        const row=document.createElement('li');
        const tolerance=(region.tolerance ?? sheet.tolerance ?? [0,0,0]).join(' / ');
        row.textContent=`#${index+1} · ${region.x},${region.y} ${region.width}×${region.height} · Δ ${tolerance} · `;
        const remove=document.createElement('button');
        remove.textContent='Remove';
        remove.onclick=() => { sheet.regions.splice(index,1); renderRegionList(); redraw(); };
        row.append(remove);
        return row;
    });
    const wrapper=document.createElement('ul');
    wrapper.append(...items);
    list.replaceChildren(wrapper);
}

function renderPlan(data) {
    const target=$('plan-out');
    if(!data.feasible) {
        const message=document.createElement('p');
        message.className='bad';
        message.textContent=data.message;
        target.replaceChildren(message);
        return;
    }
    const heading=document.createElement('p');
    heading.className='good';
    heading.textContent=`Feasible · ${data.cleanings} cleaning(s)`;
    const summary=document.createElement('p');
    summary.className='note';
    summary.textContent=(data.cleaning_gaps.length
        ? `Cleanings after sheet: ${data.cleaning_gaps.map(gap => gap+1).join(', ')}. `
        : 'No cleanings needed. ')
        + 'Feeding directions below; the record starts prefilled from this plan.';
    const table=document.createElement('table');
    const head=document.createElement('thead');
    const headRow=document.createElement('tr');
    ['#','Sheet','Feeding','Cleaned before','Allowed'].forEach(label => {
        const cell=document.createElement('th'); cell.textContent=label; headRow.append(cell);
    });
    head.append(headRow);
    const body=document.createElement('tbody');
    for(const sheet of data.sheets) {
        const row=document.createElement('tr');
        const cells=[sheet.number,sheet.name,sheet.orientation_label ?? '—',
                     sheet.cleaned_before ? 'yes' : 'no',
                     (sheet.allowed_orientations ?? []).join(', ')];
        for(const value of cells) {
            const cell=document.createElement('td'); cell.textContent=String(value); row.append(cell);
        }
        body.append(row);
    }
    table.append(head,body);
    target.replaceChildren(heading,summary,table);
}

function renderVerify(data) {
    const target=$('verify-out');
    const heading=document.createElement('p');
    heading.className=data.passed ? 'good' : 'bad';
    heading.textContent=data.passed
        ? `Passed · ${data.sheets.length} sheets · ${data.cleanings} cleaning(s)`
        : `Out of tolerance · ${data.violations} location(s) on ${data.sheets.filter(sheet => !sheet.passed).length} sheet(s)`;
    const cards=data.sheets.map(sheet => {
        const article=document.createElement('article');
        article.className='sheet';
        const title=document.createElement('p');
        title.className=sheet.passed ? 'good' : 'bad';
        title.textContent=`${sheet.number}. ${sheet.name} · ${sheet.orientation_label} · `
            + (sheet.cleaned_before ? 'cleaned before' : 'no cleaning') + ' · '
            + (sheet.passed ? 'within tolerance' : 'out of tolerance');
        const actualCaption=document.createElement('p');
        actualCaption.className='note';
        actualCaption.textContent='Actual composite, reading direction (includes transferred ink)';
        const image=document.createElement('img');
        image.src=imageURL(sheet.images.composite);
        image.alt=`${sheet.name} actual composite`;
        const cleanCaption=document.createElement('p');
        cleanCaption.className='note';
        cleanCaption.textContent='Clean composite';
        const clean=document.createElement('img');
        clean.src=imageURL(sheet.images.clean);
        clean.alt=`${sheet.name} clean composite`;
        const platesCaption=document.createElement('p');
        platesCaption.className='note';
        platesCaption.textContent='Plates for platemaking (screened, registered, reading direction)';
        article.append(title,actualCaption,image,cleanCaption,clean);
        if(sheet.plates) {
            const plates=new DocumentFragment();
            for(const name of ['C','M','Y','K']) {
                const plateImage=document.createElement('img');
                plateImage.src=imageURL(sheet.plates[name]);
                plateImage.alt=`${sheet.name} ${name} plate`;
                const caption=document.createElement('p');
                caption.className='meta'; caption.textContent=`${name} plate`;
                plates.append(caption,plateImage);
            }
            article.append(platesCaption,plates);
        }
        if(sheet.violations.length) {
            const list=document.createElement('ul');
            for(const violation of sheet.violations) {
                const row=document.createElement('li');
                row.className='bad';
                row.textContent=`Paper point ${violation.x}, ${violation.y} `
                    + `(feed ${violation.feed.x}, ${violation.feed.y}) · `
                    + `difference ${violation.difference.join(' / ')} · `
                    + `allowed ${violation.tolerance.join(' / ')}`;
                list.append(row);
            }
            article.append(list);
        }
        return article;
    });
    target.replaceChildren(heading,...cards);
}

$('plan').onclick=planRun;
$('preview').onclick=previewOrder;
$('verify').onclick=verifyRun;
$('sheet-picker').onchange=event => selectSheet(Number(event.target.value));
$('view-kind').onchange=showView;
$('add-region').onclick=addRegion;
$('clear-regions').onclick=clearRegions;
$('save-view').onclick=() => {
    const sheet=previewData?.sheets[selected];
    if(sheet) savePNG(sheet.images[$('view-kind').value],
                      `sheet-${sheet.number}-${$('view-kind').value}.png`);
};
$('download-zip').onclick=() => {
    if(verifyData) saveZip(verifyData.zip,verifyData.zip_name ?? 'actual-run.zip');
};
$('board').addEventListener('pointerdown',beginDraw);
$('board').addEventListener('pointermove',event => { if(drawing) moveDraw(event); });
$('board').addEventListener('pointerup',endDraw);
$('board').addEventListener('pointercancel',endDraw);
setStatus($('order-status'),'Paste a delivery order, then Preview or Plan.');
