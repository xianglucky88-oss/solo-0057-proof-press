import base64
import json
from io import BytesIO
from zipfile import ZIP_DEFLATED, ZipFile

from .film_model import PLATES
from .png import encode_png


def encoded(value):
    return base64.b64encode(value).decode('ascii')


def inverted(plane):
    return bytes(255 - value for value in plane)


def build_zip(job, result):
    width, height = job.width, job.height
    buffer = BytesIO()
    with ZipFile(buffer, 'w', compression=ZIP_DEFLATED) as archive:
        for name, plane in zip(PLATES, result['prePlanes']):
            archive.writestr(f'{name}.png', encode_png(width, height, inverted(plane), color=False))
        sidecar = {
            'convention': 'grayscale: 0 black = full ink, 255 white = no ink',
            'plates': list(PLATES),
            'offsets': {name: list(offset) for name, offset in zip(PLATES, job.offsets)},
            'baseA': list(job.base_a), 'baseB': list(job.base_b),
            'whiteSolid': list(job.white),
            'recipes': {str(label): (dict(zip(PLATES, recipe)) if recipe else None)
                        for label, recipe in result['recipes'].items()},
            'ok': result['ok'],
            'labelsWithoutRecipe': result['labelsWithoutRecipe'],
            'clearViolations': result['clearViolations'],
            'failedPixels': {str(label): points[:100] for label, points in result['failures'].items()},
        }
        archive.writestr('film.json', json.dumps(sidecar, indent=2).encode())
    return buffer.getvalue()


def film_payload(job, result):
    width, height = job.width, job.height
    images = {
        'proofA': encode_png(width, height, result['proofA']),
        'proofB': encode_png(width, height, result['proofB']),
        'mask': encode_png(width, height, result['mask']),
    }
    for name, plane in zip(PLATES, result['prePlanes']):
        images[name] = encode_png(width, height, inverted(plane), color=False)
    white_total = sum(result['registered'][0])
    color_total = sum(sum(plane) for plane in result['registered'][1:])
    failed_points = sorted(point for points in result['failures'].values() for point in points)
    return {
        'ok': result['ok'],
        'images': {name: encoded(value) for name, value in images.items()},
        'zip': encoded(build_zip(job, result)),
        'offsets': {name: list(offset) for name, offset in zip(PLATES, job.offsets)},
        'whiteUsed': white_total,
        'colorUsed': color_total,
        'clearViolations': result['clearViolations'],
        'labelsWithoutRecipe': result['labelsWithoutRecipe'],
        'colors': result['colorReport'],
        'failedSamples': failed_points[:100],
        'failedCount': len(failed_points),
    }
