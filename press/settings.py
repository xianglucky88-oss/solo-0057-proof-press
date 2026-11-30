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


@dataclass(frozen=True)
class Settings:
    black: float
    ink: float
    paper: str
    cell: int
    offsets: list
    calibration: str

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
        calibration = document.get('calibration')
        if calibration is not None and not isinstance(calibration, str):
            raise ValueError('Calibration reference must be a record id.')
        return cls(number(document,'black',0,100,75)/100,
                   number(document,'ink',100,400,260)/100,
                   color, number(document,'cell',0,16,5,True), offsets, calibration)
