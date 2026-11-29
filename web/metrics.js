function line(label, data) {
    const row = document.createElement('p');
    const values = ['C', 'M', 'Y', 'K'].map((name, i) =>
        `${name} ${data.means[i].toFixed(1)}%`);
    row.textContent = `${label} · ${values.join(' · ')} · Peak ${data.maximum.toFixed(1)}%`;
    return row;
}

export function metrics(target, values) {
    const nodes = [line('Separated', values.separated),
                   line('Registered', values.registered)];
    target.replaceChildren(...nodes);
}

export function retouchMetrics(target, values) {
    const nodes = [
        line('Registered · low exposure', values.low),
        line('Registered · high exposure', values.high),
    ];
    const summary = document.createElement('p');
    summary.textContent = `${values.plate} plate · openings blacked: ${values.blacked}`;
    target.replaceChildren(summary, ...nodes);
}
