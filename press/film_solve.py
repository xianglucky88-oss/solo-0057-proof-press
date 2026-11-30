from .film_model import PLATES, build_luts, render_film
from .film_recipe import find_recipe
from .registration import move_plane

MASK_CLEAR = (180, 180, 180)
MASK_OK = (245, 245, 240)
MASK_FAIL = (200, 30, 40)
MAX_SAMPLE_POINTS = 100


def allocate(job):
    """Return recipe per label plus the shared transmittance tables."""
    luts = build_luts(job.levels)
    recipes = {}
    for spec in job.colors:
        recipes[spec.label] = find_recipe(spec, job, luts)
    return recipes, luts


def build_planes(job, recipes):
    """Pre-registration plates, clipped so no plate can land ink on clear film."""
    width, height = job.width, job.height
    planes = [bytearray(job.pixel_count) for _ in PLATES]
    for index, label in enumerate(job.labels):
        if label == 0:
            continue
        recipe = recipes.get(label)
        if recipe is None:
            continue
        x, y = index % width, index // width
        for plate, (dx, dy) in enumerate(job.offsets):
            target_x, target_y = x + dx, y + dy
            if 0 <= target_x < width and 0 <= target_y < height and job.labels[target_y * width + target_x] != 0:
                planes[plate][index] = recipe[plate]
    return planes


def register(job, planes):
    return [move_plane(plane, job.width, job.height, *job.offsets[plate])
            for plate, plane in enumerate(planes)]


def verify(job, registered, proofs):
    """Check clear areas stay ink-free and every pixel meets its signed target."""
    proof_a, proof_b = proofs
    specs = {spec.label: spec for spec in job.colors}
    failures = {}
    clear_violations = 0
    for index, label in enumerate(job.labels):
        if label == 0:
            if any(plane[index] != 0 for plane in registered):
                clear_violations += 1
            continue
        spec = specs[label]
        start = index * 3
        ok_a = all(abs(proof_a[start + channel] - spec.target_a[channel]) <= spec.tolerance_a
                   for channel in range(3))
        ok_b = all(abs(proof_b[start + channel] - spec.target_b[channel]) <= spec.tolerance_b
                   for channel in range(3))
        if not (ok_a and ok_b):
            failures.setdefault(label, []).append((index % job.width, index // job.width))
    return failures, clear_violations


def failure_mask(job, failures):
    mask = bytearray()
    failing = set()
    for points in failures.values():
        failing.update(points)
    for index, label in enumerate(job.labels):
        if label == 0:
            mask.extend(MASK_CLEAR)
        elif (index % job.width, index // job.width) in failing:
            mask.extend(MASK_FAIL)
        else:
            mask.extend(MASK_OK)
    return bytes(mask)


def solve(job):
    recipes, luts = allocate(job)
    pre_planes = build_planes(job, recipes)
    registered = register(job, pre_planes)
    proof_a = render_film(registered, job.base_a, job.white, luts)
    proof_b = render_film(registered, job.base_b, job.white, luts)
    failures, clear_violations = verify(job, registered, (proof_a, proof_b))
    labels_without_recipe = sorted(label for label, recipe in recipes.items() if recipe is None)
    color_report = []
    for spec in job.colors:
        recipe = recipes[spec.label]
        entry = {'label': spec.label, 'feasible': recipe is not None,
                 'failedPixels': len(failures.get(spec.label, ()))}
        if recipe is not None:
            entry['recipe'] = dict(zip(PLATES, recipe))
        color_report.append(entry)
    return {
        'recipes': recipes,
        'prePlanes': pre_planes,
        'registered': registered,
        'proofA': proof_a,
        'proofB': proof_b,
        'failures': failures,
        'clearViolations': clear_violations,
        'labelsWithoutRecipe': labels_without_recipe,
        'colorReport': color_report,
        'mask': failure_mask(job, failures),
        'ok': not failures and not clear_violations and not labels_without_recipe,
    }
