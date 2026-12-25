# -*- coding: utf-8 -*-
"""Generate assets/app.ico (simple isometric cube on a navy tile) with Pillow."""
import os
from PIL import Image, ImageDraw

SIZE = 512
BG = (22, 42, 74, 255)
TOP = (236, 244, 255, 255)
LEFT = (150, 190, 240, 255)
RIGHT = (74, 128, 210, 255)
ACCENT = (240, 150, 60, 255)


def make(size=SIZE):
    im = Image.new('RGBA', (size, size), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    m = int(size * 0.045)
    d.rounded_rectangle([m, m, size - m, size - m], radius=int(size * 0.20), fill=BG)
    # isometric cube
    cx, cy = size * 0.5, size * 0.52
    r = size * 0.30
    top = (cx, cy - r)
    right = (cx + r * 0.866, cy - r * 0.5)
    left = (cx - r * 0.866, cy - r * 0.5)
    mid = (cx, cy)
    bl = (cx - r * 0.866, cy + r * 0.5)
    br = (cx + r * 0.866, cy + r * 0.5)
    bot = (cx, cy + r)
    d.polygon([top, right, mid, left], fill=TOP)
    d.polygon([left, mid, bot, bl], fill=LEFT)
    d.polygon([mid, right, br, bot], fill=RIGHT)
    # small orange nozzle dot on top face
    dr = size * 0.045
    d.ellipse([cx - dr, cy - r * 0.55 - dr, cx + dr, cy - r * 0.55 + dr], fill=ACCENT)
    return im


def main():
    out = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'assets', 'app.ico')
    os.makedirs(os.path.dirname(out), exist_ok=True)
    big = make()
    big.save(out, format='ICO', sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
    png = os.path.splitext(out)[0] + '.png'
    big.resize((256, 256), Image.LANCZOS).save(png)
    print('wrote', out, os.path.getsize(out), 'bytes')


if __name__ == '__main__':
    main()
