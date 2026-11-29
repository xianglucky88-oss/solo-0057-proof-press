export function proofSettings(form) {
    const fields = new FormData(form);
    const numeric = key => Number(fields.get(key));
    const rect = (prefix) => [
        numeric(prefix + 'x'), numeric(prefix + 'y'),
        numeric(prefix + 'w'), numeric(prefix + 'h'),
    ];
    const enabled = form.elements['zone-on'].checked;
    const settings = {
        black: numeric('black'),
        ink: numeric('ink'),
        cell: numeric('cell'),
        paper: fields.get('paper'),
        offsets: ['C', 'M', 'Y', 'K'].map(id => [numeric(id + 'x'), numeric(id + 'y')]),
    };
    if (enabled) {
        const fineRows = [...form.querySelectorAll('.fine-row')];
        const fine = fineRows
            .map(row => [...row.querySelectorAll('input')].map(input => Number(input.value)))
            .filter(values => values.every(value => Number.isInteger(value) && value > 0));
        settings.zone = {rect: rect('zone'), cap: numeric('zone-cap'), fine};
    }
    return settings;
}
