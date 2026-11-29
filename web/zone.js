// Draws the ink zone and fine-type rectangles over the proof preview. Positions
// are source pixels; the overlay is positioned over the rendered image box.
export function drawZone(overlay, image, settings, rasterSize) {
    overlay.replaceChildren();
    const zone = settings.zone;
    if (!zone || !image.src || image.hidden) {
        overlay.hidden = true;
        return;
    }
    const width = rasterSize?.width || image.naturalWidth;
    const height = rasterSize?.height || image.naturalHeight;
    const scaleX = image.clientWidth / width;
    const scaleY = image.clientHeight / height;
    const [zx, zy, zw, zh] = zone.rect;
    const zoneBox = document.createElement('div');
    zoneBox.className = 'zone-box';
    Object.assign(zoneBox.style, {
        left: `${zx * scaleX}px`, top: `${zy * scaleY}px`,
        width: `${zw * scaleX}px`, height: `${zh * scaleY}px`,
    });
    overlay.appendChild(zoneBox);
    for (const rect of zone.fine) {
        const [fx, fy, fw, fh] = rect;
        const fineBox = document.createElement('div');
        fineBox.className = 'fine-box';
        fineBox.title = 'Fine-type rectangle';
        Object.assign(fineBox.style, {
            left: `${fx * scaleX}px`, top: `${fy * scaleY}px`,
            width: `${fw * scaleX}px`, height: `${fh * scaleY}px`,
        });
        overlay.appendChild(fineBox);
    }
    overlay.hidden = false;
}

export function clearZone(overlay) {
    overlay.replaceChildren();
    overlay.hidden = true;
}
