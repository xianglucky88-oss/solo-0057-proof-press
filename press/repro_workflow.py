import base64

from .png import encode_png
from .repro import PLATES, build_direct, remake_plate, simulate, verify


def run_repro(planes, proof, width, height, job):
    # 1. All four retained plates, mounted at their recorded positions.
    direct = build_direct(planes, width, height, job.offsets)
    failure = verify(direct, job.ratios, width, height, job.direction,
                     job.paper, proof, job.ink_limit)
    retained_rgb, retained_drag, _totals = simulate(
        direct, job.ratios, width, height, job.direction, job.paper)

    images = {
        'retained_proof': encode_png(width, height, retained_rgb),
    }
    if failure is None:
        return {
            'verdict': 'retain',
            'message': 'All four retained plates pass; reprint the files unchanged.',
            'failure': None,
            'images': images,
            'plate_png': None,
            'recompute': None,
            'coverage': _coverage(direct, retained_drag, width, height),
        }

    # 2. Try remaking exactly one plate at zero offset.
    attempt = remake_plate(planes, job.offsets, job.ratios, width, height,
                           job.direction, job.paper, proof, job.ink_limit)
    if attempt.get('failed'):
        return {
            'verdict': 'impossible',
            'message': 'Neither full retention nor a single-plate remake satisfies the work order.',
            'failure': failure,
            'block': attempt['block'],
            'images': images,
            'plate_png': None,
            'recompute': None,
            'coverage': _coverage(direct, retained_drag, width, height),
        }

    remake_index = PLATES.index(attempt['plate'])
    new_planes = [plane[:] for plane in planes]
    new_planes[remake_index] = attempt['plane']
    new_offsets = [list(offset) for offset in job.offsets]
    new_offsets[remake_index] = [0, 0]
    new_direct = build_direct(new_planes, width, height, new_offsets)
    new_rgb, new_drag, new_totals = simulate(
        new_direct, job.ratios, width, height, job.direction, job.paper)
    recheck = verify(new_direct, job.ratios, width, height, job.direction,
                     job.paper, proof, job.ink_limit)
    if recheck is not None:
        raise RuntimeError(f'Solver produced an invalid {attempt["plate"]} plate at {recheck}.')

    new_plate_png = encode_png(width, height, attempt['plane'], color=False)
    images['remade_proof'] = encode_png(width, height, new_rgb)
    recompute = _recompute_bundle(
        new_planes, job, new_offsets, width, height, remake_index)
    return {
        'verdict': 'remake',
        'message': f'Remake the {attempt["plate"]} plate; the other three stay on file.',
        'remade_plate': attempt['plate'],
        'failure': failure,
        'images': images,
        'plate_png': new_plate_png,
        'recompute': recompute,
        'coverage': _coverage(new_direct, new_drag, width, height),
    }


def _coverage(direct, drag, width, height):
    count = width * height
    means = [100 * sum(direct[ink]) / (255 * count) for ink in range(4)]
    peak = max(sum(direct[ink][i] + (drag[ink][i] if drag else 0) for ink in range(4))
               for i in range(count)) / 255 * 100
    return {'means': means, 'peak_ink': peak}


def _recompute_bundle(new_planes, job, offsets, width, height, remake_index):
    """Self-contained JSON bundle: every input plus a standard-library Python script."""
    record = {
        'width': width,
        'height': height,
        'paper': list(job.paper),
        'direction': job.direction,
        'ratios': list(job.ratios),
        'ink_limit': job.ink_limit,
        'ink_response': [list(row) for row in
                         ((.8, .14, .05), (.03, .76, .17),
                          (.03, .08, .82), (.9, .9, .88))],
        'remade_plate': PLATES[remake_index],
        'plates': [
            {'name': PLATES[i], 'offset': list(offsets[i]),
             'remade': i == remake_index,
             'values_base64': _b64(bytes(new_planes[i]))}
            for i in range(4)],
    }
    return {'record': record, 'script': RECOMPUTE_SCRIPT}


def _b64(blob):
    return base64.b64encode(blob).decode('ascii')


RECOMPUTE_SCRIPT = r'''#!/usr/bin/env python3
"""Recompute the remade composite from the delivered bundle.

Usage: python3 recompute.py bundle.json [out.png]
Standard library only.
"""
import base64
import json
import struct
import sys
import zlib


def transmittance(response, channel, amount):
    return 1 - response[channel] * amount / 255


def place(plane, width, height, dx, dy):
    out = bytearray(width * height)
    left, right = max(0, dx), min(width, width + dx)
    if left >= right:
        return out
    for y in range(max(0, dy), min(height, height + dy)):
        out[y * width + left:y * width + right] = \
            plane[(y - dy) * width + left - dx:(y - dy) * width + right - dx]
    return out


def main():
    with open(sys.argv[1], encoding='utf-8') as handle:
        record = json.load(handle)
    width, height = record['width'], record['height']
    paper = record['paper']
    ratios, response = record['ratios'], record['ink_response']
    dx, dy = {'right': (1, 0), 'left': (-1, 0),
              'down': (0, 1), 'up': (0, -1)}[record['direction']]
    planes = [base64.b64decode(item['values_base64']) for item in record['plates']]
    offsets = [item['offset'] for item in record['plates']]
    direct = [place(planes[i], width, height, offsets[i][0], offsets[i][1])
              for i in range(4)]
    rgb = bytearray(width * height * 3)
    worst = 0.0
    for index in range(width * height):
        x, y = index % width, index // width
        up_x, up_y = x - dx, y - dy
        has_up = 0 <= up_x < width and 0 <= up_y < height
        total = 0.0
        for channel, base in enumerate(paper):
            value = float(base)
            for ink in range(4):
                d = direct[ink][index]
                g = round(direct[ink][up_y * width + up_x] * ratios[ink]) if has_up else 0
                if channel == 0:
                    total += (d + g) / 255
                value *= transmittance(response[ink], channel, d)
                value *= transmittance(response[ink], channel, g)
            rgb[index * 3 + channel] = round(value)
        worst = max(worst, total)
    print(f'Peak total ink: {worst:.4f} (limit {record["ink_limit"]})')
    if len(sys.argv) > 2:
        raw = b''.join(b'\x00' + rgb[row * width * 3:(row + 1) * width * 3]
                       for row in range(height))
        def chunk(kind, payload):
            return struct.pack('!I', len(payload)) + kind + payload + \
                struct.pack('!I', zlib.crc32(kind + payload))
        header = struct.pack('!IIBBBBB', width, height, 8, 2, 0, 0, 0)
        png = (b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', header)
               + chunk(b'IDAT', zlib.compress(raw)) + chunk(b'IEND', b''))
        with open(sys.argv[2], 'wb') as handle:
            handle.write(png)
        print(f'Wrote {sys.argv[2]}')


if __name__ == '__main__':
    main()
'''
