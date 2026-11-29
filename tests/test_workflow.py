"""Integration tests for the full retouch workflow on the built-in chart."""
import base64
import io
import sys
import unittest
import zipfile
from fractions import Fraction
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from press.chart import chart
from press.settings import Settings
from press.retouch import (retouch, plate, screened_plate, expose,
                           scaled_light)
from press.workflow import proof


class RetouchWorkflowTests(unittest.TestCase):
    def setUp(self):
        self.raster = chart()
        self.settings = Settings(0.75, 2.6, 'white', 5,
                                 [[0, 0], [0, 0], [0, 0], [0, 0]])
        self.ones = [[Fraction(1)] * 3 for _ in range(3)]
        self.plane = screened_plate(self.raster, self.settings, 3)
        self.width = self.raster.width
        light = scaled_light(self.plane, self.width, self.raster.height,
                             self.ones, 1)
        openings = [i for i, value in enumerate(self.plane) if value]
        self.fine = next(i for i in openings
                         if light[i] >= 6 and 3 < i % self.width
                         < self.width - 3 and 3 < i // self.width
                         < self.raster.height - 3)
        self.hole = next(i for i in openings if light[i] >= 5)

    def document(self, blackable):
        return {
            'plate': 'K',
            'weights': [[1, 1, 1], [1, 1, 1], [1, 1, 1]],
            'lowThreshold': 6,
            'highThreshold': 4,
            'blackable': [[i % self.width, i // self.width]
                          for i in blackable],
            'fine': [[self.fine % self.width, self.fine // self.width]],
            'holes': [[self.hole % self.width, self.hole // self.width]],
        }

    def neighbours(self):
        hx, hy = self.hole % self.width, self.hole // self.width
        return [ny * self.width + nx
                for ny in range(hy - 1, hy + 2)
                for nx in range(hx - 1, hx + 2)
                if 0 <= nx < self.width and 0 <= ny < self.raster.height
                and self.plane[ny * self.width + nx]][:16]

    def test_retouch_delivers_film_and_two_proofs(self):
        output = retouch(self.raster, self.settings,
                         self.document(self.neighbours()))
        self.assertEqual(set(output['images']),
                         {'retouchFilm', 'lowPlate', 'highPlate',
                          'proofLow', 'proofHigh'})
        self.assertEqual(output['coverage']['plate'], 'K')
        archive = zipfile.ZipFile(io.BytesIO(base64.b64decode(output['zip'])))
        self.assertEqual(sorted(archive.namelist()),
                         ['proof-high-K.png', 'proof-low-K.png',
                          'retouch-film-K.png'])
        # Every delivered image decodes as a non-empty PNG.
        for name, encoded in output['images'].items():
            data = base64.b64decode(encoded)
            self.assertTrue(data.startswith(b'\x89PNG'), name)

    def test_returned_film_independently_reproduces_both_prints(self):
        output = retouch(self.raster, self.settings,
                         self.document(self.neighbours()))
        film = bytearray(self.plane)
        for x, y in output['coverage']['blackCells']:
            self.assertEqual(film[y * self.width + x], 255)
            film[y * self.width + x] = 0
        low = expose(film, self.width, self.raster.height, self.ones,
                     Fraction(6))
        high = expose(film, self.width, self.raster.height, self.ones,
                      Fraction(4))
        self.assertEqual(low[self.fine], 255)       # fine stroke prints
        self.assertEqual(high[self.hole], 0)        # hole stays blank
        self.assertLessEqual(output['coverage']['blacked'], 16)

    def test_infeasible_job_keeps_proof_available(self):
        baseline = proof(self.raster, self.settings)
        with self.assertRaises(ValueError):
            retouch(self.raster, self.settings, self.document([]))
        # The ordinary proof payload is untouched by the failed retouch.
        self.assertIn('proof', baseline['images'])
        self.assertIn('zip', baseline)

    def test_plate_endpoint_returns_pre_registration_mask(self):
        data = plate(self.raster, self.settings, {'plate': 'K'})
        self.assertEqual(data['width'], self.width)
        self.assertEqual(data['height'], self.raster.height)
        self.assertEqual(len(base64.b64decode(data['mask'])),
                         self.width * self.raster.height)
        self.assertEqual(base64.b64decode(data['mask']), bytes(self.plane))

    def test_film_png_uses_white_openings_black_opaque(self):
        import struct
        import zlib
        output = retouch(self.raster, self.settings,
                         self.document(self.neighbours()))
        data = base64.b64decode(output['images']['retouchFilm'])

        def grayscale(png):
            # Parse IHDR and IDAT of the single-channel PNGs we encode.
            pos, idat = 8, b''
            width = height = None
            while pos < len(png):
                length = struct.unpack('!I', png[pos:pos + 4])[0]
                kind = png[pos + 4:pos + 8]
                payload = png[pos + 8:pos + 8 + length]
                if kind == b'IHDR':
                    width, height, bit, colour = struct.unpack(
                        '!IIBB', payload[:10])
                    self.assertEqual(bit, 8)
                    self.assertEqual(colour, 0)
                elif kind == b'IDAT':
                    idat += payload
                pos += 12 + length
            raw = zlib.decompress(idat)
            stride = width + 1          # one filter byte per scanline
            pixels = bytearray()
            for row in range(height):
                self.assertEqual(raw[row * stride], 0)
                pixels += raw[row * stride + 1:(row + 1) * stride]
            return width, height, pixels

        width, height, pixels = grayscale(data)
        blacked = {y * width + x for x, y
                   in output['coverage']['blackCells']}
        for index, opening in enumerate(self.plane):
            if index in blacked:
                self.assertEqual(pixels[index], 0)       # black = opaque
            elif opening:
                self.assertEqual(pixels[index], 255)     # white = opening
            else:
                self.assertEqual(pixels[index], 0)       # black = opaque
        # The actual ink plates keep the press convention (ink = black).
        low_png = base64.b64decode(output['images']['lowPlate'])
        _, _, low_pixels = grayscale(low_png)
        from press.retouch import expose
        from fractions import Fraction
        low = expose(bytearray(self._film(output)), width, height,
                     self.ones, Fraction(6))
        for index, ink in enumerate(low):
            self.assertEqual(low_pixels[index], 255 - ink)

    def _film(self, output):
        film = bytearray(self.plane)
        for x, y in output['coverage']['blackCells']:
            film[y * self.width + x] = 0
        return film


if __name__ == '__main__':
    unittest.main()
