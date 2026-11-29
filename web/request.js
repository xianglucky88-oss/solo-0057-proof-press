async function post(path, payload) {
    const response = await fetch(path, {
        method: 'POST',
        headers: {'Content-Type': 'application/json'},
        body: JSON.stringify(payload),
    });
    const data = await response.json();
    if (!response.ok) throw new Error(data.error ?? `HTTP ${response.status}`);
    return data;
}

export function requestProof(input, settings) {
    return post('/api/proof', {...input, settings});
}

export function requestPlate(input, settings, plate) {
    return post('/api/plate', {...input, settings, plate});
}

export function requestRetouch(input, settings, document) {
    return post('/api/retouch', {...input, settings, ...document});
}
