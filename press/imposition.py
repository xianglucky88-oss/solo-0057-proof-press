import base64
import binascii
from dataclasses import dataclass

from .raster import Raster
from .settings import Settings

SIDES = ('top', 'right', 'bottom', 'left')


def millimetres(document, name, lower, upper, label=''):
    value = document.get(name)
    if type(value) is not int or not lower <= value <= upper:
        raise ValueError(f'{label}{name} must be whole millimetres from {lower} to {upper}.')
    return value


def artwork(document, label):
    if not isinstance(document, dict):
        raise ValueError(f'{label}artwork is required.')
    encoded = document.get('pixels')
    if not isinstance(encoded, str):
        raise ValueError(f'{label}expected base64 image bytes.')
    try:
        raw = base64.b64decode(encoded, validate=True)
    except (ValueError, binascii.Error) as error:
        raise ValueError(f'{label}invalid image bytes.') from error
    try:
        return Raster(document.get('width'), document.get('height'), raw)
    except ValueError as error:
        raise ValueError(f'{label}{error}') from error


@dataclass(frozen=True)
class Sheet:
    """Press sheet: size and pixels per millimetre, margins in mm."""
    width: int
    height: int
    ppm: int
    margins: tuple

    @classmethod
    def parse(cls, document):
        if not isinstance(document, dict):
            raise ValueError('Sheet must be an object.')
        width = millimetres(document, 'width', 1, 512)
        height = millimetres(document, 'height', 1, 512)
        ppm = document.get('ppm')
        if type(ppm) is not int or ppm < 1:
            raise ValueError('ppm must be a positive integer.')
        margins = document.get('margins', {})
        if not isinstance(margins, dict):
            raise ValueError('margins must name the four unprintable sides.')
        values = tuple(millimetres(margins, side, 0, 511) for side in SIDES)
        if width * ppm > 512 or height * ppm > 512:
            raise ValueError('The sheet must be at most 512 pixels on each side.')
        top, right, bottom, left = values
        if width - left - right < 1 or height - top - bottom < 1:
            raise ValueError('The unprintable margins leave no printable area.')
        return cls(width, height, ppm, values)

    @property
    def pixel_width(self):
        return self.width * self.ppm

    @property
    def pixel_height(self):
        return self.height * self.ppm

    @property
    def printable_width(self):
        top, right, bottom, left = self.margins
        return self.width - left - right

    @property
    def printable_height(self):
        top, right, bottom, left = self.margins
        return self.height - top - bottom


@dataclass(frozen=True)
class Piece:
    """One supplied label: finished size, bleed, quantity, rotation."""
    width: int
    height: int
    bleed: int
    quantity: int
    rotate: bool
    offsets: tuple
    crop: tuple
    image: Raster

    @classmethod
    def parse(cls, document, index):
        label = f'Piece {index}: '
        if not isinstance(document, dict):
            raise ValueError(f'Piece {index} must be an object.')
        width = millimetres(document, 'width', 1, 512, label)
        height = millimetres(document, 'height', 1, 512, label)
        bleed = millimetres(document, 'bleed', 0, 256, label)
        quantity = document.get('quantity')
        if type(quantity) is not int or not 1 <= quantity <= 6:
            raise ValueError(f'{label}quantity must be an integer from 1 to 6.')
        rotate = document.get('rotate', False)
        if type(rotate) is not bool:
            raise ValueError(f'{label}rotate must be true or false.')
        offsets = document.get('offsets', [[0, 0]] * 4)
        if not isinstance(offsets, list) or len(offsets) != 4:
            raise ValueError(f'{label}specify four registration offsets.')
        for pair in offsets:
            if (not isinstance(pair, list) or len(pair) != 2
                    or any(type(value) is not int or abs(value) > 32 for value in pair)):
                raise ValueError(f'{label}registration offsets must be integers from −32 to +32.')
        image = artwork(document.get('image'), label)
        crop = document.get('crop')
        if crop is not None:
            if (not isinstance(crop, list) or len(crop) != 4
                    or any(type(value) is not int for value in crop)):
                raise ValueError(f'{label}crop must be [x, y, width, height] in source pixels.')
            x, y, crop_width, crop_height = crop
            if (x < 0 or y < 0 or crop_width < 1 or crop_height < 1
                    or x + crop_width > image.width or y + crop_height > image.height):
                raise ValueError(f'{label}crop must lie inside the artwork.')
            crop = (x, y, crop_width, crop_height)
        return cls(width, height, bleed, quantity, rotate,
                   tuple(tuple(pair) for pair in offsets), crop, image)


@dataclass(frozen=True)
class Imposition:
    sheet: Sheet
    settings: Settings
    pieces: tuple

    @classmethod
    def parse(cls, document):
        if not isinstance(document, dict):
            raise ValueError('Request must be an object.')
        pieces = document.get('pieces')
        if not isinstance(pieces, list) or not 1 <= len(pieces) <= 6:
            raise ValueError('Deliver between one and six pieces.')
        parsed = tuple(Piece.parse(piece, index + 1) for index, piece in enumerate(pieces))
        if sum(piece.quantity for piece in parsed) > 6:
            raise ValueError('Total quantity must be at most six.')
        return cls(Sheet.parse(document.get('sheet', {})),
                   Settings.parse(document.get('settings', {})), parsed)
