// Calibration record entry: blank paper plus 2–8 measured steps per plate.
const PLATES = ['C', 'M', 'Y', 'K'];
const PLATE_LABEL = {C: 'Cyan', M: 'Magenta', Y: 'Yellow', K: 'Black'};

function number(value, name) {
    const n = Number(value);
    if (!Number.isInteger(n)) throw new Error(`${name} must be a whole number.`);
    return n;
}

function rgbFromInputs(cells, name) {
    const reading = cells.map(input => number(input.value, name));
    if (reading.some(channel => channel < 0 || channel > 255)) {
        throw new Error(`${name} RGB must be between 0 and 255.`);
    }
    return reading;
}

export function readCalibration(root) {
    const paper = root.querySelector('[name="cal-paper"]').value.trim()
        || 'Calibrated paper';
    const blank = rgbFromInputs(
        root.querySelectorAll('[data-cal="blank"] input[type="number"]'),
        'Blank paper');
    if (blank.some(channel => channel <= 0)) {
        throw new Error('Blank paper readings must all be positive.');
    }
    const plates = {};
    for (const plate of PLATES) {
        const rows = [...root.querySelectorAll(`[data-plate="${plate}"] [data-step]`)];
        if (rows.length < 2 || rows.length > 8) {
            throw new Error(`${PLATE_LABEL[plate]} needs 2 to 8 measured steps.`);
        }
        let previousAmount = 0;
        let previousReading = null;
        plates[plate] = rows.map((row, index) => {
            const amount = number(
                row.querySelector('[name="amount"]').value,
                `${PLATE_LABEL[plate]} step ${index + 1} amount`);
            if (amount <= previousAmount || amount > 255) {
                throw new Error(
                    `${PLATE_LABEL[plate]} amounts must rise from 1 to 255.`);
            }
            previousAmount = amount;
            const reading = rgbFromInputs(
                row.querySelectorAll('input[type="number"]'),
                `${PLATE_LABEL[plate]} step ${index + 1} reading`);
            if (reading.some((channel, c) => channel > blank[c])) {
                throw new Error('Readings cannot exceed the blank paper value.');
            }
            if (previousReading
                && reading.some((channel, c) => channel > previousReading[c])) {
                throw new Error(
                    `${PLATE_LABEL[plate]} readings must stay flat or fall as ink rises.`);
            }
            previousReading = reading;
            return {amount, reading};
        });
    }
    return {paper, blank, plates};
}

export function addStep(plateBody) {
    const count = plateBody.querySelectorAll('[data-step]').length;
    if (count >= 8) return;
    const row = document.createElement('div');
    row.className = 'step';
    row.dataset.step = '';
    row.innerHTML = `
        <input aria-label="Ink amount" name="amount" type="number" min="1"
               max="255" required>
        <span class="rgb">
          <input aria-label="Red" type="number" min="0" max="255" required>
          <input aria-label="Green" type="number" min="0" max="255" required>
          <input aria-label="Blue" type="number" min="0" max="255" required>
        </span>
        <button type="button" class="remove-step" title="Remove step">×</button>`;
    plateBody.appendChild(row);
    row.querySelector('.remove-step').onclick = () => {
        if (plateBody.querySelectorAll('[data-step]').length > 2) row.remove();
    };
}

export function buildCalibrationForm(root) {
    root.innerHTML = PLATES.map(plate => `
        <div class="plate-block" data-plate="${plate}">
          <h3>${PLATE_LABEL[plate]} plate</h3>
          <div class="step-head"><span>Ink amount</span><span>Measured RGB</span></div>
          <div class="step-body"></div>
          <button type="button" class="add-step">Add measured step</button>
        </div>`).join('');
    for (const block of root.querySelectorAll('.plate-block')) {
        const body = block.querySelector('.step-body');
        addStep(body);
        addStep(body);
        block.querySelector('.add-step').onclick = () => addStep(body);
    }
}
