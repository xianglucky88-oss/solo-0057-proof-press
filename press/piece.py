from .raster import Raster
from .separation import separate


def render(piece, ppm, settings):
    """Place the artwork in its bleed frame and separate to CMYK.

    The artwork is scaled proportionally to fit the finished frame; spare
    room stays paper. With an explicit crop, source pixels outside the
    crop may cover the bleed band, but never beyond this piece's bleed
    edge — where the original runs out, the band stays paper.
    """
    frame_width = piece.width * ppm
    frame_height = piece.height * ppm
    pad = piece.bleed * ppm
    width, height = frame_width + 2 * pad, frame_height + 2 * pad
    image = piece.image
    if piece.crop is None:
        crop_x, crop_y, crop_width, crop_height = 0, 0, image.width, image.height
    else:
        crop_x, crop_y, crop_width, crop_height = piece.crop
    scale = min(frame_width / crop_width, frame_height / crop_height)
    art_width, art_height = crop_width * scale, crop_height * scale
    art_x = pad + (frame_width - art_width) / 2
    art_y = pad + (frame_height - art_height) / 2
    rgba = bytearray(b'\xff' * (width * height * 4))
    for y in range(height):
        source_y = crop_y + (y + 0.5 - art_y) / scale
        in_frame_y = pad <= y < pad + frame_height
        for x in range(width):
            source_x = crop_x + (x + 0.5 - art_x) / scale
            if art_x <= x + 0.5 < art_x + art_width and art_y <= y + 0.5 < art_y + art_height:
                sx = max(crop_x, min(int(source_x), crop_x + crop_width - 1))
                sy = max(crop_y, min(int(source_y), crop_y + crop_height - 1))
            elif (piece.crop is not None
                  and not (in_frame_y and pad <= x < pad + frame_width)
                  and 0 <= source_x < image.width and 0 <= source_y < image.height):
                sx, sy = int(source_x), int(source_y)
            else:
                continue
            origin = (sy * image.width + sx) * 4
            target = (y * width + x) * 4
            rgba[target:target + 4] = image.rgba[origin:origin + 4]
    return separate(Raster(width, height, bytes(rgba)), settings.black, settings.ink), width, height
