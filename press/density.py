"""Simplified proof-press ink response: transmittance per plate and channel.

``INK_TABLE[plate][channel][amount]`` is the fraction of that channel's light
that survives an ink film of ``amount`` (0–255) on that plate.
"""

INK_RESPONSE = ((.8, .14, .05), (.03, .76, .17), (.03, .08, .82), (.9, .9, .88))

INK_TABLE = tuple(tuple(tuple(1 - INK_RESPONSE[plate][channel] * (amount / 255)
                              for amount in range(256)) for channel in range(3))
                  for plate in range(4))
