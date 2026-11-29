// Fold-over window workbench: builds the work-order payload, calls the API and
// shows each die-cut / crease carton with its image origin in sheet space.

const $=id => document.getElementById(id);
const status = text => { $('status').textContent=text; };
const setFailure = text => { $('failure').textContent=text || ''; };

const state = {front:{}, back:{}, result:undefined, controller:undefined,
               orderDocument:undefined};

function integers(text, name) {
    const parts=String(text).split(/[,\s]+/).filter(Boolean).map(Number);
    if(parts.some(value => !Number.isInteger(value)))
        throw new Error(`${name} must be whole numbers.`);
    return parts;
}

function parsePairs(text, name) {
    const rows=String(text).split(/\n|;/).map(line => line.trim()).filter(Boolean);
    return rows.map(row => {
        const parts=integers(row, name);
        if(parts.length!==2)
            throw new Error(`${name} entries must be integer pairs.`);
        return parts;
    });
}

function parseRect(text, name) {
    const parts=integers(text, name);
    if(parts.length!==4)
        throw new Error(`${name} must be four integers: x, y, width, height.`);
    return {x:parts[0], y:parts[1], width:parts[2], height:parts[3]};
}

function parseTolerance(text) {
    const parts=integers(text, 'Tolerance');
    if(parts.length!==3)
        throw new Error('Tolerance must be three integers: r, g, b.');
    return parts;
}

function hexToRgb(text) {
    const value=parseInt(text.slice(1),16);
    return [(value>>16)&255, (value>>8)&255, value&255];
}

function orderFromForm() {
    const windowRect=parseRect($('window').value, 'Window');
    const crease=Number($('crease').value);
    if(!Number.isInteger(crease)) throw new Error('Crease must be a whole cell edge.');
    const size=windowRect.width*windowRect.height;
    let signature;
    if($('sig-uniform').checked) {
        const rgb=hexToRgb($('sig-color').value);
        signature=Array.from({length:size}, () => rgb.slice());
    } else {
        let parsed;
        try { parsed=JSON.parse($('signature').value); }
        catch { throw new Error('Signature JSON is invalid.'); }
        if(!Array.isArray(parsed) || parsed.length!==size
           || parsed.some(entry => !Array.isArray(entry) || entry.length!==3))
            throw new Error(`Signature needs ${size} RGB triples.`);
        signature=parsed;
    }
    const glueRows=$('glue').value.split('\n').map(line => line.trim()).filter(Boolean);
    const patchRows=$('patch').value.split('\n').map(line => line.trim()).filter(Boolean);
    return {
        crease,
        window:windowRect,
        glue:glueRows.map(row => parseRect(row, 'Glue')),
        signature,
        tolerance:parseTolerance($('tolerance').value),
        patch:patchRows.map(row => parseRect(row, 'Patch')),
        dies:parsePairs($('dies').value || '0,0', 'Die-cut offsets'),
        creases:($('creases').value || String(crease)).split(/\n|;/)
            .map(line => line.trim()).filter(Boolean)
            .map(line => {
                const value=Number(line);
                if(!Number.isInteger(value)) throw new Error('Crease edges must be integers.');
                return value;
            }),
    };
}

function settingsFromForm() {
    const paper=$('paper').value;
    const cell=Number($('cell').value);
    if(!Number.isInteger(cell) || cell<0 || cell>16)
        throw new Error('Screen cell must be an integer 0–16.');
    return {cell, paper};
}

function payload() {
    const body={...state.front, settings:settingsFromForm(), ...orderFromForm()};
    if(state.back && state.back.pixels) {
        body.backpixels=state.back.pixels;
        body.backwidth=state.back.width;
        body.backheight=state.back.height;
    }
    return body;
}

function renderViews(result) {
    const select=$('view');
    select.replaceChildren();
    if(result) {
        result.conditions.forEach(condition => {
            const option=document.createElement('option');
            option.value=`carton-${condition.index}`;
            option.textContent=`Carton ${condition.index} · die ${condition.die.join(',')} · crease ${condition.crease}`;
            select.append(option);
        });
        select.value=select.options[0]?.value ?? '';
    }
    show();
}

function show() {
    const result=state.result;
    if(!result) {
        $('image').removeAttribute('src');
        $('image').hidden=true;
    } else {
        const key=$('view').value;
        $('image').src=`data:image/png;base64,${result.images[key]}`;
        $('image').hidden=false;
        $('image').alt=key;
    }
    $('save').disabled=$('bundle').disabled=!result;
    const readings=$('readings');
    readings.replaceChildren();
    if(result) {
        result.conditions.forEach(condition => {
            const row=document.createElement('p');
            const windowText=condition.signature.pass ? 'window ok'
                : `${condition.signature.mismatches.length} window misses`;
            const glueText=condition.glueCheck.pass ? 'glue clean'
                : `${condition.glueCheck.inkPixels} glue leaks`;
            row.textContent=`Carton ${condition.index}: ${windowText} · ${glueText} · origin `
                +`(${condition.origin[0]}, ${condition.origin[1]}) · `
                +`${condition.outline.width}×${condition.outline.height}`;
            readings.append(row);
        });
        const retouch=document.createElement('p');
        retouch.textContent=`Re-image `
            +`${result.retouch.plates.length ? result.retouch.plates.join(', ') : 'no'} `
            +`back plate(s) · ${result.retouch.dotChanges} dot change(s)`;
        readings.append(retouch);
    }
}

async function run() {
    state.controller?.abort();
    const pending=new AbortController();
    state.controller=pending;
    setFailure('');
    status('Solving fold proof…');
    let body;
    try { body=payload(); }
    catch(error) { status(error.message); return; }
    try {        const response=await fetch('/api/fold',{method:'POST',
            headers:{'Content-Type':'application/json'},
            body:JSON.stringify(body),signal:pending.signal});
        const data=await response.json();
        if(pending.signal.aborted) return;
        if(!response.ok) {
            if(response.status===422) {
                // Keep the previously usable proof on screen.
                const parts=(data.failures||[]).slice(0,6).map(failure => {
                    const where=failure.landing ? ` at ${failure.landing.join(',')}` : '';
                    return `condition ${failure.condition} ${failure.item}${where} (${failure.reason})`;
                });
                setFailure(`No single plate set proves every condition. ${parts.join('; ')}`);
                status('Work order rejected — previous proof kept.');
                return;
            }
            throw new Error(data.error ?? `HTTP ${response.status}`);
        }
        state.result=data;
        renderViews(data);
        status('Fold proof ready.');
    } catch(error) { if(!pending.signal.aborted) status(error.message); }
}

async function readImage(input) {
    const file=input.files?.[0];
    if(!file) return {};
    const {decode}=await import('./image.js');
    return decode(file);
}

$('front-file').onchange=async event => {
    try {
        state.front=await readImage(event.target);
        $('source').textContent=`Front: ${event.target.files[0].name}`;
    } catch(error) { status(error.message); }
};
$('back-file').onchange=async event => {
    try { state.back=await readImage(event.target); }
    catch(error) { status(error.message); }
};
$('order-file').onchange=async event => {
    const file=event.target.files?.[0];
    if(!file) return;
    try {
        loadOrder(JSON.parse(await file.text()));
        status('Work order loaded.');
    } catch(error) { status(error.message); }
};
$('sig-uniform').onchange=() => { $('signature').hidden=$('sig-uniform').checked; };
$('view').onchange=show;
$('run').onclick=run;
$('save').onclick=async () => {
    if(!state.result) return;
    const {download}=await import('./download.js');
    download(state.result.images[$('view').value], 'image/png', `fold-${$('view').value}.png`);
};
$('bundle').onclick=async () => {
    if(!state.result) return;
    const {download}=await import('./download.js');
    download(state.result.zip, 'application/zip', 'fold-plates.zip');
};

function loadOrder(document) {
    state.orderDocument=document;
    const windowRect=document.window;
    if(windowRect)
        $('window').value=[windowRect.x, windowRect.y, windowRect.width, windowRect.height].join(',');
    if(document.crease!==undefined) $('crease').value=document.crease;
    if(document.glue) {
        const glues=Array.isArray(document.glue) ? document.glue : [document.glue];
        $('glue').value=glues.map(g => [g.x, g.y, g.width, g.height].join(',')).join('\n');
    }
    if(document.patch) {
        const patches=Array.isArray(document.patch) ? document.patch : [document.patch];
        $('patch').value=patches.map(p => [p.x, p.y, p.width, p.height].join(',')).join('\n');
    }
    if(document.signature) {
        const signature=document.signature;
        const uniform=signature.length>0
            && signature.every(entry => JSON.stringify(entry)===JSON.stringify(signature[0]));
        $('sig-uniform').checked=uniform;
        $('signature').hidden=uniform;
        if(uniform && signature[0]) {
            const [r,g,b]=signature[0];
            $('sig-color').value='#'+[r,g,b].map(v => v.toString(16).padStart(2,'0')).join('');
        } else {
            $('signature').value=JSON.stringify(signature);
        }
    }
    if(document.tolerance) {
        const tolerance=Array.isArray(document.tolerance[0]) ? document.tolerance[0]
                                                              : document.tolerance;
        $('tolerance').value=tolerance.slice(0,3).join(',');
    }
    if(document.dies) $('dies').value=document.dies.map(die => die.join(',')).join('\n');
    if(document.creases) $('creases').value=document.creases.join('\n');
    $('order-summary').textContent='Work order loaded from JSON.';
}

renderViews(undefined);
status('Set the sheet, window, glue and sign-off sample, then make a fold proof.');
