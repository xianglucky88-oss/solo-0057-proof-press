def flatten_to_white(rgba):
    opacity = rgba[3] / 255
    return tuple(1 - opacity + opacity * value / 255 for value in rgba[:3])
