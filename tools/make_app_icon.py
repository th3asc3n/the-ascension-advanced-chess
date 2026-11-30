"""Convert the approved original PNG into window PNG and multiresolution ICO.

Uses the existing pinned pygame-ce dependency; no additional image tool is needed.
Run from a source checkout with: python tools/make_app_icon.py
"""
import io
import os
from pathlib import Path
import struct

os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")
import pygame

ROOT = Path(__file__).resolve().parents[1]
SIZES = (16, 24, 32, 48, 64, 128, 256)


def generate():
    original = pygame.image.load(ROOT / "assets/icon/ivory-king-original.png")
    images = []
    for size in SIZES:
        scaled = pygame.transform.smoothscale(original, (size, size))
        stream = io.BytesIO()
        pygame.image.save(scaled, stream, "icon.png")
        images.append(stream.getvalue())
        if size == 256:
            (ROOT / "data/app_icon.png").write_bytes(images[-1])
    offset = 6 + 16 * len(SIZES)
    directory = bytearray(struct.pack("<HHH", 0, 1, len(SIZES)))
    for size, content in zip(SIZES, images):
        directory += struct.pack("<BBBBHHII", size % 256, size % 256, 0, 0,
                                 1, 32, len(content), offset)
        offset += len(content)
    (ROOT / "assets/icon/app_icon.ico").write_bytes(directory + b"".join(images))
    print("Generated Ivory King PNG and ICO at sizes:", *SIZES)


if __name__ == "__main__":
    generate()
