// Minimal ZIP writer (STORE, no compression) for bundling proof PNGs.
function crc32(bytes) {
    let crc = ~0;
    for (let i = 0; i < bytes.length; i += 1) {
        crc ^= bytes[i];
        for (let bit = 0; bit < 8; bit += 1) {
            crc = (crc >>> 1) ^ (0xedb88320 & -(crc & 1));
        }
    }
    return ~crc >>> 0;
}

const encoder = new TextEncoder();

function u16(value) {
    return [value & 255, (value >>> 8) & 255];
}

function u32(value) {
    return [value & 255, (value >>> 8) & 255, (value >>> 16) & 255, (value >>> 24) & 255];
}

export function buildZip(entries) {
    const chunks = [];
    const central = [];
    let offset = 0;
    for (const { name, bytes } of entries) {
        const nameBytes = encoder.encode(name);
        const crc = crc32(bytes);
        const local = [
            ...u32(0x04034b50), ...u16(20), ...u16(0), ...u16(0), ...u16(0), ...u16(0),
            ...u32(crc), ...u32(bytes.length), ...u32(bytes.length),
            ...u16(nameBytes.length), ...u16(0),
        ];
        chunks.push(Uint8Array.from(local), nameBytes, bytes);
        central.push([
            ...u32(0x02014b50), ...u16(20), ...u16(20), ...u16(0), ...u16(0), ...u16(0),
            ...u16(0), ...u32(crc), ...u32(bytes.length), ...u32(bytes.length),
            ...u16(nameBytes.length), ...u16(0), ...u16(0), ...u16(0), ...u16(0),
            ...u32(0), ...u32(offset),
        ], nameBytes);
        offset += local.length + nameBytes.length + bytes.length;
    }
    const centralStart = offset;
    let centralSize = 0;
    for (const part of central) {
        const block = part instanceof Uint8Array ? part : Uint8Array.from(part);
        chunks.push(block);
        centralSize += block.length;
    }
    const end = Uint8Array.from([
        ...u32(0x06054b50), ...u16(0), ...u16(0), ...u16(entries.length), ...u16(entries.length),
        ...u32(centralSize), ...u32(centralStart), ...u16(0),
    ]);
    chunks.push(end);
    return new Blob(chunks, { type: 'application/zip' });
}
