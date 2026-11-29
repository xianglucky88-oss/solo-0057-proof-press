"""Delivery order parsing for a continuous run of same-size cards."""

import base64
import binascii
from dataclasses import dataclass, replace

from .chart import chart
from .orientation import FORWARD, TURN, normalize_orientations, parse_orientation
from .raster import Raster
from .region import clamp_region
from .settings import Settings

_MISSING = object()
CHANNELS = 3


def _pick(document, names, default=_MISSING):
    for name in names:
        if name in document:
            return document[name]
    if default is _MISSING:
        raise ValueError(f'Missing {names[0]}.')
    return default


def _integer(value, field, lower, upper):
    if type(value) is not int or not lower <= value <= upper:
        raise ValueError(f'{field} must be an integer from {lower} to {upper}.')
    return value


def _tolerance(value, field='tolerance'):
    """One gray-level allowance per channel, given as one integer or three."""
    if type(value) is int:
        value = [value] * CHANNELS
    if (not isinstance(value, (list, tuple)) or len(value) != CHANNELS
            or any(type(item) is not int for item in value)):
        raise ValueError(f'{field} must be one integer or three integers for R, G, B.')
    return tuple(_integer(item, field, 0, 255) for item in value)


def _decode_pixels(text, field):
    if not isinstance(text, str):
        raise ValueError(f'{field} pixels must be base64 text.')
    try:
        return base64.b64decode(text, validate=True)
    except (ValueError, binascii.Error) as error:
        raise ValueError(f'Invalid {field} bytes.') from error


@dataclass(frozen=True)
class ProtectedRegion:
    """A guarded rectangle in the card's reading-direction pixel grid."""

    x: int
    y: int
    width: int
    height: int
    tolerance: tuple | None = None

    def contains(self, x, y):
        return self.x <= x < self.x + self.width and self.y <= y < self.y + self.height

    def effective(self, fallback):
        return self.tolerance if self.tolerance is not None else fallback

    def as_dict(self, index):
        data = {'index': index, 'x': self.x, 'y': self.y,
                'width': self.width, 'height': self.height}
        if self.tolerance is not None:
            data['tolerance'] = list(self.tolerance)
        return data


@dataclass(frozen=True)
class Card:
    raster: Raster
    settings: Settings
    orientations: tuple
    regions: tuple
    tolerance: tuple
    name: str

    @property
    def width(self):
        return self.raster.width

    @property
    def height(self):
        return self.raster.height

    def requirement_at(self, x, y):
        """The strictest channel allowance among the regions covering a pixel."""
        active = [region for region in self.regions if region.contains(x, y)]
        if not active:
            return None
        return tuple(min(region.effective(self.tolerance)[channel]
                         for region in active) for channel in range(CHANNELS))


@dataclass(frozen=True)
class Delivery:
    cards: tuple
    gaps: tuple
    contacts: tuple

    @property
    def count(self):
        return len(self.cards)

    def cleanable(self, gap):
        return 0 <= gap < len(self.gaps) and self.gaps[gap]


@dataclass(frozen=True)
class ActualRun:
    orientations: tuple
    cleaning_gaps: tuple


def _raster(document, field):
    if document is None:
        return chart()
    if not isinstance(document, dict):
        raise ValueError(f'{field} must be an object.')
    if 'pixels' not in document and 'rgba' not in document:
        return chart()
    width, height = document.get('width'), document.get('height')
    if width is None or height is None:
        raise ValueError(f'{field} must include width and height.')
    return Raster(width, height,
                  _decode_pixels(document.get('pixels', document.get('rgba')), field))


def _settings(defaults, per_sheet, sheet_document):
    if not isinstance(per_sheet, dict):
        raise ValueError('Each card press settings must be an object.')
    merged = dict(defaults or {})
    merged.update(per_sheet)
    if 'paper' not in merged:
        paper = _pick(sheet_document, ('paper', 'stock', 'paper_stock'), default=None)
        if paper is not None:
            merged['paper'] = paper
    return Settings.parse(merged)


def _orientations(document):
    value = _pick(document, ('orientations', 'allowed_orientations', 'allowed',
                             'orientation', 'direction', 'directions', 'loading',
                             'loading_orientations', 'allowed_directions'),
                  default=None)
    if value is None:
        return (FORWARD, TURN)
    if (isinstance(value, (list, tuple)) and len(value) == 1
            and isinstance(value[0], (list, tuple, str))):
        value = value[0]
    return normalize_orientations(value)


def _region(item, index, width, height):
    if isinstance(item, (list, tuple)) and len(item) == 4:
        x, y, w, h = item
        tolerance = None
    elif isinstance(item, dict):
        x, y = item.get('x', item.get('left')), item.get('y', item.get('top'))
        w, h = item.get('width', item.get('w')), item.get('height', item.get('h'))
        tolerance = item.get('tolerance', item.get('allowance'))
    else:
        raise ValueError(f'Protected region {index} must give x, y, width and height.')
    x = _integer(x, f'region {index} x', 0, width - 1)
    y = _integer(y, f'region {index} y', 0, height - 1)
    w = _integer(w, f'region {index} width', 1, width)
    h = _integer(h, f'region {index} height', 1, height)
    rect = clamp_region(x, y, w, h, width, height)
    if rect is None:
        raise ValueError(f'Protected region {index} falls outside the card.')
    return ProtectedRegion(rect.x, rect.y, rect.width, rect.height,
                           None if tolerance is None
                           else _tolerance(tolerance, f'region {index} tolerance'))


def _regions(value, width, height, field='Protected regions'):
    if value is None:
        value = []
    if isinstance(value, dict):
        value = [value]
    if not isinstance(value, (list, tuple)):
        raise ValueError(f'{field} must be a list.')
    return tuple(_region(item, index, width, height) for index, item in enumerate(value))


def _card(document, index, defaults, default_tolerance):
    if not isinstance(document, dict):
        raise ValueError(f'Sheet {index + 1} must be an object.')
    artwork = _pick(document, ('artwork', 'image', 'source', 'raster', 'design'),
                    default=None)
    if artwork is None and ('pixels' in document or 'rgba' in document):
        artwork = document
    raster = _raster(artwork, f'sheet {index + 1} artwork')
    settings = _settings(defaults,
                         _pick(document, ('settings', 'press', 'proof_settings'),
                               default={}), document)
    tolerance_value = _pick(document, ('tolerance', 'allowance', 'tolerance_levels',
                                       'gray_tolerance', 'channel_tolerance'),
                            default=default_tolerance)
    tolerance = _tolerance(tolerance_value)
    regions = _regions(_pick(document, ('regions', 'protected', 'protected_regions',
                                         'areas', 'protect', 'protected_areas', 'guarded'),
                             default=None), raster.width, raster.height)
    return Card(raster, settings, _orientations(document), regions, tolerance,
                _name(document, index))


def _name(document, index):
    for key in ('name', 'id', 'label', 'title'):
        value = document.get(key)
        if isinstance(value, str) and value.strip():
            return value.strip()
    return f'Sheet {index + 1}'


def _gaps(document, count):
    if any(key in document for key in ('gaps_after_sheet', 'clean_after',
                                       'cleanings_after_sheet')):
        value = _pick(document, ('gaps_after_sheet', 'clean_after',
                                 'cleanings_after_sheet'))
        if not isinstance(value, (list, tuple)):
            raise ValueError('Cleanings after sheets must be a list.')
        result = [False] * max(0, count - 1)
        for item in value:
            after = _integer(item, 'cleaning position', 1, count - 1)
            result[after - 1] = True
        return tuple(result)
    value = _pick(document, ('gaps', 'cleanable_gaps', 'cleaning_gaps', 'allowed_gaps',
                             'clean_gaps', 'gaps_between', 'cleanable'), default=None)
    if value is None:
        return (False,) * max(0, count - 1)
    if isinstance(value, bool):
        return (value,) * max(0, count - 1)
    if isinstance(value, dict):
        for key in ('between', 'gaps', 'allowed', 'indices', 'list'):
            if key in value:
                return _gaps({'gaps': value[key]}, count)
        result = [False] * max(0, count - 1)
        for key, allowed in value.items():
            if not allowed:
                continue
            try:
                gap = int(key)
            except (TypeError, ValueError) as error:
                raise ValueError('Cleaning gaps must be indexed by integer.') from error
            if not 0 <= gap < count - 1:
                raise ValueError(f'Cleaning gap {gap} is outside this delivery order.')
            result[gap] = True
        return tuple(result)
    if not isinstance(value, (list, tuple)):
        raise ValueError('Cleaning gaps must be a list.')
    if all(type(item) is bool for item in value):
        if not value:
            return (False,) * max(0, count - 1)
        if len(value) != count - 1:
            raise ValueError(f'Cleaning gaps must list {count - 1} gaps between sheets.')
        return tuple(value)
    result = [False] * max(0, count - 1)
    for item in value:
        gap = _integer(item, 'cleaning gap', 0, count - 2)
        result[gap] = True
    return tuple(result)


def _contact(item, index):
    if isinstance(item, (list, tuple)) and len(item) == 2:
        return item
    if isinstance(item, dict):
        return item.get('x'), item.get('y')
    raise ValueError(f'Contact point {index} must be an x/y pair.')


def _contacts(document, width, height):
    value = _pick(document, ('contacts', 'contact_points', 'feed_points', 'feed',
                             'roller', 'roller_contacts', 'feed_coordinates',
                             'feed_point_list'), default=[])
    if value is None:
        value = []
    if isinstance(value, dict):
        if 'points' in value or 'list' in value:
            value = value.get('points', value.get('list'))
        else:
            raise ValueError('Feed contact points must be a list.')
    if not isinstance(value, (list, tuple)):
        raise ValueError('Feed contact points must be a list.')
    if value and all(type(item) is int for item in value):
        if len(value) % 2:
            raise ValueError('Feed contact coordinates need an even number of integers.')
        value = [value[index:index + 2] for index in range(0, len(value), 2)]
    result = []
    for index, item in enumerate(value):
        x, y = _contact(item, index)
        _integer(x, f'contact {index} x', 0, width - 1)
        _integer(y, f'contact {index} y', 0, height - 1)
        if (x, y) not in result:
            result.append((x, y))
    return tuple(result)


def _envelope(document):
    for key in ('order', 'delivery', 'ticket', 'job', 'delivery_order',
                'delivery_ticket', 'batch'):
        if isinstance(document.get(key), dict):
            return document[key]
    return document


def read_delivery(document, defaults=None):
    if not isinstance(document, dict):
        raise ValueError('Delivery order must be an object.')
    order = _envelope(document)
    if defaults is None:
        defaults = _pick(document, ('settings', 'press', 'proof_settings'), default={})
        if not isinstance(defaults, dict):
            raise ValueError('Default press settings must be an object.')
        if 'paper' not in defaults:
            paper = _pick(document, ('paper', 'stock'), default=None)
            if paper is not None:
                defaults = dict(defaults, paper=paper)
    default_tolerance = _tolerance(_pick(document, ('tolerance', 'allowance'),
                                         default=0), 'tolerance')
    sheets = _pick(order, ('sheets', 'cards', 'order', 'print_order', 'sequence',
                           'items'))
    if not isinstance(sheets, (list, tuple)) or not sheets:
        raise ValueError('Delivery order must contain at least one sheet.')
    cards = tuple(_card(item, index, defaults, default_tolerance)
                  for index, item in enumerate(sheets))
    width, height = cards[0].width, cards[0].height
    for card in cards:
        if (card.width, card.height) != (width, height):
            raise ValueError('All cards in a delivery order must share one size.')
    return Delivery(cards, _gaps(order, len(cards)), _contacts(order, width, height))


def _entry_for(protection, index, card):
    if isinstance(protection, (list, tuple)):
        return protection[index] if index < len(protection) else None
    if not isinstance(protection, dict):
        raise ValueError('Protection annotations must be a mapping or a list.')
    for key in (str(index + 1), index + 1, card.name):
        if key in protection:
            return protection[key]
    if any(key in protection for key in ('regions', 'areas', 'tolerance', 'allowance')):
        return protection if index == 0 else None
    return None


def with_protection(delivery, protection):
    """Apply operator-drawn regions and allowances onto the parsed cards."""
    if protection is None:
        return delivery
    cards = []
    for index, card in enumerate(delivery.cards):
        entry = _entry_for(protection, index, card)
        if entry is None:
            cards.append(card)
            continue
        if isinstance(entry, (list, tuple)):
            region_value, tolerance_value = entry, None
        elif isinstance(entry, dict):
            region_value = _pick(entry, ('regions', 'areas', 'protected'), default=None)
            tolerance_value = _pick(entry, ('tolerance', 'allowance'), default=None)
        else:
            raise ValueError(f'Protection for sheet {index + 1} must be an object or list.')
        tolerance = card.tolerance if tolerance_value is None else _tolerance(
            tolerance_value)
        if region_value is None:
            regions = tuple(replace(region) for region in card.regions)
        else:
            regions = _regions(region_value, card.width, card.height,
                               f'Sheet {index + 1} protected regions')
        cards.append(replace(card, regions=regions, tolerance=tolerance))
    return replace(delivery, cards=tuple(cards))


def _cleaning_list(value, job):
    if value is None:
        return ()
    if isinstance(value, bool):
        value = [value]
    if isinstance(value, dict):
        entries = []
        for key, done in value.items():
            if not done:
                continue
            try:
                entries.append(int(key))
            except (TypeError, ValueError) as error:
                raise ValueError('Cleaning record must be indexed by integer.') from error
        value = entries
    if not isinstance(value, (list, tuple)):
        raise ValueError('Cleaning record must be a list.')
    if all(type(item) is bool for item in value):
        if not value:
            return ()
        if len(value) != job.count - 1:
            raise ValueError(f'Cleaning record must list {job.count - 1} gaps, '
                             'or name the cleaned gaps by index.')
        value = [index for index, flag in enumerate(value) if flag]
    else:
        value = [_integer(item, 'cleaning gap', 0, job.count - 2) for item in value]
    return tuple(sorted(set(value)))


def read_actual(document, job):
    if not isinstance(document, dict):
        raise ValueError('Actual run record must be an object.')
    record = document
    for key in ('actual', 'run', 'record', 'actual_run', 'press_record', 'report'):
        if isinstance(document.get(key), dict):
            record = document[key]
            break
    orientations = _pick(record, ('orientations', 'actual_orientations', 'directions',
                                  'orientation', 'used_orientations'), default=None)
    if not isinstance(orientations, (list, tuple)) or len(orientations) != job.count:
        raise ValueError(f'Actual run must list one direction for each of the '
                         f'{job.count} sheets.')
    parsed = tuple(parse_orientation(item) for item in orientations)
    for index, orientation in enumerate(parsed):
        if orientation not in job.cards[index].orientations:
            raise ValueError(f'Sheet {index + 1} was fed {orientation}, which the delivery '
                             'order does not allow.')
    clearings = _cleaning_list(_pick(record, ('cleaning_gaps', 'clean_gaps',
                                              'cleaned_gaps', 'gaps', 'cleanings',
                                              'cleaning_record'), default=None), job)
    for gap in clearings:
        if not job.cleanable(gap):
            raise ValueError(f'Cleaning after sheet {gap + 1} is not allowed by the '
                             'delivery order.')
    return ActualRun(parsed, clearings)
