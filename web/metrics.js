function plateRow(label, data) {
    const row = document.createElement('p');
    const values = ['C', 'M', 'Y', 'K'].map((name, i) => `${name} ${data.means[i].toFixed(1)}%`);
    row.textContent = `${label} · ${values.join(' · ')} · Peak ${data.maximum.toFixed(1)}%`;
    return row;
}

function zoneRow(zone) {
    const row = document.createElement('p');
    row.className = 'zone-metric';
    const names = ['C', 'M', 'Y', 'K'];
    const target = names.map((name, i) => `${name} ${zone.targetMeans[i].toFixed(1)}%`).join(' · ');
    const actual = names.map((name, i) => `${name} ${zone.means[i].toFixed(1)}%`).join(' · ');
    row.textContent = `Ink zone cap ${zone.cap}% · target ${target} · printed ${actual}`;
    return row;
}

export function metrics(target, values) {
    const nodes = [
        plateRow('Separated', values.separated),
        plateRow('Registered', values.registered),
    ];
    if (values.zone) nodes.push(zoneRow(values.zone));
    target.replaceChildren(...nodes);
}
