from dataclasses import dataclass

LIMIT = 512

@dataclass(frozen=True)
class Raster:
    width: int
    height: int
    rgba: bytes

    def __post_init__(self):
        if not (type(self.width) is int and type(self.height) is int
                and 1 <= self.width <= LIMIT and 1 <= self.height <= LIMIT):
            raise ValueError(f'Use an image up to {LIMIT} × {LIMIT} pixels.')
        if len(self.rgba) != self.width * self.height * 4:
            raise ValueError('Pixel payload length does not match image dimensions.')
