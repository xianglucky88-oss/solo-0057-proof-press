// Minimal PNG decoder for importing delivered grayscale (or RGB) black plates.
// Supports 8-bit grayscale and truecolor non-interlaced streams, which is
// exactly what the station exports. Thresholds each cell to the binary
// 1 = full ink / 0 = paper convention.
const THRESHOLD = 128;

function inflate(bytes) {
    // DecompressionStream is available in all modern evergreen browsers.
    const stream = new Response(
        new Blob([bytes]).stream().pipeThrough(new DecompressionStream('deflate')));
    return stream.arrayBuffer();
}

function u32(view, offset) {
    return (view.getUint8(offset) << 24 | view.getUint8(offset + 1) << 16
        | view.getUint8(offset + 2) << 8 | view.getUint8(offset + 3)) >>> 0;
}

function paeth(a, b, c) {
    const p = a + b - c;
    const pa = Math.abs(p - a), pb = Math.abs(p - b), pc = Math.abs(p - c);
    return pa <= pb && pa <= pc ? a : (pb <= pc ? b : c);
}

export async function decodePlatePng(file, width, height) {
    const buffer = await file.arrayBuffer();
    const bytes = new Uint8Array(buffer);
    const view = new DataView(buffer);
    const signature = [137, 80, 78, 71, 13, 10, 26, 10];
    if (!signature.every((value, i) => bytes[i] === value)) {
        throw new Error('不是有效的 PNG 文件。');
    }
    let offset = 8;
    let bitDepth, colorType, widthPx = 0, heightPx = 0;
    const idat = [];
    while (offset < bytes.length) {
        const length = u32(view, offset);
        const kind = String.fromCharCode(...bytes.slice(offset + 4, offset + 8));
        const dataStart = offset + 8;
        if (kind === 'IHDR') {
            widthPx = u32(view, dataStart);
            heightPx = u32(view, dataStart + 4);
            bitDepth = view.getUint8(dataStart + 8);
            colorType = view.getUint8(dataStart + 9);
            if (view.getUint8(dataStart + 12) !== 0) throw new Error('暂不支持隔行 PNG。');
        } else if (kind === 'IDAT') {
            idat.push(bytes.slice(dataStart, dataStart + length));
        } else if (kind === 'IEND') {
            break;
        }
        offset = dataStart + length + 4;
    }
    if (bitDepth !== 8 || (colorType !== 0 && colorType !== 2)) {
        throw new Error('仅支持 8 位灰度或真彩 PNG。');
    }
    if (widthPx !== width || heightPx !== height) {
        throw new Error(`黑版尺寸 ${widthPx}×${heightPx} 与工单 ${width}×${height} 不一致。`);
    }
    const channels = colorType === 0 ? 1 : 3;
    const raw = new Uint8Array(await inflate(concat(idat)));
    const stride = widthPx * channels;
    const pixels = new Uint8Array(stride * heightPx);
    let source = 0;
    for (let y = 0; y < heightPx; y += 1) {
        const filter = raw[source++];
        const rowStart = y * stride;
        const prevStart = rowStart - stride;
        for (let x = 0; x < stride; x += 1) {
            const current = raw[source++];
            const left = x >= channels ? pixels[rowStart + x - channels] : 0;
            const up = y > 0 ? pixels[prevStart + x] : 0;
            const upLeft = y > 0 && x >= channels ? pixels[prevStart + x - channels] : 0;
            let value;
            if (filter === 0) value = current;
            else if (filter === 1) value = current + left;
            else if (filter === 2) value = current + up;
            else if (filter === 3) value = current + ((left + up) >> 1);
            else value = current + paeth(left, up, upLeft);
            pixels[rowStart + x] = value & 255;
        }
    }
    const plate = new Uint8Array(widthPx * heightPx);
    for (let i = 0; i < plate.length; i += 1) {
        const sample = colorType === 0 ? pixels[i] : (pixels[i * 3] + pixels[i * 3 + 1] + pixels[i * 3 + 2]) / 3;
        plate[i] = sample < THRESHOLD ? 1 : 0;   // dark = ink
    }
    return plate;
}

function concat(chunks) {
    const total = chunks.reduce((sum, chunk) => sum + chunk.length, 0);
    const out = new Uint8Array(total);
    let offset = 0;
    for (const chunk of chunks) { out.set(chunk, offset); offset += chunk.length; }
    return out;
}

// A raw .bin/.dat file must already hold one binary byte per cell.
export async function decodeRawPlate(file, cells) {
    const bytes = new Uint8Array(await file.arrayBuffer());
    if (bytes.length !== cells) throw new Error(`裸黑版需含 ${cells} 个字节，实际 ${bytes.length}。`);
    if (bytes.some(value => value !== 0 && value !== 1)) {
        throw new Error('裸黑版必须是二值字节（1 满墨，0 露纸）。');
    }
    return bytes;
}

export async function decodePlateFile(file, width, height) {
    if (file.name.toLowerCase().endsWith('.png')) {
        return decodePlatePng(file, width, height);
    }
    return decodeRawPlate(file, width * height);
}
