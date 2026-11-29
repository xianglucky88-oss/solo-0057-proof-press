from .alpha import flatten_to_white
from .black import extract_black
from .ink_limit import limit_ink
from .units import as_byte

PLATES = ('C', 'M', 'Y', 'K')


def separate_raw(raster, black_generation):
    """CMYK planes with black generation applied but no total-ink limiting."""
    outputs = [bytearray(raster.width * raster.height) for _ in PLATES]
    for index in range(raster.width * raster.height):
        rgb = flatten_to_white(raster.rgba[index * 4:index * 4 + 4])
        cmy = tuple(1 - color for color in rgb)
        values = extract_black(cmy, black_generation)
        for plane, value in zip(outputs, values):
            plane[index] = as_byte(value)
    return outputs


def separate(raster, black_generation, maximum):
    outputs = [bytearray(raster.width * raster.height) for _ in PLATES]
    for index in range(raster.width * raster.height):
        rgb = flatten_to_white(raster.rgba[index * 4:index * 4 + 4])
        cmy = tuple(1 - color for color in rgb)
        values = limit_ink(extract_black(cmy, black_generation), maximum)
        for plane, value in zip(outputs, values):
            plane[index] = as_byte(value)
    return outputs


def limit_planes(planes, maximum):
    """Apply the global total-ink limit to already separated raw planes."""
    length = len(planes[0])
    outputs = [bytearray(length) for _ in PLATES]
    for index in range(length):
        values = limit_ink(tuple(plane[index] / 255 for plane in planes), maximum)
        for plane, value in zip(outputs, values):
            plane[index] = as_byte(value)
    return outputs
