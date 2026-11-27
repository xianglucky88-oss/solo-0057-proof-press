from .alpha import flatten_to_white
from .black import extract_black
from .ink_limit import limit_ink
from .units import as_byte

PLATES = ('C', 'M', 'Y', 'K')


def separate(raster, black_generation, maximum):
    outputs = [bytearray(raster.width * raster.height) for _ in PLATES]
    for index in range(raster.width * raster.height):
        rgb = flatten_to_white(raster.rgba[index * 4:index * 4 + 4])
        cmy = tuple(1 - color for color in rgb)
        values = limit_ink(extract_black(cmy, black_generation), maximum)
        for plane, value in zip(outputs, values):
            plane[index] = as_byte(value)
    return outputs
