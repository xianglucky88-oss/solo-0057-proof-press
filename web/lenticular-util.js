// Base64 and binary cell helpers shared by the lenticular station.
export function toBase64(bytes) {
    const chunks = [];
    for (let i = 0; i < bytes.length; i += 16000) {
        chunks.push(String.fromCharCode(...bytes.subarray(i, i + 16000)));
    }
    return btoa(chunks.join(''));
}

export function fromBase64(text) {
    return Uint8Array.from(atob(text), char => char.charCodeAt(0));
}

// Decode an image file and resample it onto the work order's cell grid,
// returning a flattened RGB array (one triplet per cell, row-major).
export async function decodeGrid(file, width, height) {
    if (file.size > 16 * 1024 * 1024) throw new Error('请选择 16 MiB 以内的图像。');
    const bitmap = await createImageBitmap(file);
    try {
        const canvas = document.createElement('canvas');
        canvas.width = width;
        canvas.height = height;
        const ctx = canvas.getContext('2d');
        ctx.imageSmoothingEnabled = true;
        ctx.drawImage(bitmap, 0, 0, width, height);
        const data = ctx.getImageData(0, 0, width, height).data;
        const rgb = [];
        for (let i = 0; i < width * height; i += 1) {
            rgb.push(data[i * 4], data[i * 4 + 1], data[i * 4 + 2]);
        }
        return rgb;
    } finally {
        bitmap.close();
    }
}

export function readJsonFile(file) {
    return new Promise((resolve, reject) => {
        const reader = new FileReader();
        reader.onerror = () => reject(new Error('文件读取失败。'));
        reader.onload = () => {
            try { resolve(JSON.parse(reader.result)); }
            catch (error) { reject(new Error('JSON 解析失败：' + error.message)); }
        };
        reader.readAsText(file);
    });
}

export function downloadBytes(bytes, type, name) {
    const url = URL.createObjectURL(new Blob([bytes], { type }));
    const anchor = document.createElement('a');
    anchor.href = url;
    anchor.download = name;
    anchor.click();
    setTimeout(() => URL.revokeObjectURL(url), 30000);
}
