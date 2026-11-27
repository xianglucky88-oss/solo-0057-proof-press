from .screen import ANGLES, screen
from .registration import move_plane


def finish_plates(plates, raster, settings):
    result = []
    for index, plate in enumerate(plates):
        if settings.cell >= 2:
            plate = screen(plate, raster.width, raster.height, settings.cell, ANGLES[index])
        shifted = move_plane(plate, raster.width, raster.height, *settings.offsets[index])
        result.append(shifted)
    return result
