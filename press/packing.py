"""Pack bleed frames into the printable area of a sheet."""


def pack(frames, width, height):
    """Return (x, y, rotated) per frame, or None when nothing fits.

    Frames are (width, height, rotatable) in whole millimetres. Frames may
    share edges but their interiors never overlap. The search considers
    every bottom-left-stable arrangement, so it finds one whenever a
    feasible packing exists.
    """
    options = []
    for frame_width, frame_height, rotatable in frames:
        choices = {(frame_width, frame_height, False)}
        if rotatable:
            choices.add((frame_height, frame_width, True))
        choices = [choice for choice in choices if choice[0] <= width and choice[1] <= height]
        if not choices:
            return None
        options.append(choices)
    if sum(frame_width * frame_height for frame_width, frame_height, _ in frames) > width * height:
        return None
    placements = [None] * len(frames)
    placed = []
    seen = set()

    def overlaps(x, y, w, h):
        return any(x < px + pw and px < x + w and y < py + ph and py < y + h
                   for px, py, pw, ph in placed)

    def search(remaining):
        if not remaining:
            return True
        state = frozenset((index, placement)
                          for index, placement in enumerate(placements) if placement is not None)
        if state in seen:
            return False
        seen.add(state)
        xs = {0} | {px + pw for px, py, pw, ph in placed}
        ys = {0} | {py + ph for px, py, pw, ph in placed}
        spots = sorted((y, x) for y in ys for x in xs)
        tried = set()
        for index in list(remaining):
            if tuple(options[index]) in tried:
                continue
            tried.add(tuple(options[index]))
            for w, h, rotated in options[index]:
                for y, x in spots:
                    if x + w > width or y + h > height or overlaps(x, y, w, h):
                        continue
                    placements[index] = (x, y, rotated)
                    placed.append((x, y, w, h))
                    remaining.discard(index)
                    if search(remaining):
                        return True
                    remaining.add(index)
                    placed.pop()
                    placements[index] = None
        return False

    if search(set(range(len(frames)))):
        return placements
    return None
