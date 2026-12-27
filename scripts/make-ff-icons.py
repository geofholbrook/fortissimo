#!/usr/bin/env python3
"""Render the Bravura fortissimo ff mark for om-ff and FFBetaTester."""

from __future__ import annotations

import shutil
import subprocess
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[1]
LIBRARY_ICON = ROOT / "om-ff" / "resources" / "icons" / "ff.png"
APP_ICON = ROOT / "macos" / "FFBetaTester" / "FFBetaTester.icns"
FF_GLYPH = "\uE52F"
BETA = "\u03b2"
BRAVURA_CANDIDATES = (
    Path.home() / "Library/Fonts/Bravura.otf",
    Path("/Library/Fonts/Bravura.otf"),
)
BETA_CANDIDATES = (
    Path("/System/Library/Fonts/Supplemental/Times New Roman.ttf"),
    Path("/System/Library/Fonts/Supplemental/Arial Unicode.ttf"),
    Path("/Library/Fonts/Arial Unicode.ttf"),
)
ICONSET_SIZES = (16, 32, 128, 256, 512)


def main() -> int:
    bravura = first_existing(BRAVURA_CANDIDATES)
    if bravura is None:
        print("error: Bravura.otf was not found", file=sys.stderr)
        return 1
    LIBRARY_ICON.parent.mkdir(parents=True, exist_ok=True)
    render_library_icon(bravura, LIBRARY_ICON)
    beta_font = first_existing(BETA_CANDIDATES)
    if beta_font is None:
        print("error: a text font with Greek beta was not found", file=sys.stderr)
        return 1
    write_app_icon(bravura, beta_font, APP_ICON)
    print(f"wrote {LIBRARY_ICON}")
    print(f"wrote {APP_ICON}")
    return 0


def first_existing(paths: tuple[Path, ...]) -> Path | None:
    for path in paths:
        if path.is_file():
            return path
    return None


def render_library_icon(bravura: Path, destination: Path) -> None:
    image = Image.new("RGBA", (32, 32), (255, 255, 255, 0))
    draw_ff(image, bravura, fill=(0, 0, 0, 255), box=(1, 2, 31, 30))
    image.save(destination)


def write_app_icon(bravura: Path, beta_font: Path, destination: Path) -> None:
    master = render_app_master(bravura, beta_font, 1024)
    iconset = destination.with_suffix(".iconset")
    if iconset.exists():
        shutil.rmtree(iconset)
    iconset.mkdir(parents=True)
    for size in ICONSET_SIZES:
        master.resize((size, size), Image.Resampling.LANCZOS).save(
            iconset / f"icon_{size}x{size}.png"
        )
        master.resize((size * 2, size * 2), Image.Resampling.LANCZOS).save(
            iconset / f"icon_{size}x{size}@2x.png"
        )
    subprocess.run(
        ["iconutil", "-c", "icns", "-o", str(destination), str(iconset)],
        check=True,
    )
    shutil.rmtree(iconset)


def render_app_master(bravura: Path, beta_font: Path, size: int) -> Image.Image:
    image = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(image)
    margin = size // 16
    draw.rounded_rectangle(
        (margin, margin, size - margin - 1, size - margin - 1),
        radius=size // 6,
        fill=(248, 246, 240, 255),
    )
    ff_box = draw_ff(image, bravura, fill=(20, 20, 20, 255), box=(70, 140, 680, 770))
    draw_beta(
        image,
        beta_font,
        fill=(20, 20, 20, 255),
        anchor=ff_box,
        size=340,
        gap=-18,
        drop=36,
    )
    return image


def draw_ff(
    image: Image.Image,
    bravura: Path,
    fill: tuple[int, int, int, int],
    box: tuple[int, int, int, int],
) -> tuple[int, int, int, int]:
    left, top, right, bottom = box
    width = right - left
    height = bottom - top
    font_size = max(width, height)
    font = ImageFont.truetype(str(bravura), font_size)
    overlay = Image.new("RGBA", image.size, (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)
    bbox = draw.textbbox((0, 0), FF_GLYPH, font=font)
    glyph_w = bbox[2] - bbox[0]
    glyph_h = bbox[3] - bbox[1]
    scale = min(width / glyph_w, height / glyph_h)
    font = ImageFont.truetype(str(bravura), max(int(font_size * scale), 1))
    bbox = draw.textbbox((0, 0), FF_GLYPH, font=font)
    glyph_w = bbox[2] - bbox[0]
    glyph_h = bbox[3] - bbox[1]
    x = left + (width - glyph_w) / 2 - bbox[0]
    y = top + (height - glyph_h) / 2 - bbox[1]
    draw.text((x, y), FF_GLYPH, font=font, fill=fill)
    image.alpha_composite(overlay)
    return (
        int(x + bbox[0]),
        int(y + bbox[1]),
        int(x + bbox[2]),
        int(y + bbox[3]),
    )


def draw_beta(
    image: Image.Image,
    beta_font: Path,
    fill: tuple[int, int, int, int],
    anchor: tuple[int, int, int, int],
    size: int,
    gap: int,
    drop: int,
) -> None:
    font = ImageFont.truetype(str(beta_font), size)
    overlay = Image.new("RGBA", image.size, (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)
    bbox = draw.textbbox((0, 0), BETA, font=font)
    beta_h = bbox[3] - bbox[1]
    left = anchor[2] + gap
    top = anchor[3] + drop - beta_h
    draw.text((left - bbox[0], top - bbox[1]), BETA, font=font, fill=fill)
    image.alpha_composite(overlay)


if __name__ == "__main__":
    raise SystemExit(main())
