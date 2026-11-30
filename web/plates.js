const names = {
    proof: 'Composite proof', gamut: 'Out-of-gamut locator',
    C: 'Cyan plate', M: 'Magenta plate', Y: 'Yellow plate', K: 'Black plate',
};
export function preview(image, label, data, plate) {
    label.textContent = names[plate];
    image.alt = names[plate];
    if (data) image.src = `data:image/png;base64,${data.images[plate]}`;
    else image.removeAttribute('src');
    image.hidden = !data;
}
