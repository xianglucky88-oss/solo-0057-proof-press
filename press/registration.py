from math import cos, floor, radians, sin


def move_plane(plane, width, height, dx, dy):
    if dx == 0 and dy == 0:
        return plane
    result = bytearray(width * height)
    left, right = max(0, dx), min(width, width + dx)
    if left >= right:
        return result
    for y in range(max(0, dy), min(height, height + dy)):
        target = y * width + left
        origin = (y - dy) * width + left - dx
        result[target:target + right - left] = plane[origin:origin + right - left]
    return result


def transform_plane(plane, width, height, dx, dy, angle):
    """Rotate a plate about the paper centre, then translate it.

    A point u of the plate lands at R(angle)·(u − c) + c + (dx, dy), where
    c is the paper centre.  Sampling is bilinear and anything past the
    paper edge is dropped, so the paper bounds the result.
    """
    if dx == 0 and dy == 0 and angle == 0:
        return plane
    if angle == 0 and float(dx).is_integer() and float(dy).is_integer():
        return move_plane(plane, width, height, int(dx), int(dy))
    ct, st = cos(radians(angle)), sin(radians(angle))
    cx, cy = (width - 1) / 2, (height - 1) / 2
    result = bytearray(width * height)
    for y in range(height):
        # Inverse map: sample the plate at R(−angle)·(p − c − t) + c.
        bx, by = -cx - dx, y - cy - dy
        ux = ct * bx + st * by + cx
        uy = -st * bx + ct * by + cy
        row = y * width
        for x in range(width):
            x0, y0 = floor(ux), floor(uy)
            if 0 <= x0 < width - 1 and 0 <= y0 < height - 1:
                fx, fy = ux - x0, uy - y0
                i = y0 * width + x0
                top = plane[i] + (plane[i + 1] - plane[i]) * fx
                bottom = plane[i + width] + (plane[i + width + 1] - plane[i + width]) * fx
                result[row + x] = round(top + (bottom - top) * fy)
            elif 0 <= x0 < width and 0 <= y0 < height:
                result[row + x] = plane[y0 * width + x0]
            ux += ct
            uy -= st
    return result
