from .density import INK_TABLE


def composite(plates, paper):
    output = bytearray(len(plates[0]) * 3)
    cyan, magenta, yellow, black = plates
    for index in range(len(cyan)):
        for channel, base in enumerate(paper):
            value = (base * INK_TABLE[0][channel][cyan[index]]
                     * INK_TABLE[1][channel][magenta[index]]
                     * INK_TABLE[2][channel][yellow[index]]
                     * INK_TABLE[3][channel][black[index]])
            output[index * 3 + channel] = round(value)
    return output
