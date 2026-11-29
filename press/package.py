from io import BytesIO
from zipfile import ZipFile, ZIP_DEFLATED


def package(images):
    return bundle({name + '.png': content for name, content in images.items()})


def bundle(files):
    buffer = BytesIO()
    with ZipFile(buffer, 'w', compression=ZIP_DEFLATED) as archive:
        for name, content in files.items():
            archive.writestr(name, content)
    return buffer.getvalue()
