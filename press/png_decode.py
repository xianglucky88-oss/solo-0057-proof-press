"""Minimal PNG decoder for imported binary black plates.

The proof bench exports plates as PNGs and must accept an equivalent binary
plate made elsewhere. Only the subset needed for single-image, non-interlaced
grayscale/RGB/RGBA files is supported, decoded purely with the standard
library so an imported file never executes external code.
"""

import struct
import zlib

COLOR_GRAY = 0
COLOR_RGB = 2
COLOR_PALETTE = 3
COLOR_GRAY_ALPHA = 4
COLOR_RGBA = 6
_CHANNELS = {COLOR_GRAY: 1, COLOR_RGB: 3, COLOR_GRAY_ALPHA: 2, COLOR_RGBA: 4}


def _paeth(left, above, upper_left):
    predictor = left + above - upper_left
    pa, pb, pc = abs(predictor - left), abs(predictor - above), abs(predictor - upper_left)
    if pa <= pb and pa <= pc:
        return left
    if pb <= pc:
        return above
    return upper_left


def decode_png(data):
    """Return ``(width, height, gray_bytes)`` for a grayscale-capable PNG."""
    if not data.startswith(b'\x89PNG\r\n\x1a\n'):
        raise ValueError('Imported plate must be a PNG file.')
    offset = 8
    width = height = bit_depth = color_type = None
    bit_depth = interlace = None
    palette = None
    idat = bytearray()
    while offset < len(data):
        length = struct.unpack('!I', data[offset:offset + 4])[0]
        kind = data[offset + 4:offset + 8]
        body = data[offset + 8:offset + 8 + length]
        offset += 12 + length
        if kind == b'IHDR':
            width, height, bit_depth, color_type, _, _, interlace = struct.unpack(
                '!IIBBBBB', body)
        elif kind == b'PLTE':
            palette = [body[i:i + 3] for i in range(0, len(body), 3)]
        elif kind == b'IDAT':
            idat.extend(body)
        elif kind == b'IEND':
            break
    if width is None:
        raise ValueError('PNG is missing its header.')
    if interlace != 0:
        raise ValueError('Interlaced PNGs are not supported.')
    if bit_depth != 8:
        raise ValueError('Imported plate must use 8-bit samples.')
    if color_type not in _CHANNELS and color_type != COLOR_PALETTE:
        raise ValueError('Unsupported PNG color type.')
    raw = zlib.decompress(bytes(idat))
    if color_type == COLOR_PALETTE:
        channels = 1
    else:
        channels = _CHANNELS[color_type]
    pitch = width * channels
    rows = []
    position = 0
    previous = bytearray(pitch)
    for _ in range(height):
        filter_type = raw[position]
        position += 1
        scanline = bytearray(raw[position:position + pitch])
        position += pitch
        for index in range(pitch):
            left = scanline[index - channels] if index >= channels else 0
            above = previous[index]
            upper_left = previous[index - channels] if index >= channels else 0
            if filter_type == 1:
                scanline[index] = (scanline[index] + left) & 255
            elif filter_type == 2:
                scanline[index] = (scanline[index] + above) & 255
            elif filter_type == 3:
                scanline[index] = (scanline[index] + ((left + above) // 2)) & 255
            elif filter_type == 4:
                scanline[index] = (
                    scanline[index] + _paeth(left, above, upper_left)) & 255
            elif filter_type != 0:
                raise ValueError('Unsupported PNG row filter.')
        rows.append(scanline)
        previous = scanline
    gray = bytearray(width * height)
    for y, scanline in enumerate(rows):
        for x in range(width):
            if color_type == COLOR_GRAY:
                value = scanline[x]
            elif color_type == COLOR_GRAY_ALPHA:
                value = scanline[x * 2]
            elif color_type == COLOR_RGB:
                value = round(sum(scanline[x * 3:x * 3 + 3]) / 3)
            elif color_type == COLOR_RGBA:
                value = round(sum(scanline[x * 4:x * 4 + 3]) / 3)
            else:
                value = round(sum(palette[scanline[x]]) / 3)
            gray[y * width + x] = value
    return width, height, bytes(gray)
