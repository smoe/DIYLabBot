"""Offline occupancy measurements from two reference images and a fixed camera."""
from io import BytesIO
import math
import re

from manual_tasks import digest

SITES = ('holder', 'rack', 'control')


def grayscale(raw):
    """Support camera files via Pillow, plus lossless binary PGM without dependencies."""
    header = re.match(rb'P5\s+([0-9]+)\s+([0-9]+)\s+255(?:\r\n|\s)', raw)
    if header:
        width, height = map(int, header.groups())
        pixels = raw[header.end():]
        if width <= 0 or height <= 0 or len(pixels) != width * height:
            raise ValueError('Invalid 8-bit PGM size')
    else:
        try:
            from PIL import Image, ImageOps
        except ImportError as exc:
            raise ValueError('Use binary 8-bit PGM or install Pillow for PNG/JPEG') from exc
        with Image.open(BytesIO(raw), formats=('JPEG', 'PNG')) as image:
            if getattr(image, 'n_frames', 1) != 1 or 'A' in image.getbands() or 'transparency' in image.info:
                raise ValueError('A single opaque camera frame is required')
            frame = ImageOps.exif_transpose(image).convert('L')
            width, height = frame.size
            pixels = frame.tobytes()
    return width, height, pixels


def read_regions(data, settings):
    width, height, pixels = grayscale(data)
    boxes = []
    crops = {}
    for site in SITES:
        rect = settings[site]
        if not isinstance(rect, list) or len(rect) != 4 or any(type(v) is not int for v in rect):
            raise ValueError(f'Pixel rectangle [x, y, width, height] required for {site}')
        x, y, w, h = rect
        if min(x, y) < 0 or min(w, h) <= 0 or x + w > width or y + h > height:
            raise ValueError('Region outside frame: ' + site)
        if any(x < b and y < d and x + w > a and y + h > c for a, b, c, d in boxes):
            raise ValueError('Observation regions must be disjoint')
        boxes.append((x, x+w, y, y+h))
        crops[site] = b''.join(pixels[i*width+x:i*width+x+w] for i in range(y, y+h))
    return (width, height), crops, digest(pixels)


def rms(a, b):
    return math.sqrt(sum((i-j)**2 for i, j in zip(a, b, strict=True)) / len(a))


def observe(settings, at_holder, at_rack, frame):
    """Reject ambiguous reference classes and return an explicit unknown observation."""
    limit = settings['max_rms_gray']
    if type(limit) not in (float, int) or not 0 < limit < 255:
        raise ValueError('Measured image deviation limit required in gray levels')
    size, initial, initial_id = read_regions(at_holder, settings)
    other_size, final, final_id = read_regions(at_rack, settings)
    frame_size, actual, frame_id = read_regions(frame, settings)
    if other_size != size or frame_size != size:
        raise ValueError('Frame dimensions changed')
    if frame_id in (initial_id, final_id):
        raise ValueError('A calibration frame cannot be used as an observation')
    distances = {}
    for site in SITES:
        separation = rms(initial[site], final[site])
        if site == 'control':
            if separation > limit:
                raise ValueError('Control patch moved during calibration')
        elif separation <= 2 * limit:
            raise ValueError('Overlapping optical references: ' + site)
        distances[site] = dict(reference_separation=separation,
                               at_holder=rms(actual[site], initial[site]),
                               at_rack=rms(actual[site], final[site]))
    stable = max(distances['control'][key] for key in ('at_holder', 'at_rack')) <= limit
    states = {}
    for site in ('holder', 'rack'):
        states[site] = 'unknown'
        if stable:
            for target in ('holder', 'rack'):
                if distances[site]['at_' + target] <= limit:
                    states[site] = 'occupied' if site == target else 'empty'
    return dict(occupancy=states, stable_control=stable, rms_gray=distances,
                frame_sha256=digest(frame), pixels_sha256=frame_id)
