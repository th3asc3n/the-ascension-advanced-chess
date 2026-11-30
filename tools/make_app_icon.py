"""Convert the approved original PNG into window PNG and multiresolution ICO.

Uses the existing pinned pygame-ce dependency; no additional image tool is needed.
Run from a source checkout with: python tools/make_app_icon.py
"""
import io
import os
from pathlib import Path
import struct
import subprocess
import sys
import tempfile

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


def generate_macos(destination):
    """Use Apple's iconutil to compile the approved artwork for Finder/Dock."""
    if sys.platform != "darwin":
        raise RuntimeError("Generate the ICNS on macOS with Apple's iconutil")
    destination = Path(destination).resolve()
    destination.parent.mkdir(parents=True, exist_ok=True)
    original = pygame.image.load(ROOT / "assets/icon/ivory-king-original.png")
    # Reuse the approved PNGs already stored in the Windows ICO at small sizes.
    ico = (ROOT / "assets/icon/app_icon.ico").read_bytes()
    frames = {}
    for index in range(struct.unpack_from("<H", ico, 4)[0]):
        width, height, _, _, _, _, length, offset = struct.unpack_from("<BBBBHHII", ico, 6 + 16 * index)
        frames[width or 256] = ico[offset:offset + length]
    with tempfile.TemporaryDirectory(prefix="ivory-king-icon-") as directory:
        iconset = Path(directory) / "Ivory King.iconset"
        iconset.mkdir()
        for size in (16, 32, 128, 256, 512):
            for scale in (1, 2):
                pixels = size * scale
                target = iconset / f"icon_{size}x{size}{'@2x' if scale == 2 else ''}.png"
                if pixels in frames:
                    target.write_bytes(frames[pixels])
                else:
                    pygame.image.save(pygame.transform.smoothscale(original, (pixels, pixels)), target)
        subprocess.run(["iconutil", "--convert", "icns", "--output", str(destination), str(iconset)], check=True)
        # Decode Apple's output and compare the 256px Finder representation with
        # the approved window PNG; this catches a missing/default bundle icon.
        decoded = Path(directory) / "decoded.iconset"
        subprocess.run(["iconutil", "--convert", "iconset", "--output", str(decoded), str(destination)], check=True)
        actual = pygame.image.load(decoded / "icon_256x256.png")
        expected = pygame.image.load(ROOT / "data/app_icon.png")
        assert pygame.image.tobytes(actual, "RGBA") == pygame.image.tobytes(expected, "RGBA")
    return destination


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "--macos":
        print(generate_macos(sys.argv[2]))
    elif len(sys.argv) == 1:
        generate()
    else:
        raise SystemExit("Usage: make_app_icon.py [--macos OUTPUT.icns]")
