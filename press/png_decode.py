import binascii
import struct
import zlib


def _paeth(left, up, upper_left):
    estimate = left + up - upper_left
    option_left, option_up, option_ul = abs(estimate - left), abs(estimate - up), abs(estimate - upper_left)
    if option_left <= option_up and option_left <= option_ul:
        return left
    if option_up <= option_ul:
        return up
    return upper_left


def _unfilter(raw, width, channels, bit_depth):
    if bit_depth != 8:
        raise ValueError('Only 8-bit PNGs are supported.')
    stride = width * channels
    rows = []
    previous = bytearray(stride)
    offset = 0
    for _ in range((len(raw)) // (stride + 1)):
        kind = raw[offset]
        scan = bytearray(raw[offset + 1:offset + 1 + stride])
        offset += stride + 1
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
    """Return (width, height, channels, pixel_bytes) for 8-bit grayscale/RGB/RGBA PNGs."""
    if not isinstance(blob, (bytes, bytearray)) or blob[:8] != b'\x89PNG\r\n\x1a\n':
        raise ValueError('Expected a PNG file.')
    offset = 8
    width = height = bit_depth = color_type = None
    interlace = 0
    data = bytearray()
    palette = None
    transparency = None
    while offset < len(blob):
        length = struct.unpack('!I', blob[offset:offset + 4])[0]
        kind = blob[offset + 4:offset + 8]
        payload = blob[offset + 8:offset + 8 + length]
        if len(payload) != length:
            raise ValueError('Truncated PNG chunk.')
        offset += 12 + length
        if kind == b'IHDR':
            width, height, bit_depth, color_type, _, interlace, _ = struct.unpack('!IIBBBBB', payload)
        elif kind == b'PLTE':
            palette = payload
        elif kind == b'tRNS':
            transparency = payload
        elif kind == b'IDAT':
            data.extend(payload)
        elif kind == b'IEND':
            break
    if width is None:
        raise ValueError('PNG is missing IHDR.')
    if interlace:
        raise ValueError('Interlaced PNGs are not supported.')
    if bit_depth != 8:
        raise ValueError('Only 8-bit PNGs are supported.')
    if color_type == 0:
        channels = 1
    elif color_type == 2:
        channels = 3
    elif color_type == 6:
        channels = 4
    elif color_type == 3:
        channels = 1
    else:
        raise ValueError('Unsupported PNG color type.')
    try:
        raw = zlib.decompress(bytes(data))
    except zlib.error as error:
        raise ValueError('Invalid PNG image data.') from error
    scan = _unfilter(raw, width, channels, bit_depth)
    if color_type == 3:
        if palette is None:
            raise ValueError('Indexed PNG is missing its palette.')
        expanded = bytearray(width * height * 3)
        for index, entry in enumerate(scan):
            start = entry * 3
            expanded[index * 3:index * 3 + 3] = palette[start:start + 3]
        return width, height, 3, bytes(expanded)
    if color_type == 0 and transparency:
        # Promote grayscale with a tRNS single value to GA-like handling is not needed here;
        # grayscale plates treat every sample as an ink amount, so tRNS is ignored.
        pass
    return width, height, channels, scan


def gray_plate(blob):
    width, height, channels, pixels = decode_png(blob)
    if channels == 1:
        plane = bytearray(pixels)
    elif channels in (3, 4):
        plane = bytearray(width * height)
        for index in range(width * height):
            plane[index] = pixels[index * channels]
    else:
        raise ValueError('Unsupported plate image.')
    return width, height, plane


def rgb_proof(blob):
    width, height, channels, pixels = decode_png(blob)
    if channels == 1:
        rgb = bytearray(width * height * 3)
        for index in range(width * height):
            value = pixels[index]
            rgb[index * 3:index * 3 + 3] = bytes((value, value, value))
        return width, height, rgb
    if channels not in (3, 4):
        raise ValueError('Unsupported proof image.')
    rgb = bytearray(width * height * 3)
    for index in range(width * height):
        rgb[index * 3:index * 3 + 3] = pixels[index * channels:index * channels + 3]
    return width, height, rgb
