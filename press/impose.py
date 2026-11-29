import json

from .composite import composite
from .coverage import coverage
from .output import encoded
from .package import bundle
from .paper import PAPERS
from .piece import render
from .packing import pack
from .png import encode_png
from .screen import ANGLES, screen
from .separation import PLATES
from .sheet import blit, crop_rgb, rotate90, shift_rect


def frames_of(pieces):
    frames, owners = [], []
    for index, piece in enumerate(pieces):
        for copy in range(piece.quantity):
            frames.append((piece.width + 2 * piece.bleed,
                           piece.height + 2 * piece.bleed, piece.rotate))
            owners.append((index, copy))
    return frames, owners


def impose(imposition):
    sheet, settings, pieces = imposition.sheet, imposition.settings, imposition.pieces
    ppm = sheet.ppm
    sheet_width, sheet_height = sheet.pixel_width, sheet.pixel_height
    top, right, bottom, left = sheet.margins
    frames, owners = frames_of(pieces)
    placements = pack(frames, sheet.printable_width, sheet.printable_height)
    if placements is None:
        sizes = ', '.join(f'{width}×{height}' for width, height, _ in frames)
        raise ValueError(f'Does not fit: bleed frames {sizes} mm cannot be arranged '
                         f'in the printable area of {sheet.printable_width} × '
                         f'{sheet.printable_height} mm. Adjust size, bleed, or quantity.')
    rendered = [render(piece, ppm, settings) for piece in pieces]
    planes = [bytearray(sheet_width * sheet_height) for _ in PLATES]
    instances = []
    for (owner, copy), (x_mm, y_mm, rotated) in zip(owners, placements):
        piece_planes, width, height = rendered[owner]
        if rotated:
            piece_planes = [rotate90(plane, width, height) for plane in piece_planes]
            width, height = height, width
        ox = (left + x_mm) * ppm
        oy = (top + y_mm) * ppm
        for target, plane in zip(planes, piece_planes):
            blit(target, sheet_width, plane, width, height, ox, oy)
        instances.append((owner, copy, ox, oy, width, height, rotated))
    separated = coverage(planes)
    if settings.cell >= 2:
        # One paper-side screen per ink for the whole sheet; rotating a
        # piece never rotates this grid.
        planes = [screen(plane, sheet_width, sheet_height, settings.cell, angle)
                  for plane, angle in zip(planes, ANGLES)]
    shifted = [bytearray(sheet_width * sheet_height) for _ in PLATES]
    for owner, copy, ox, oy, width, height, rotated in instances:
        for plate, (dx, dy) in enumerate(pieces[owner].offsets):
            shift_rect(planes[plate], shifted[plate], sheet_width, (ox, oy, width, height), dx, dy)
    registered = coverage(shifted)
    proof = composite(shifted, PAPERS[settings.paper])
    images = {'proof': encode_png(sheet_width, sheet_height, proof)}
    for name, plane in zip(PLATES, shifted):
        images[name] = encode_png(sheet_width, sheet_height,
                                  bytes(255 - value for value in plane), color=False)
    archive = {f'{name}.png': image for name, image in images.items()}
    cuts, placements_out = [], []
    for owner, copy, ox, oy, width, height, rotated in instances:
        piece = pieces[owner]
        pad = piece.bleed * ppm
        cut_width, cut_height = piece.width * ppm, piece.height * ppm
        if rotated:
            cut_width, cut_height = cut_height, cut_width
        cut_x, cut_y = ox + pad, oy + pad
        name = f'piece-{owner + 1}-copy-{copy + 1}.png'
        png = encode_png(cut_width, cut_height,
                         crop_rgb(proof, sheet_width, cut_x, cut_y, cut_width, cut_height))
        archive[f'pieces/{name}'] = png
        cut_mm = {'x': cut_x // ppm, 'y': cut_y // ppm,
                  'width': cut_width // ppm, 'height': cut_height // ppm}
        cuts.append({'name': name, 'piece': owner + 1, 'copy': copy + 1, 'rotated': rotated,
                     'image': encoded(png),
                     'cut': {'x': cut_x, 'y': cut_y, 'width': cut_width, 'height': cut_height},
                     'cutMm': cut_mm})
        placements_out.append({'piece': owner + 1, 'copy': copy + 1, 'rotated': rotated,
                               'frameMm': {'x': ox // ppm, 'y': oy // ppm,
                                           'width': width // ppm, 'height': height // ppm},
                               'framePx': {'x': ox, 'y': oy, 'width': width, 'height': height},
                               'cutMm': cut_mm,
                               'cutPx': {'x': cut_x, 'y': cut_y,
                                         'width': cut_width, 'height': cut_height}})
    layout = {'sheet': {'widthMm': sheet.width, 'heightMm': sheet.height, 'pixelsPerMm': ppm,
                        'widthPx': sheet_width, 'heightPx': sheet_height,
                        'marginsMm': dict(zip(('top', 'right', 'bottom', 'left'), sheet.margins)),
                        'printableMm': {'x': left, 'y': top,
                                        'width': sheet.printable_width,
                                        'height': sheet.printable_height}},
              'placements': placements_out}
    archive['imposition.json'] = json.dumps(layout, indent=1).encode()
    return {'images': {name: encoded(image) for name, image in images.items()},
            'coverage': {'separated': separated, 'registered': registered},
            'pieces': cuts, 'layout': layout, 'zip': encoded(bundle(archive))}
