import struct
import zlib

from .png_chunk import chunk


def encode_png(width, height, pixels, color=True):
    pitch = width * (3 if color else 1)
    rows = b''.join(b'\x00' + pixels[start:start+pitch]
                    for start in range(0, height * pitch, pitch))
    header = struct.pack('!IIBBBBB', width, height, 8, 2 if color else 0, 0, 0, 0)
    return (b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', header)
            + chunk(b'IDAT', zlib.compress(rows)) + chunk(b'IEND', b''))
