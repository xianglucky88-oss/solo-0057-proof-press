import {toBase64} from './bytes.js';

const hues=[8,150,265,45,200,320];

export function artwork(index) {
    const width=360, height=240;
    const canvas=document.createElement('canvas');
    canvas.width=width; canvas.height=height;
    const ctx=canvas.getContext('2d');
    const hue=hues[index%hues.length];
    ctx.fillStyle=`hsl(${hue}, 45%, 92%)`;
    ctx.fillRect(0,0,width,height);
    // A 10% band stands in for edges reserved for bleed.
    const bx=Math.round(width*.1), by=Math.round(height*.1);
    ctx.fillStyle=`hsl(${hue}, 55%, 78%)`;
    ctx.fillRect(bx,by,width-2*bx,height-2*by);
    ctx.fillStyle=`hsl(${hue}, 60%, 96%)`;
    ctx.fillRect(bx+18,by+44,width-2*(bx+18),height-2*(by+44)-18);
    ctx.fillStyle=`hsl(${hue}, 70%, 45%)`;
    ctx.beginPath();
    ctx.moveTo(bx+12,by+36); ctx.lineTo(bx+36,by+12); ctx.lineTo(bx+60,by+36);
    ctx.closePath(); ctx.fill();
    ctx.fillStyle=`hsl(${hue}, 70%, 30%)`;
    ctx.font='bold 40px system-ui, sans-serif';
    ctx.textAlign='center'; ctx.textBaseline='middle';
    ctx.fillText(`LABEL ${index+1}`,width/2,height/2+10);
    const data=ctx.getImageData(0,0,width,height);
    return {width,height,pixels:toBase64(data.data)};
}
