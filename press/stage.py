from .screen import ANGLES, screen
from .registration import transform_plane
from .targets import draw_targets


def finish_plates(plates, raster, settings):
    result = []
    width, height = raster.width, raster.height
    for index, plate in enumerate(plates):
        plate = draw_targets(plate, width, height)
        if settings.cell >= 2:
            plate = screen(plate, width, height, settings.cell, ANGLES[index])
        corrected = transform_plane(plate, width, height, *settings.corrections[index])
        dx, dy = settings.offsets[index]
        printed = transform_plane(corrected, width, height, dx, dy, settings.angles[index])
        result.append(printed)
    return result
