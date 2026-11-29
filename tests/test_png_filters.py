"""PNG decoder filter coverage (all five filter types roundtrip)."""
import os
import struct
import sys
import zlib

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from press.png_decode import decode_png


def chunk(kind, payload):
    return (struct.pack('!I', len(payload)) + kind + payload
            + struct.pack('!I', zlib.crc32(kind + payload)))


def paeth(a, b, c):
    estimate = a + b - c
    pa, pb, pc = abs(estimate - a), abs(estimate - b), abs(estimate - c)
    if pa <= pb and pa <= pc:
        return a
    if pb <= pc:
        return b
    return c


def main():
    width, height, channels = 5, 4, 3
    stride = width * channels
    data = bytes((i * 37 + 11) % 256 for i in range(width * height * channels))
    rows = [data[r * stride:(r + 1) * stride] for r in range(height)]
    for filter_type in range(5):
        raw = bytearray()
        previous = bytes(stride)
        for row in rows:
            raw.append(filter_type)
            filtered = bytearray(stride)
            for i in range(stride):
                x = row[i]
                left = row[i - channels] if i >= channels else 0
                if filter_type == 0:
                    filtered[i] = x
                elif filter_type == 1:
                    filtered[i] = (x - left) % 256
                elif filter_type == 2:
                    filtered[i] = (x - previous[i]) % 256
                elif filter_type == 3:
                    filtered[i] = (x - ((left + previous[i]) >> 1)) % 256
                else:
                    upper_left = previous[i - channels] if i >= channels else 0
                    filtered[i] = (x - paeth(left, previous[i], upper_left)) % 256
            raw += filtered
            previous = row
        header = struct.pack('!IIBBBBB', width, height, 8, 2, 0, 0, 0)
        png = (b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', header)
               + chunk(b'IDAT', zlib.compress(bytes(raw))) + chunk(b'IEND', b''))
        _, _, out_channels, out = decode_png(png)
        assert out_channels == 3 and out == data, filter_type
        print(f'PASS PNG filter type {filter_type} roundtrips')


if __name__ == '__main__':
    main()
