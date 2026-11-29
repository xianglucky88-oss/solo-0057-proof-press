"""Self-contained PNG encoder for the lenticular station's cell-grid images."""
import struct
import zlib


def _chunk(kind, payload):
    return (struct.pack('!I', len(payload)) + kind + payload
            + struct.pack('!I', zlib.crc32(kind + payload)))


def encode_png(width, height, pixels, color=True):
    pitch = width * (3 if color else 1)
    rows = b''.join(b'\x00' + pixels[start:start + pitch]
                    for start in range(0, height * pitch, pitch))
    header = struct.pack('!IIBBBBB', width, height, 8, 2 if color else 0, 0, 0, 0)
    return (b'\x89PNG\r\n\x1a\n' + _chunk(b'IHDR', header)
            + _chunk(b'IDAT', zlib.compress(rows)) + _chunk(b'IEND', b''))
