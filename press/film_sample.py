import base64

from .film_model import build_luts, render_pixel

WIDTH, HEIGHT = 360, 240
BORDER = 12
GAP = 20
# (label, recipe w/c/m/y/k) chosen so the sample exercises white minimization.
SAMPLE_RECIPES = (
    (1, (0, 255, 0, 0, 0)),
    (2, (128, 0, 200, 200, 0)),
    (3, (255, 255, 200, 0, 0)),
    (4, (60, 0, 0, 0, 255)),
)
SAMPLE_BASE_A = (245, 245, 242)
SAMPLE_BASE_B = (28, 30, 34)
SAMPLE_WHITE = (252, 252, 250)
SAMPLE_LEVELS = {'C': [128, 255], 'M': [128, 200], 'Y': [128, 200], 'K': [128, 255]}
SAMPLE_TOLERANCE = 4


def label_map():
    labels = bytearray(WIDTH * HEIGHT)
    patch_w = (WIDTH - 2 * BORDER - GAP) // 2
    patch_h = (HEIGHT - 2 * BORDER - GAP) // 2
    boxes = ((BORDER, BORDER), (BORDER + patch_w + GAP, BORDER),
             (BORDER, BORDER + patch_h + GAP),
             (BORDER + patch_w + GAP, BORDER + patch_h + GAP))
    for (label, _), (origin_x, origin_y) in zip(SAMPLE_RECIPES, boxes):
        for y in range(origin_y, origin_y + patch_h):
            start = y * WIDTH + origin_x
            labels[start:start + patch_w] = bytes([label]) * patch_w
    return bytes(labels)


def sample_job():
    levels = {name: [0] + amounts for name, amounts in SAMPLE_LEVELS.items()}
    luts = build_luts(levels)
    colors = []
    for label, recipe in SAMPLE_RECIPES:
        target_a = render_pixel(recipe, SAMPLE_BASE_A, SAMPLE_WHITE, luts)
        target_b = render_pixel(recipe, SAMPLE_BASE_B, SAMPLE_WHITE, luts)
        colors.append({'label': label, 'targetA': list(target_a), 'targetB': list(target_b),
                       'toleranceA': SAMPLE_TOLERANCE, 'toleranceB': SAMPLE_TOLERANCE})
    return {
        'width': WIDTH, 'height': HEIGHT,
        'labels': base64.b64encode(label_map()).decode('ascii'),
        'baseA': list(SAMPLE_BASE_A), 'baseB': list(SAMPLE_BASE_B),
        'white': list(SAMPLE_WHITE), 'colors': colors,
        'levels': {name: list(amounts) for name, amounts in SAMPLE_LEVELS.items()},
        'offsets': [[0, 0]] * 5,
    }
