from io import BytesIO
from zipfile import ZipFile, ZIP_DEFLATED


def package(images):
    buffer = BytesIO()
    with ZipFile(buffer, 'w', compression=ZIP_DEFLATED) as archive:
        for name, content in images.items():
            archive.writestr(name + '.png', content)
    return buffer.getvalue()
