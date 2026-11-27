def limit_ink(coverages, maximum):
    cyan, magenta, yellow, black = coverages
    if black >= maximum:
        return 0., 0., 0., maximum
    chromatic = cyan + magenta + yellow
    if chromatic + black <= maximum:
        return coverages
    scale = (maximum - black) / chromatic
    return cyan * scale, magenta * scale, yellow * scale, black
