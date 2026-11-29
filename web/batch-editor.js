import { fetchJson } from './batch-request.js';

const $ = id => document.getElementById(id);

let sampleDocument = null;
let editorDocument = null;

export function currentDocument() {
    return editorDocument;
}

export async function loadSample() {
    if (!sampleDocument) sampleDocument = await fetchJson('/api/batch/sample');
    editorDocument = structuredClone(sampleDocument);
    $('batch-json').value = JSON.stringify(editorDocument, null, 2);
    syncRunForm(editorDocument);
    return editorDocument;
}

export function readEditor() {
    const text = $('batch-json').value.trim();
    if (!text) throw new Error('交付单为空，请载入示例或粘贴批次 JSON。');
    let batchDoc;
    try {
        batchDoc = JSON.parse(text);
    } catch (error) {
        throw new Error(`交付单 JSON 无法解析：${error.message}`);
    }
    editorDocument = batchDoc;
    syncRunForm(batchDoc);
    return batchDoc;
}

function syncRunForm(batchDoc) {
    const cards = batchDoc.cards ?? [];
    const host = $('run-steps');
    host.replaceChildren();
    cards.forEach((card, index) => {
        const row = document.createElement('div');
        row.className = 'run-row';
        const allowed = card.orientations ?? ['normal'];
        const orientation = document.createElement('select');
        orientation.innerHTML = allowed.map(value => {
            const label = value === 'reversed' ? '转半圈' : '正向';
            return `<option value="${value}">${label}</option>`;
        }).join('');
        const cleanable = (card.clean_before_gaps ?? []).map(g => g + 1);
        const clean = document.createElement('label');
        clean.className = 'clean-toggle';
        clean.innerHTML = `<input type="checkbox" class="clean-before" ${cleanable.length ? '' : 'disabled'}> `
            + (cleanable.length ? `张前清洁（允许空档 ${cleanable.join('、')}）` : '无可清洁空档');
        row.append(`第 ${index + 1} 张 · ${card.name ?? ''}：`, orientation, clean);
        host.append(row);
    });
}

export function readRunSteps() {
    const document = readEditor();
    const rows = [...$('run-steps').querySelectorAll('.run-row')];
    if (rows.length !== (document.cards ?? []).length) {
        throw new Error('实印步骤与交付单张数不一致，请重新载入交付单。');
    }
    const steps = rows.map(row => ({
        orientation: row.querySelector('select').value,
        clean_before: row.querySelector('.clean-before').checked,
    }));
    return { batch: document, steps };
}
