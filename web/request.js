export async function requestProof(input,settings,signal) {
    const response=await fetch('/api/proof',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({...input,settings}),signal});
    const data=await response.json();
    if (!response.ok) throw new Error(data.error ?? `HTTP ${response.status}`);
    return data;
}

export async function requestImpose(payload,signal) {
    const response=await fetch('/api/impose',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(payload),signal});
    const data=await response.json();
    if (!response.ok) throw new Error(data.error ?? `HTTP ${response.status}`);
    return data;
}
