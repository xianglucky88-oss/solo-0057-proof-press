from .screen_grid import thresholds

ANGLES = (15, 75, 0, 45)


def screen(plane, width, height, cell, angle):
    return bytearray(255 if value == 255 or value / 255 > threshold else 0
                     for value, threshold in zip(plane, thresholds(width, height, cell, angle)))
