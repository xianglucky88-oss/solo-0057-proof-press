import base64
import binascii
from dataclasses import dataclass

from .film_model import COLOR_PLATES

MAX_COLORS = 16
MAX_OFFSET = 32
EPS = 1e-9


def byte_triple(document, name):
    value = document.get(name)
    if (not isinstance(value, list) or len(value) != 3
            or any(type(item) is not int or not 0 <= item <= 255 for item in value)):
        raise ValueError(f'{name} must be three RGB bytes.')
    return tuple(value)


def tolerance(document, color_id):
    pair = []
    for key in ('toleranceA', 'toleranceB'):
        value = document.get(key, document.get('tolerance', 8))
        if type(value) is not int or not 0 <= value <= 255:
            raise ValueError(f'Color {color_id}: {key} must be an integer 0–255.')
        pair.append(value)
    return pair


def parse_levels(document):
    levels = {name: [0] for name in COLOR_PLATES}
    for name in COLOR_PLATES:
        amounts = document.get('levels', {}).get(name, [])
        if not isinstance(amounts, list) or len(amounts) > 2:
            raise ValueError(f'{name}: give at most two 8-bit ink amounts.')
        for amount in amounts:
            if type(amount) is not int or not 1 <= amount <= 255:
                raise ValueError(f'{name}: ink amounts must be integers 1–255.')
        levels[name] = [0] + amounts
    return levels


def parse_offsets(document):
    offsets = document.get('offsets', [])
    if not isinstance(offsets, list) or len(offsets) != 5:
        raise ValueError('Specify five registration offsets (W, C, M, Y, K).')
    for pair in offsets:
        if (not isinstance(pair, list) or len(pair) != 2
                or any(type(value) is not int or abs(value) > MAX_OFFSET
                       for value in pair)):
            raise ValueError(f'Registration offsets must be integers from −{MAX_OFFSET} to +{MAX_OFFSET}.')
    return [tuple(pair) for pair in offsets]


@dataclass(frozen=True)
class ColorSpec:
    label: int
    target_a: tuple
    target_b: tuple
    tolerance_a: int
    tolerance_b: int


@dataclass(frozen=True)
class FilmJob:
    width: int
    height: int
    labels: bytes
    base_a: tuple
    base_b: tuple
    white: tuple
    colors: tuple
    levels: dict
    offsets: list

    @property
    def pixel_count(self):
        return self.width * self.height

    @classmethod
    def parse(cls, request):
        if not isinstance(request, dict):
            raise ValueError('Film request must be an object.')
        width, height = request.get('width'), request.get('height')
        if type(width) is not int or type(height) is not int or not 1 <= width <= 512 or not 1 <= height <= 512:
            raise ValueError('Use a film image up to 512 × 512 pixels.')
        encoded = request.get('labels')
        if not isinstance(encoded, str):
            raise ValueError('Expected base64 label map bytes.')
        try:
            raw = base64.b64decode(encoded, validate=True)
        except (ValueError, binascii.Error) as error:
            raise ValueError('Invalid label map bytes.') from error
        if len(raw) != width * height:
            raise ValueError('Label payload length does not match film dimensions.')
        documents = request.get('colors', [])
        if not isinstance(documents, list) or not 1 <= len(documents) <= MAX_COLORS:
            raise ValueError(f'Give between 1 and {MAX_COLORS} color entries.')
        seen = set()
        colors = []
        for entry in documents:
            if not isinstance(entry, dict):
                raise ValueError('Each color entry must be an object.')
            label = entry.get('label')
            if type(label) is not int or not 1 <= label <= MAX_COLORS:
                raise ValueError('Color label must be an integer 1–16.')
            if label in seen:
                raise ValueError(f'Duplicate color label {label}.')
            seen.add(label)
            target_a = byte_triple(entry, 'targetA')
            target_b = byte_triple(entry, 'targetB')
            tol_a, tol_b = tolerance(entry, label)
            colors.append(ColorSpec(label, target_a, target_b, tol_a, tol_b))
        used = set(raw)
        used.discard(0)
        missing = used - seen
        if missing:
            raise ValueError(f'Label map uses unlisted color numbers: {sorted(missing)}.')
        unused = seen - used
        if unused:
            raise ValueError(f'Color entries without any pixels: {sorted(unused)}.')
        base_a = byte_triple(request, 'baseA')
        base_b = byte_triple(request, 'baseB')
        white = byte_triple(request, 'white')
        return cls(width, height, bytes(raw), base_a, base_b, white,
                   tuple(colors), parse_levels(request), parse_offsets(request))
