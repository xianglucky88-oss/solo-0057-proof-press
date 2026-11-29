"""HTTP-facing glue for the continuous card-run workflows."""

from .batch import load, store, token
from .delivery import read_actual, read_delivery, with_protection
from .output import encode_images, encoded
from .run import plan, plate_archive, preview, replay


def _delivery_for(document):
    key = document.get('token')
    if isinstance(key, str) and key:
        delivery = load(key)
        if delivery is None:
            raise ValueError('Unknown delivery order token. Plan the order again.')
        return delivery, key
    delivery = read_delivery(document.get('delivery', document))
    delivery = with_protection(delivery, document.get('protect'))
    return delivery, token(document)


def _plan_payload(document, delivery):
    result = plan(delivery)
    result.update(summary(delivery), token=token(document))
    return result


def plan_request(document):
    delivery = read_delivery(document)
    delivery = with_protection(delivery, document.get('protect'))
    store(document, delivery)
    return _plan_payload(document, delivery)


def preview_request(document):
    delivery, key = _delivery_for(document)
    result = summary(delivery)
    result['sheets'] = preview(delivery)['sheets']
    for sheet in result['sheets']:
        sheet['images'] = encode_images(sheet['images'])
    result['token'] = key
    return result


def summary(delivery):
    return {'count': delivery.count,
            'contacts': [{'x': x, 'y': y} for x, y in delivery.contacts],
            'cleanable_gaps': [index for index, allowed in enumerate(delivery.gaps)
                               if allowed],
            'gaps': list(delivery.gaps)}


def verify_request(document):
    delivery, key = _delivery_for(document)
    actual = read_actual(document, delivery)
    result = replay(delivery, actual.orientations, actual.cleaning_gaps)
    plates = plate_archive(delivery)
    for sheet, sheet_plates in zip(result['sheets'], plates):
        images = sheet.pop('images')
        sheet['images'] = encode_images(
            {name: image for name, image in images.items() if name in ('composite', 'clean')})
        sheet['plates'] = encode_images(sheet_plates)
    result['orientations'] = list(actual.orientations)
    result['token'] = key
    result['zip'] = encoded(result['zip'])
    return result


def batch_request(key):
    delivery = load(key)
    if delivery is None:
        raise ValueError('Unknown delivery order token. Plan the order again.')
    result = summary(delivery)
    result['sheets'] = preview(delivery)['sheets']
    for sheet in result['sheets']:
        sheet['images'] = encode_images(sheet['images'])
    result['token'] = key
    return result
