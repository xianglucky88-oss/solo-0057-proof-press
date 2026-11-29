from dataclasses import dataclass
from math import isfinite

from .paper import PAPERS
from .repro import DIRECTIONS


def _number(document, name, lower, upper):
    value = document.get(name)
    if type(value) not in (int, float) or not isfinite(value):
        raise ValueError(f'{name} must be a number.')
    if not lower <= value <= upper:
        raise ValueError(f'{name} must be between {lower} and {upper}.')
    return float(value)


@dataclass(frozen=True)
class ReproJob:
    paper: tuple
    paper_name: str
    offsets: list
    direction: str
    ratios: tuple
    ink_limit: float

    @classmethod
    def parse(cls, document):
        if not isinstance(document, dict):
            raise ValueError('Job settings must be an object.')
        paper_name = document.get('paper', 'white')
        if not isinstance(paper_name, str) or paper_name not in PAPERS:
            raise ValueError('Unknown paper stock.')
        direction = document.get('direction', 'right')
        if direction not in DIRECTIONS:
            raise ValueError('Feed direction must be one of '
                             + ', '.join(DIRECTIONS) + '.')
        offsets = document.get('offsets')
        if (not isinstance(offsets, list) or len(offsets) != 4
                or any(not isinstance(pair, list) or len(pair) != 2
                       or any(type(v) is not int or abs(v) > 32 for v in pair)
                       for pair in offsets)):
            raise ValueError('Specify four integer registration offsets (dx, dy), each from −32 to +32.')
        ratios_document = document.get('ratios')
        if (not isinstance(ratios_document, list) or len(ratios_document) != 4
                or any(type(v) not in (int, float) or not isfinite(v)
                       or not 0 <= v <= 0.5 for v in ratios_document)):
            raise ValueError('Specify four drag ratios between 0 and 0.5.')
        # Input ink limit is a percentage, matching the press setup convention.
        limit_percent = _number(document, 'ink_limit', 0, 400)
        return cls(PAPERS[paper_name], paper_name,
                   [tuple(pair) for pair in offsets], direction,
                   tuple(float(v) for v in ratios_document), limit_percent / 100)
