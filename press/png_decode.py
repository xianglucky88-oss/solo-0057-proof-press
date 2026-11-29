"""Minimal 8-bit PNG decoder used by the fold-over tests and CLI checks.

Supports non-interlaced grayscale (type 0) and truecolour (type 2) images,
which covers every PNG this package writes.
"""

import struct
import zlib


def _paeth(left, up, upper_left):
    estimate = left + up - upper_left
    a, b, c = abs(estimate - left), abs(estimate - up), abs(estimate - upper_left)
    if a <= b and a <= c:
        return left
    if b <= c:
        return up
    return upper_left


def _unfilter(raw, width, channels):
    stride = width * channels
    rows = []
    previous = bytearray(stride)
    offset = 0
    while offset < len(raw):
        kind = raw[offset]
        scan = bytearray(raw[offset + 1:offset + 1 + stride])
        offset += stride + 1
        if len(scan) != stride:
            raise ValueError('Truncated PNG scanline.')
        if kind == 1:
            for i in range(channels, stride):
                scan[i] = (scan[i] + scan[i - channels]) & 255
        elif kind == 2:
            for i in range(stride):
                scan[i] = (scan[i] + previous[i]) & 255
        elif kind == 3:
            for i in range(stride):
                left = scan[i - channels] if i >= channels else 0
                scan[i] = (scan[i] + ((left + previous[i]) >> 1)) & 255
        elif kind == 4:
            for i in range(stride):
                left = scan[i - channels] if i >= channels else 0
                upper_left = previous[i - channels] if i >= channels else 0
                scan[i] = (scan[i] + _paeth(left, previous[i], upper_left)) & 255
        elif kind != 0:
            raise ValueError('Unsupported PNG filter.')
        rows.append(bytes(scan))
        previous = scan
    return b''.join(rows)


def decode_png(blob):
    """Return ``(width, height, channel_pixels)`` for an 8-bit gray/RGB PNG."""
    if not isinstance(blob, (bytes, bytearray)) or blob[:8] != b'\x89PNG\r\n\x1a\n':
        raise ValueError('Expected a PNG file.')
    offset = 8
    header = None
    data = bytearray()
    while offset < len(blob):
        length = struct.unpack('!I', blob[offset:offset + 4])[0]
        kind = blob[offset + 4:offset + 8]
        payload = blob[offset + 8:offset + 8 + length]
        offset += 12 + length
        if kind == b'IHDR':
            header = struct.unpack('!IIBBBBB', payload)
        elif kind == b'IDAT':
            data.extend(payload)
        elif kind == b'IEND':
            break
    if header is None:
        raise ValueError('PNG is missing IHDR.')
    width, height, bit_depth, color_type, _compression, _filter, interlace = header
    if bit_depth != 8 or interlace or color_type not in (0, 2):
        raise ValueError('Only 8-bit non-interlaced gray/RGB PNGs are supported.')
    channels = 1 if color_type == 0 else 3
    raw = zlib.decompress(bytes(data))
    return width, height, channels, _unfilter(raw, width, channels)
