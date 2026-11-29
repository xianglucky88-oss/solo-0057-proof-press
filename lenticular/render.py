"""Rendering of proofs, tolerance overlays and the delivered grayscale plate."""
from .png import encode_png

FAIL_MARK = (220, 38, 38)


def marked_proof(width, height, rgb, cells):
    """Proof RGB with every out-of-tolerance cell painted with the alert color."""
    marked = bytearray(rgb)
    for index, cell in enumerate(cells):
        if not cell['ok']:
            start = index * 3
            marked[start:start + 3] = bytes(FAIL_MARK)
    return encode_png(width, height, bytes(marked))


def grayscale_plate(width, height, plate):
    """Pre-registration plate: black cell = full ink (0), white cell = paper (255)."""
    return encode_png(width, height, bytes(0 if value else 255 for value in plate), color=False)


def render_package(order, plate, angle_proofs):
    width, height = order.width, order.height
    images = {
        'plate': grayscale_plate(width, height, plate),
    }
    reports = []
    for index, result in enumerate(angle_proofs):
        images[f'angle{index}'] = encode_png(width, height, result['rgb'])
        images[f'angle{index}-marked'] = marked_proof(width, height, result['rgb'], result['cells'])
        reports.append({
            'failures': result['failures'],
            'maximum_gap': result['maximum_gap'],
            'cells': result['cells'],
        })
    return images, reports
