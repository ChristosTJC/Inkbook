"""Turn labelled handwriting crops into an editable Unicode TrueType subset."""
import io
import unicodedata
from collections import deque

from .store import require


def main_components(mask, count):
    """Keep the pen strokes of a simple character, dropping nearby rulings or neighbour fragments."""
    import numpy as np
    seen = mask.copy()
    pieces = []
    h, w = seen.shape
    for y, x in zip(*np.nonzero(mask)):
        if not seen[y, x]:
            continue
        part, queue = [], deque([(y, x)])
        seen[y, x] = False
        while queue:
            py, px = queue.popleft()
            part.append((py, px))
            for ny in range(max(0, py-1), min(h, py+2)):
                for nx in range(max(0, px-1), min(w, px+2)):
                    if seen[ny, nx]:
                        seen[ny, nx] = False
                        queue.append((ny, nx))
        pieces.append(part)
    keep = np.zeros_like(mask)
    for points in sorted(pieces, key=len, reverse=True)[:count]:
        yy, xx = zip(*points)
        keep[yy, xx] = True
    return keep


def simplify(points, tolerance=.55):
    """Discard sub-pixel staircase steps, preserving pen corners and small counters."""
    import numpy as np
    if len(points) < 3:
        return points
    start, end = points[0], points[-1]
    direction = end - start
    squared = direction @ direction
    offsets = points - start
    if squared:
        offsets = offsets - np.clip(offsets @ direction / squared, 0, 1)[:, None] * direction
    distances = (offsets * offsets).sum(axis=1)
    at = int(distances.argmax())
    if distances[at] <= tolerance ** 2:
        return points[[0, -1]]
    return np.concatenate((simplify(points[:at + 1], tolerance)[:-1], simplify(points[at:], tolerance)))


def trace(char, image):
    import numpy as np
    from contourpy import contour_generator
    from fontTools.pens.ttGlyphPen import TTGlyphPen
    from PIL import Image, ImageOps

    require(isinstance(char, str) and len(char) == 1 and char.isprintable() and not char.isspace(),
            "每个选区应对应一个可见的字、字母或数字")
    require(min(image.size) >= 5, f"「{char}」选区过小")
    gray = ImageOps.grayscale(image)
    gray.thumbnail((144, 144), Image.Resampling.LANCZOS)
    values = np.asarray(gray, dtype=float)
    ink, paper = np.percentile(values, [2, 80])
    require(paper - ink > 24, f"「{char}」没有清楚的笔迹，请贴近字形重新框选")
    threshold = paper - .55 * (paper - ink)
    field = threshold - values
    if (char.isascii() and char.isalnum()) or char in "+=−-×":
        keep = main_components(field > 0, 2 if char in "ij=" else 1)
        field[(field > 0) & ~keep] = -255
    field = np.pad(field, 1, constant_values=-255)
    lines = contour_generator(z=field).lines(0)
    outlines = []
    for line in lines:
        x, y = line.T
        area = abs(np.sum(x[:-1] * y[1:] - x[1:] * y[:-1])) / 2
        if area < max(1.1, values.size * .00022):
            continue
        points = simplify(line)
        if len(points) >= 4:
            outlines.append(points[:-1])
    require(outlines, f"无法辨认「{char}」的轮廓")
    all_points = np.concatenate(outlines)
    left, top = all_points.min(axis=0)
    right, bottom = all_points.max(axis=0)
    wide = unicodedata.east_asian_width(char) in ("W", "F")
    height, baseline = (840, -25) if wide else (685, 0)
    if not wide and char.islower():
        height = 690 if char in "bdfhiklt" else 500
        if char in "gjpqy":
            height, baseline = 655, -155
    if char in "+=−-×÷":
        height = 285 if char == "=" else 76 if char in "-−" else 470
        baseline = 250 - height / 2
    width = 1000 if wide else 520 if char.isdecimal() else 0
    scale = min(height / max(1, bottom - top), (width - 54 if width else 870) / max(1, right - left))
    ink_width = (right - left) * scale
    width = width or round(ink_width + 70)
    bearing = round((width - ink_width) / 2)
    pen = TTGlyphPen(None)
    for ring in outlines:
        pts = [(round(bearing + (x - left) * scale), round(baseline + (bottom - y) * scale)) for x, y in ring]
        pen.moveTo(pts[0])
        for pt in pts[1:]:
            pen.lineTo(pt)
        pen.closePath()
    return pen.glyph(), (width, bearing)


def build(samples, previous=None):
    from fontTools.fontBuilder import FontBuilder
    from fontTools.pens.ttGlyphPen import TTGlyphPen
    from fontTools.ttLib import TTFont

    cmap, glyphs, metrics = {}, {".notdef": TTGlyphPen(None).glyph()}, {".notdef": (500, 0)}
    if previous:
        with TTFont(previous) as font:
            cmap.update(font.getBestCmap())
            for name in cmap.values():
                glyphs[name] = font["glyf"][name]
                metrics[name] = font["hmtx"][name]
    for char, (glyph, metric) in samples.items():
        name = f"uni{ord(char):04X}"
        cmap[ord(char)] = name
        glyphs[name], metrics[name] = glyph, metric

    builder = FontBuilder(1000, isTTF=True)
    builder.setupGlyphOrder([".notdef"] + [cmap[key] for key in sorted(cmap)])
    builder.setupCharacterMap(cmap)
    builder.setupGlyf(glyphs)
    builder.setupHorizontalMetrics(metrics)
    builder.setupHorizontalHeader(ascent=880, descent=-170)
    builder.setupNameTable({"familyName":"Inkbook Hand Samples", "styleName":"Regular",
                            "psName":"InkbookHandSamples-Regular", "fullName":"Inkbook Hand Samples"})
    builder.setupOS2(sTypoAscender=880, sTypoDescender=-170, usWinAscent=880, usWinDescent=170)
    builder.setupPost()
    # Identical crops from a retried save should resolve to the same content-addressed font.
    builder.font.recalcTimestamp = False
    builder.font["head"].created = builder.font["head"].modified = 3660681600
    out = io.BytesIO()
    builder.save(out)
    return out.getvalue(), "".join(map(chr, sorted(cmap)))
