async function postBatch(url, document, signal) {
    const response = await fetch(url, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(document),
        signal,
    });
    const data = await response.json();
    if (!response.ok) throw new Error(data.error ?? `HTTP ${response.status}`);
    return data;
}

export function planBatch(document, signal) {
    return postBatch('/api/batch/plan', document, signal);
}

export function verifyBatch(document, signal) {
    return postBatch('/api/batch/verify', document, signal);
}

export async function fetchJson(url) {
    const response = await fetch(url);
    const data = await response.json();
    if (!response.ok) throw new Error(data.error ?? `HTTP ${response.status}`);
    return data;
}
