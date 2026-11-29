from dataclasses import dataclass
from math import isfinite

from .paper import PAPERS
from .separation import PLATES


def number(settings, name, lower, upper, default, integer=False):
    value = settings.get(name, default)
    if type(value) not in (int, float) or (integer and type(value) is not int):
        raise ValueError(f'{name} must be numeric.')
    if not lower <= value <= upper or not isfinite(value):
        raise ValueError(f'{name} must be between {lower} and {upper}.')
    return value


@dataclass(frozen=True)
class FilmWorkOrder:
    pair: tuple       # indices of the two measured inks
    overprint: tuple  # measured full-ink overprint RGB on the chosen paper


def film_order(document):
    film = document.get('film')
    if film is None:
        return None
    if not isinstance(film, dict):
        raise ValueError('Film work order must be an object.')
    pair = film.get('pair')
    if (not isinstance(pair, list) or len(pair) != 2 or pair[0] == pair[1]
            or any(name not in PLATES for name in pair)):
        raise ValueError('Film work order needs two distinct inks.')
    overprint = film.get('overprint')
    if (not isinstance(overprint, list) or len(overprint) != 3
            or any(type(value) is not int or not 0 <= value <= 255
                   for value in overprint)):
        raise ValueError('Film overprint must be three RGB bytes.')
    return FilmWorkOrder(tuple(PLATES.index(name) for name in pair),
                         tuple(overprint))


@dataclass(frozen=True)
class Settings:
    black: float
    ink: float
    paper: str
    cell: int
    offsets: list
    film: FilmWorkOrder = None

    @classmethod
    def parse(cls, document):
        if not isinstance(document, dict):
            raise ValueError('Settings must be an object.')
        color = document.get('paper', 'white')
        if not isinstance(color, str) or color not in PAPERS:
            raise ValueError('Unknown paper stock.')
        film = film_order(document)
        offsets = document.get('offsets', [[0, 0]] * 4)
        if not isinstance(offsets, list) or len(offsets) != 4:
            raise ValueError('Specify four registration offsets.')
        for pair in offsets:
            if not isinstance(pair, list) or len(pair) != 2:
                raise ValueError('Specify four registration offsets.')
            for value in pair:
                if film is None:
                    if type(value) is not int or abs(value) > 32:
                        raise ValueError('Registration offsets must be integers from −32 to +32.')
                elif (type(value) not in (int, float) or not isfinite(value)
                        or abs(value) > 32 or value * 4 != int(value * 4)):
                    raise ValueError('Film registration offsets must be in quarter-pixel steps from −32 to +32.')
        cell = number(document, 'cell', 0, 16, 5, True)
        if film is not None and cell < 2:
            raise ValueError('Film work orders need an active screen (cell 2–16).')
        return cls(number(document,'black',0,100,75)/100,
                   number(document,'ink',100,400,260)/100,
                   color, cell, offsets, film)
