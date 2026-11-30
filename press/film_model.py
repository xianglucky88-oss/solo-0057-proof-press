from .density import INK_RESPONSE

PLATES = ('W', 'C', 'M', 'Y', 'K')
COLOR_PLATES = ('C', 'M', 'Y', 'K')


def build_luts(levels):
    """Per color-plate lookup table of used byte amounts -> RGB transmittance.

    Zero ink is always available and transmits fully, so every table carries 0.
    """
    luts = []
    for plate, name in enumerate(COLOR_PLATES):
        table = {0: (1.0, 1.0, 1.0)}
        for amount in sorted(set(levels[name])):
            table[amount] = tuple(
                1 - INK_RESPONSE[plate][channel] * (amount / 255)
                for channel in range(3))
        luts.append(table)
    return luts


def render_pixel(amounts, base, white, luts):
    """Recompose one landed pixel.

    First interpolate the substrate toward the white solid by the white ink
    fraction, then multiply the four color-ink transmittances, then round with
    the same rule as the paper proof.
    """
    fraction = amounts[0] / 255
    red = base[0] + (white[0] - base[0]) * fraction
    green = base[1] + (white[1] - base[1]) * fraction
    blue = base[2] + (white[2] - base[2]) * fraction
    for plate in range(4):
        trans = luts[plate][amounts[plate + 1]]
        red *= trans[0]
        green *= trans[1]
        blue *= trans[2]
    return round(red), round(green), round(blue)


def render_film(planes, base, white, luts):
    """Recompose a whole registered film onto one substrate."""
    length = len(planes[0])
    output = bytearray(length * 3)
    white_plane, cyan, magenta, yellow, black = planes
    lut_c, lut_m, lut_y, lut_k = luts
    br, bg, bb = base
    wr, wg, wb = white
    for index in range(length):
        fraction = white_plane[index] / 255
        red = br + (wr - br) * fraction
        green = bg + (wg - bg) * fraction
        blue = bb + (wb - bb) * fraction
        trans = lut_c[cyan[index]]
        red *= trans[0]
        green *= trans[1]
        blue *= trans[2]
        trans = lut_m[magenta[index]]
        red *= trans[0]
        green *= trans[1]
        blue *= trans[2]
        trans = lut_y[yellow[index]]
        red *= trans[0]
        green *= trans[1]
        blue *= trans[2]
        trans = lut_k[black[index]]
        red *= trans[0]
        green *= trans[1]
        blue *= trans[2]
        output[index * 3] = round(red)
        output[index * 3 + 1] = round(green)
        output[index * 3 + 2] = round(blue)
    return output
