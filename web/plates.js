const names = {
    proof: 'Composite proof', C: 'Cyan plate', M: 'Magenta plate',
    Y: 'Yellow plate', K: 'Black plate',
    retouchFilm: 'Retouch film (white = opening, black = opaque)',
    lowPlate: 'Actual plate · low exposure',
    highPlate: 'Actual plate · high exposure',
    proofLow: 'Composite proof · low exposure',
    proofHigh: 'Composite proof · high exposure',
};

export function preview(image, label, data, plate) {
    label.textContent = names[plate];
    image.alt = names[plate];
    if (data && data.images && data.images[plate]) {
        image.src = `data:image/png;base64,${data.images[plate]}`;
        image.hidden = false;
    } else {
        image.removeAttribute('src');
        image.hidden = true;
    }
}
