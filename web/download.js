import {fromBase64} from './bytes.js';

export function download(text,type,name) {
    const url=URL.createObjectURL(new Blob([fromBase64(text)],{type}));
    const anchor=document.createElement('a');
    anchor.href=url;
    anchor.download=name;
    anchor.click();
    setTimeout(() => URL.revokeObjectURL(url),30000);
}
