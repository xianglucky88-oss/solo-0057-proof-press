from math import cos, radians, sin


def thresholds(width, height, cell, angle):
    angle = radians(angle)
    ca, sa = cos(angle) / cell, sin(angle) / cell
    for y in range(height):
        for x in range(width):
            u = (x + .5)*ca + (y + .5)*sa
            v = -(x + .5)*sa + (y + .5)*ca
            du, dv = abs(u % 1 - .5), abs(v % 1 - .5)
            yield 4 * max(du, dv) ** 2
