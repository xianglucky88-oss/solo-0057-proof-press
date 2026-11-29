from dataclasses import dataclass
from math import isfinite

from .paper import PAPERS


def number(settings, name, lower, upper, default, integer=False):
    value = settings.get(name, default)
    if type(value) not in (int, float) or (integer and type(value) is not int):
        raise ValueError(f'{name} must be numeric.')
    if not lower <= value <= upper or not isfinite(value):
        raise ValueError(f'{name} must be between {lower} and {upper}.')
    return value


def _triples(document, name, limit_shift, limit_angle, default):
    value = document.get(name, default)
    if not isinstance(value, list) or len(value) != 4:
        raise ValueError(f'Specify four {name}.')
    for triple in value:
        if not isinstance(triple, list) or len(triple) != 3:
            raise ValueError(f'Each of the four {name} needs dx, dy and angle.')
        dx, dy, angle = triple
        if (any(type(item) not in (int, float) or not isfinite(item)
                for item in (dx, dy, angle))):
            raise ValueError(f'The four {name} must be numeric.')
        if abs(dx) > limit_shift or abs(dy) > limit_shift:
            raise ValueError(f'Correction shifts must be within ±{limit_shift} px.')
        if abs(angle) > limit_angle:
            raise ValueError(f'Correction angles must be within ±{limit_angle}°.')
    return value


@dataclass(frozen=True)
class Settings:
    black: float
    ink: float
    paper: str
    cell: int
    offsets: list
    angles: list
    corrections: list

    @classmethod
    def parse(cls, document):
        if not isinstance(document, dict):
            raise ValueError('Settings must be an object.')
        color = document.get('paper', 'white')
        if not isinstance(color, str) or color not in PAPERS:
            raise ValueError('Unknown paper stock.')
        offsets = document.get('offsets', [[0, 0]] * 4)
        if not isinstance(offsets, list) or len(offsets) != 4:
            raise ValueError('Specify four registration offsets.')
        for pair in offsets:
            if (not isinstance(pair, list) or len(pair) != 2
                    or any(type(value) is not int or abs(value) > 32 for value in pair)):
                raise ValueError('Registration offsets must be integers from −32 to +32.')
        angles = document.get('angles', [0] * 4)
        if not isinstance(angles, list) or len(angles) != 4:
            raise ValueError('Specify four registration angles.')
        if any(type(value) not in (int, float) or not isfinite(value) or abs(value) > 2
               for value in angles):
            raise ValueError('Registration angles must be within ±2°.')
        return cls(number(document,'black',0,100,75)/100,
                   number(document,'ink',100,400,260)/100,
                   color, number(document,'cell',0,16,5,True), offsets, angles,
                   _triples(document, 'corrections', 96, 4.2, [[0, 0, 0]] * 4))
