def extract_black(cmy, generation):
    black = min(cmy) * generation
    return tuple(value - black for value in cmy) + (black,)
