from .paper import PAPERS
from .separation import PLATES, separate
from .stage import finish_plates
from .composite import composite
from .coverage import coverage
from .png import encode_png
from .output import payload
from .film_output import film_payload
from .film_solve import solve


def proof(raster, settings):
    plates = separate(raster, settings.black, settings.ink)
    printed = finish_plates(plates, raster, settings)
    width, height = raster.width, raster.height
    images = {'proof': encode_png(width, height, composite(printed, PAPERS[settings.paper]))}
    for name, plate in zip(PLATES, printed):
        inverse = bytes(255 - value for value in plate)
        images[name] = encode_png(width, height, inverse, color=False)
    return payload(images, {'separated': coverage(plates), 'registered': coverage(printed)})


def film_proof(job):
    return film_payload(job, solve(job))
