import base64

from .package import package


def encoded(value):
    return base64.b64encode(value).decode('ascii')


def encode_images(images):
    return {name: encoded(image) for name, image in images.items()}


def payload(images, metrics):
    return {'images': {name: encoded(image) for name, image in images.items()},
            'coverage': metrics, 'zip': encoded(package(images))}
