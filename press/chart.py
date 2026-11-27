from .raster import Raster

PATCHES = ((191,50,77),(237,150,50),(53,139,142),(83,64,137),(29,34,40),(221,221,221),
           (241,113,132),(241,203,153),(152,212,198),(172,156,209),(95,95,95),(248,242,224))


def chart():
    width, height = 360, 240
    pixels = bytearray()
    for y in range(height):
        for x in range(width):
            if 14 <= x < 346 and 14 <= y < 162 and (x-14) % 56 < 51 and (y-14) % 76 < 69:
                color = PATCHES[((y-14)//76) * 6 + (x-14)//56]
            elif 14 <= x < 346 and 175 <= y < 215:
                shade = round((x-14)/331 * 255)
                color = (shade, shade, shade)
            else:
                color = (255,255,255)
            pixels.extend((*color, 255))
    return Raster(width, height, bytes(pixels))
