def rotate90(plane, width, height):
    """Quarter-turn a plane; the result is height × width."""
    result = bytearray(width * height)
    for y in range(height):
        row = y * width
        for x in range(width):
            result[x * height + height - 1 - y] = plane[row + x]
    return result


def blit(target, target_width, plane, width, height, ox, oy):
    for row in range(height):
        source = row * width
        destination = (oy + row) * target_width + ox
        target[destination:destination + width] = plane[source:source + width]


def shift_rect(source, target, sheet_width, rect, dx, dy):
    """Shift ink inside rect by (dx, dy), clipped to the rect.

    Ink that would leave the bleed frame is dropped, so it can never
    intrude into a neighbouring piece.
    """
    x0, y0, width, height = rect
    left, right = max(x0, x0 + dx), min(x0 + width, x0 + width + dx)
    if left >= right:
        return
    for y in range(max(y0, y0 + dy), min(y0 + height, y0 + height + dy)):
        destination = y * sheet_width + left
        origin = (y - dy) * sheet_width + left - dx
        target[destination:destination + right - left] = source[origin:origin + right - left]


def crop_rgb(rgb, width, x, y, crop_width, crop_height):
    pitch = width * 3
    start = y * pitch + x * 3
    return b''.join(rgb[start + row * pitch:start + row * pitch + crop_width * 3]
                    for row in range(crop_height))
