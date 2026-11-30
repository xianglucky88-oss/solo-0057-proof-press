export async function requestProof(input, settings, signal) {
    const response = await fetch('/api/proof', {
        method: 'POST',
        headers: {'Content-Type': 'application/json'},
        body: JSON.stringify({...input, settings}),
        signal,
    });
    const data = await response.json();
    if (!response.ok) throw new Error(data.error ?? `HTTP ${response.status}`);
    return data;
}

async function jsonRequest(url, options) {
    const response = await fetch(url, options);
    const data = await response.json();
    if (!response.ok) throw new Error(data.error ?? `HTTP ${response.status}`);
    return data;
}

export const listCalibrations = () =>
    jsonRequest('/api/calibrations').then(data => data.calibrations);

export const saveCalibration = document =>
    jsonRequest('/api/calibrations', {
        method: 'POST',
        headers: {'Content-Type': 'application/json'},
        body: JSON.stringify(document),
    });

export const listJobs = () => jsonRequest('/api/jobs').then(data => data.jobs);

export const getJob = id => jsonRequest(`/api/jobs/${id}`);
