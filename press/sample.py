"""Built-in sample delivery order for the workbench.

The cards reuse the standard color chart so the app is useful without any
upload. Their ink limits, orientations and protected regions differ enough to
exercise both feasible and cleaning-driven plans.
"""

import base64

from .chart import chart


def _raster_entry(raster):
    return {'width': raster.width, 'height': raster.height,
            'pixels': base64.b64encode(raster.rgba).decode('ascii')}


# Contact points sit inside colored patches so the rollers visibly pick up ink.
CONTACTS = [[40, 40], [150, 40], [260, 110], [40, 110]]
REGIONS = [[14, 14, 120, 90], [120, 14, 230, 90],
           [230, 90, 346, 162], [14, 90, 120, 162]]


def sample_batch_document():
    raster = chart()
    artwork = _raster_entry(raster)
    return {
        'contacts': CONTACTS,
        'clean_gaps': [0, 1],
        'cards': [
            {
                'name': '封面卡 A',
                'raster': artwork,
                'settings': {'paper': 'white', 'black': 75, 'ink': 260,
                             'cell': 5, 'offsets': [[0, 0]] * 4},
                'orientations': ['normal', 'reversed'],
                'clean_before_gaps': [],
                'regions': REGIONS,
                'tolerance': 3,
            },
            {
                'name': '信息卡 B',
                'raster': artwork,
                'settings': {'paper': 'warm', 'black': 50, 'ink': 300,
                             'cell': 6,
                             'offsets': [[2, 1], [-1, 0], [0, -1], [1, 2]]},
                'orientations': ['normal'],
                'clean_before_gaps': [0],
                'regions': REGIONS,
                'tolerance': 3,
            },
            {
                'name': '封底卡 C',
                'raster': artwork,
                'settings': {'paper': 'gray', 'black': 90, 'ink': 220,
                             'cell': 4,
                             'offsets': [[-1, -1], [1, 1], [0, 2], [-2, 0]]},
                'orientations': ['normal', 'reversed'],
                'clean_before_gaps': [1],
                'regions': REGIONS,
                'tolerance': 3,
            },
        ],
    }
