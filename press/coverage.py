def coverage(plates):
    length = len(plates[0])
    means = [100 * sum(plate) / (255 * length) for plate in plates]
    maximum = 100 * max(map(sum, zip(*plates))) / 255
    return {'means': means, 'maximum': maximum}
