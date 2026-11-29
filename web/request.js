export async function requestProof(input,settings,signal) {
    const response=await fetch('/api/proof',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({...input,settings}),signal});
    const data=await response.json();
    if (!response.ok) throw new Error(data.error ?? `HTTP ${response.status}`);
    return data;
}

export async function requestMeasure(width,height,measurements,signal) {
    const response=await fetch('/api/measure',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({width,height,measurements}),signal});
    const data=await response.json();
    if (!response.ok) {
        const error=new Error(data.error ?? `HTTP ${response.status}`);
        error.plates=data.plates;
        throw error;
    }
    return data;
}
