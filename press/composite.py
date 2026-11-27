from .density import transmittance


def composite(plates, paper):
    output = bytearray(len(plates[0]) * 3)
    for index, amounts in enumerate(zip(*plates)):
        for channel, base in enumerate(paper):
            value = base
            for plate, amount in enumerate(amounts):
                value *= transmittance(plate, channel, amount)
            output[index * 3 + channel] = round(value)
    return output
