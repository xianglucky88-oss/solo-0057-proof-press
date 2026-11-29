// Lenticular station API calls.
import { toBase64 } from './lenticular-util.js';

async function postJson(url, body) {
    const response = await fetch(url, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(body),
    });
    const data = await response.json();
    // 422 still carries proof reports for an imported plate; surface them.
    if (!response.ok && !data.reports) throw new Error(data.error ?? `HTTP ${response.status}`);
    return { ok: response.ok, data };
}

export function solveOrder(order) {
    return postJson('/api/lenticular/solve', order);
}

export function gradeOrder(order, plateBytes) {
    return postJson('/api/lenticular/grade', {
        ...order,
        plate: toBase64(plateBytes),
    });
}

export async function fetchDemo() {
    const response = await fetch('/api/lenticular/demo');
    if (!response.ok) throw new Error('内置示例加载失败。');
    return response.json();
}
