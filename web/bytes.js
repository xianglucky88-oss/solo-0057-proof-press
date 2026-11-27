export function toBase64(bytes) {
    const chunks=[];
    for(let i=0;i<bytes.length;i+=16000) chunks.push(String.fromCharCode(...bytes.subarray(i,i+16000)));
    return btoa(chunks.join(''));
}
export function fromBase64(text) {
    return Uint8Array.from(atob(text), char => char.charCodeAt(0));
}
