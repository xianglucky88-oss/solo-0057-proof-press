import {toBase64} from './bytes.js';

export async function decode(file) {
    if (file.size > 16 * 1024 * 1024) throw new Error('Choose an image under 16 MiB.');
    const bitmap=await createImageBitmap(file);
    try {
        const scale=Math.min(1,512/Math.max(bitmap.width,bitmap.height));
        const canvas=document.createElement('canvas');
        canvas.width=Math.max(1,Math.round(scale*bitmap.width));
        canvas.height=Math.max(1,Math.round(scale*bitmap.height));
        const ctx=canvas.getContext('2d');
        ctx.drawImage(bitmap,0,0,canvas.width,canvas.height);
        const data=ctx.getImageData(0,0,canvas.width,canvas.height);
        return {width:canvas.width,height:canvas.height,pixels:toBase64(data.data)};
    } finally { bitmap.close(); }
}
