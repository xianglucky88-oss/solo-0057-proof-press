from .paper import PAPERS
from .separation import PLATES, separate, separate_raw, limit_planes
from .stage import finish_plates
from .ink_zone import (parse_zone, apply_continuous_zone, apply_screen_zone,
                       build_masks, zone_report, zone_indices)
from .composite import composite
from .coverage import coverage
from .png import encode_png
from .output import payload


def _mask_into(base, override, zone_mask):
    """Keep base values outside the zone, take override values inside it."""
    merged = [bytearray(plane) for plane in base]
    for plate in range(len(merged)):
        target, source = merged[plate], override[plate]
        for index, inside in enumerate(zone_mask):
            if inside:
                target[index] = source[index]
    return merged


def _continuous_workflow(registered_raw, globally_limited_registered,
                         zone, width, height):
    limited, zone_mask, fine_mask = apply_continuous_zone(
        registered_raw, zone, width, height)
    printed = _mask_into(globally_limited_registered, limited, zone_mask)
    indices = list(zone_indices(zone, width))
    targets = [sum(limited[plate][index] for index in indices) for plate in range(4)]
    report = zone_report(indices, targets, limited, zone)
    return printed, report


def _screen_workflow(globally_limited_raw, registered_raw, raster, settings,
                     zone, width, height):
    from .screen import ANGLES, screen
    from .registration import move_plane

    # Unlimited proof under the same screen and registration: the reference.
    reference = []
    for index, plate in enumerate(globally_limited_raw):
        screened = screen(plate, width, height, settings.cell, ANGLES[index])
        reference.append(move_plane(screened, width, height, *settings.offsets[index]))
    # Continuous limited result in registered paper space drives the targets.
    continuous_registered = [
        move_plane(plane, width, height, *settings.offsets[index])
        for index, plane in enumerate(registered_raw)]
    continuous_limited, _, _ = apply_continuous_zone(
        continuous_registered, zone, width, height)
    final, report = apply_screen_zone(
        reference, continuous_limited, zone, width, height)
    zone_mask, _ = build_masks(zone, width, height)
    printed = _mask_into(reference, final, zone_mask)
    return printed, report


def proof(raster, settings):
    width, height = raster.width, raster.height
    zone = parse_zone(settings.zone, width, height)

    if zone is None:
        plates = separate(raster, settings.black, settings.ink)
        printed = finish_plates(plates, raster, settings)
        metrics = {'separated': coverage(plates), 'registered': coverage(printed)}
    else:
        raw = separate_raw(raster, settings.black)
        globally_limited = limit_planes(raw, settings.ink)
        # "Separated" coverage stays the conventional, globally limited view.
        separated_metrics = coverage(globally_limited)

        registered_raw = finish_plates(raw, raster, settings)
        globally_limited_registered = finish_plates(globally_limited, raster, settings)

        if settings.cell >= 2:
            printed, zone_metrics = _screen_workflow(
                globally_limited, registered_raw, raster, settings,
                zone, width, height)
        else:
            printed, zone_metrics = _continuous_workflow(
                registered_raw, globally_limited_registered,
                zone, width, height)
        metrics = {'separated': separated_metrics,
                   'registered': coverage(printed),
                   'zone': zone_metrics}

    images = {'proof': encode_png(width, height, composite(printed, PAPERS[settings.paper]))}
    for name, plate in zip(PLATES, printed):
        inverse = bytes(255 - value for value in plate)
        images[name] = encode_png(width, height, inverse, color=False)
    return payload(images, metrics)
