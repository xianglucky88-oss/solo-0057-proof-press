INK_RESPONSE = ((.8, .14, .05), (.03, .76, .17), (.03, .08, .82), (.9, .9, .88))


def transmittance(plate, channel, amount):
    return 1 - INK_RESPONSE[plate][channel] * (amount / 255)
