import {fromBase64} from './bytes.js';

export async function postJSON(path,body,signal) {
    const response=await fetch(path,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body),signal});
    const data=await response.json();
    if(!response.ok) throw new Error(data.error ?? `HTTP ${response.status}`);
    return data;
}

export function imageURL(base64) {
    return `data:image/png;base64,${base64}`;
}

export function savePNG(base64,name) {
    const url=URL.createObjectURL(new Blob([fromBase64(base64)],{type:'image/png'}));
    const anchor=document.createElement('a');
    anchor.href=url;
    anchor.download=name;
    anchor.click();
    setTimeout(() => URL.revokeObjectURL(url),30000);
}

export function saveZip(base64,name) {
    const url=URL.createObjectURL(new Blob([fromBase64(base64)],{type:'application/zip'}));
    const anchor=document.createElement('a');
    anchor.href=url;
    anchor.download=name;
    anchor.click();
    setTimeout(() => URL.revokeObjectURL(url),30000);
}
