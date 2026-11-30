from .paper import PAPERS
from .separation import PLATES, separate
from .stage import finish_plates
from .composite import composite
from .coverage import coverage
from .png import encode_png
from .output import payload
from .calibrated_workflow import calibrated_proof


def legacy_proof(raster, settings):
    plates = separate(raster, settings.black, settings.ink)
    printed = finish_plates(plates, raster, settings)
    width, height = raster.width, raster.height
    images = {'proof': encode_png(width, height, composite(printed, PAPERS[settings.paper]))}
    for name, plate in zip(PLATES, printed):
        inverse = bytes(255 - value for value in plate)
        images[name] = encode_png(width, height, inverse, color=False)
    return payload(images, {'separated': coverage(plates), 'registered': coverage(printed)})


def proof(raster, settings, store=None):
    if not settings.calibration:
        return legacy_proof(raster, settings)
    if store is None:
        raise ValueError('Calibration storage is unavailable.')
    calibration = store.get_calibration(settings.calibration)
    return calibrated_proof(raster, settings, calibration, settings.calibration,
                            save=store.save_job)
