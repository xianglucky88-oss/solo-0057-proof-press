"""Delivery order and batch data model.

A batch describes one continuous press run. Each card carries its own artwork
raster, paper stock and proofing settings. The delivery order fixes the print
sequence, per-card allowed loading orientations, the inter-card gaps in which
cleaning is permitted, the protected regions (reading coordinates) and the
per-channel RGB grayscale tolerance against a clean proof.
"""

from dataclasses import dataclass, field

from .raster import Raster
from .settings import Settings
from .simulation import NORMAL, REVERSED
from .stage import finish_plates
from .separation import separate


@dataclass(frozen=True)
class Card:
    name: str
    width: int
    height: int
    paper: str
    plates: tuple
    settings: Settings
    orientations: frozenset
    clean_before_gaps: frozenset
    regions: tuple
    tolerance: int

    @property
    def protected_pixels(self):
        key = (self.width, self.height, self.regions)
        if key not in _protected_cache:
            _protected_cache[key] = _region_pixels(self)
        return _protected_cache[key]


def _region_pixels(card):
    pixels = set()
    for x0, y0, x1, y1 in card.regions:
        for y in range(y0, y1 + 1):
            base = y * card.width
            for x in range(x0, x1 + 1):
                pixels.add(base + x)
    return frozenset(pixels)


_protected_cache = {}


@dataclass(frozen=True)
class Batch:
    cards: tuple
    contacts: tuple
    clean_gaps: frozenset = field(default=frozenset())


def _orientation(value):
    if value in (NORMAL, 'forward', '0', 0):
        return NORMAL
    if value in (REVERSED, 'rotated', '180', 1, 'half-turn'):
        return REVERSED
    raise ValueError(f'Unknown loading orientation: {value!r}.')


def _region(document, index, width, height):
    if not isinstance(document, (list, tuple)) or len(document) != 4:
        raise ValueError(f'Card {index + 1}: protected region needs [x0, y0, x1, y1].')
    if any(type(value) is not int for value in document):
        raise ValueError(f'Card {index + 1}: protected region coordinates must be integers.')
    x0, y0, x1, y1 = document
    if not (0 <= x0 <= x1 < width and 0 <= y0 <= y1 < height):
        raise ValueError(f'Card {index + 1}: protected region lies outside the card.')
    return x0, y0, x1, y1


def _contacts(document, cards):
    if not isinstance(document, list) or not document:
        raise ValueError('The feed-coordinate contact list is required.')
    contacts = []
    for entry in document:
        if not isinstance(entry, (list, tuple)) or len(entry) != 2 \
                or any(type(value) is not int for value in entry):
            raise ValueError('Each contact point must be an integer [x, y] pair.')
        contacts.append((entry[0], entry[1]))
    for index, card in enumerate(cards):
        for x, y in contacts:
            if not (0 <= x < card.width and 0 <= y < card.height):
                raise ValueError(f'Card {index + 1}: a contact point lies outside the card.')
    return tuple(contacts)


def _card(document, index):
    if not isinstance(document, dict):
        raise ValueError(f'Card {index + 1}: card entry must be an object.')
    name = str(document.get('name') or f'Card {index + 1}')
    settings = Settings.parse(document.get('settings', {}))
    raster = document.get('raster')
    if raster is None:
        raise ValueError(f'Card {index + 1}: artwork raster is required.')
    if not isinstance(raster, dict):
        raise ValueError(f'Card {index + 1}: raster must be an object.')
    raster = Raster(raster.get('width'), raster.get('height'),
                    _b64(raster.get('pixels'), index))
    raw_orientations = document.get('orientations', [NORMAL])
    if not isinstance(raw_orientations, list) or not raw_orientations:
        raise ValueError(f'Card {index + 1}: list at least one allowed orientation.')
    orientations = frozenset(_orientation(value) for value in raw_orientations)
    allowed = document.get('clean_before_gaps', [])
    if not isinstance(allowed, list) or any(type(value) is not int for value in allowed):
        raise ValueError(f'Card {index + 1}: cleanable gaps must be integer indices.')
    regions = tuple(_region(region, index, raster.width, raster.height)
                    for region in document.get('regions', []))
    tolerance = document.get('tolerance', 0)
    if type(tolerance) is not int or not 0 <= tolerance <= 255:
        raise ValueError(f'Card {index + 1}: tolerance must be an integer from 0 to 255.')
    plates = tuple(finish_plates(separate(raster, settings.black, settings.ink),
                                 raster, settings))
    return Card(name, raster.width, raster.height, settings.paper, plates,
                settings, orientations, frozenset(allowed), regions, tolerance)


def _b64(value, index):
    import base64
    import binascii
    if not isinstance(value, str):
        raise ValueError(f'Card {index + 1}: expected base64 artwork pixels.')
    try:
        return base64.b64decode(value, validate=True)
    except (ValueError, binascii.Error) as error:
        raise ValueError(f'Card {index + 1}: invalid artwork bytes.') from error


def parse_batch(document):
    if not isinstance(document, dict):
        raise ValueError('Batch must be an object.')
    entries = document.get('cards')
    if not isinstance(entries, list) or not entries:
        raise ValueError('The delivery order needs at least one card.')
    cards = tuple(_card(entry, index) for index, entry in enumerate(entries))
    contacts = _contacts(document.get('contacts'), cards)
    gaps = document.get('clean_gaps', [])
    if not isinstance(gaps, list) or any(type(value) is not int for value in gaps):
        raise ValueError('Cleanable gaps must be integer indices.')
    valid_gaps = set(range(len(cards) - 1))
    clean_gaps = frozenset(gaps)
    if not clean_gaps <= valid_gaps:
        raise ValueError('Cleaning gaps must lie between consecutive cards.')
    for index, card in enumerate(cards):
        if not set(card.clean_before_gaps) <= clean_gaps:
            raise ValueError(f'Card {index + 1}: a card-level cleaning gap is not in the batch gaps.')
        for gap in card.clean_before_gaps:
            if gap != index - 1:
                raise ValueError(f'Card {index + 1}: cleaning can only happen in the gap directly before it.')
    return Batch(cards, contacts, clean_gaps)


def parse_steps(document, batch):
    """Parse operator-supplied actual-run orientations and cleaning records."""
    entries = document.get('steps')
    if not isinstance(entries, list) or len(entries) != len(batch.cards):
        raise ValueError('Provide one run step per delivery-order card.')
    steps = []
    for index, entry in enumerate(entries):
        if not isinstance(entry, dict):
            raise ValueError(f'Card {index + 1}: run step must be an object.')
        orientation = _orientation(entry.get('orientation'))
        clean_before = entry.get('clean_before', False)
        if not isinstance(clean_before, bool):
            raise ValueError(f'Card {index + 1}: clean_before must be true or false.')
        steps.append((orientation, clean_before))
    return steps


def orientation_label(orientation):
    return {NORMAL: '正向', REVERSED: '转半圈'}.get(orientation, orientation)
