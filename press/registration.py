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
