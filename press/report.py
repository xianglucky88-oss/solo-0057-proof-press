"""Assemble plan and run reports with downloadable imagery.

Every composite is rendered in reading direction. Actual-run composites show
roller carry-over across the whole card, including pixels outside protected
regions. Plate grayscale images stay with the card's own screened and
registered plates, exactly as delivered for platemaking.
"""

from .delivery import orientation_label
from .output import encoded
from .package import package
from .png import encode_png
from .separation import PLATES
from .simulation import run

MARK = (220, 32, 48)
RING = (255, 255, 255)


def _mark_violations(width, height, rgb, violations):
    rgb = bytearray(rgb)
    for violation in violations:
        x, y = violation['x'], violation['y']
        for dx in range(-2, 3):
            for dy in range(-2, 3):
                if max(abs(dx), abs(dy)) != 2:
                    continue
                px, py = x + dx, y + dy
                if 0 <= px < width and 0 <= py < height:
                    offset = (py * width + px) * 3
                    rgb[offset:offset + 3] = bytes(RING)
        offset = (y * width + x) * 3
        rgb[offset:offset + 3] = bytes(MARK)
    return bytes(rgb)


def _plate_images(card):
    return {name: encode_png(card.width, card.height,
                             bytes(255 - value for value in plate), color=False)
            for name, plate in zip(PLATES, card.plates)}


def _clean_images(card, record):
    images = {
        'clean': encode_png(card.width, card.height, bytes(record['clean'])),
        'actual': encode_png(card.width, card.height, bytes(record['actual'])),
    }
    images.update(_plate_images(card))
    if record['violations']:
        images['marked'] = encode_png(card.width, card.height, _mark_violations(
            card.width, card.height, record['actual'], record['violations']))
    return images


def _card_payload(card, record):
    images = _clean_images(card, record)
    bundle = package({f'{record["index"] + 1:02d}-{card.name}-{key}': value
                      for key, value in images.items()})
    return {
        'name': card.name,
        'width': card.width,
        'height': card.height,
        'paper': card.paper,
        'orientation': record['orientation'],
        'orientation_label': orientation_label(record['orientation']),
        'clean_before': record['clean_before'],
        'tolerance': card.tolerance,
        'regions': [list(region) for region in card.regions],
        'allowed_orientations': sorted(card.orientations),
        'ok': record['ok'],
        'violations': record['violations'],
        'contact_pixels': sorted(record['touched']),
        'images': {key: encoded(value) for key, value in images.items()},
        'zip': encoded(bundle),
    }


def build_run_report(batch, steps):
    records = run(batch.cards, batch.contacts, steps, batch.clean_gaps)
    cards = [_card_payload(card, record) for card, record in zip(batch.cards, records)]
    cleanings = [index for index, record in enumerate(records) if record['clean_before']]
    return {
        'feasible': all(record['ok'] for record in records),
        'cleanings': len(cleanings),
        'cleaning_cards': [index + 1 for index in cleanings],
        'cleaning_gaps': [index - 1 for index in cleanings],
        'cards': cards,
    }


def build_plan_report(batch, plan):
    if not plan['feasible']:
        return {'feasible': False, 'reason': plan['reason'],
                'cleanings': None, 'cards': []}
    steps = [(entry['orientation'], entry['clean_before']) for entry in plan['steps']]
    report = build_run_report(batch, steps)
    report['plan'] = plan['steps']
    return report
