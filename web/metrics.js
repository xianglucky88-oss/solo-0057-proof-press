export function metrics(target, values) {
    target.replaceChildren();
    if (values.calibration) {
        const info = values.calibration;
        const row = document.createElement('p');
        const total = info.pixels || 0;
        const share = total ? (100 * info.unreachable / total).toFixed(1) : '0.0';
        row.textContent = `Calibration ${info.id} · ${info.paper} · blank RGB `
            + `${info.blank.join(', ')} · out-of-gamut ${info.unreachable}/${total}`
            + ` (${share}%) · worst gap ${info.worst_residual} · `
            + `${info.combinations} measured combinations`;
        target.appendChild(row);
    }
    for (const [label, data] of [['Separated', values.separated],
                                 ['Registered', values.registered]]) {
        if (!data) continue;
        const row = document.createElement('p');
        const perPlate = ['C', 'M', 'Y', 'K']
            .map((name, i) => `${name} ${data.means[i].toFixed(1)}%`);
        row.textContent = `${label} · ${perPlate.join(' · ')} · Peak ${data.maximum.toFixed(1)}%`;
        target.appendChild(row);
    }
}
