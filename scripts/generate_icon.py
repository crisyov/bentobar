"""Generate multi-resolution assets/icon.ico for NusaMusic Notch."""

from __future__ import annotations

from pathlib import Path
from PIL import Image, ImageDraw


def build_icon(out_path: Path) -> None:
    size = 512
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)

    # Dark rounded pill/square background matching tray icon
    pad = 24
    radius = 128
    draw.rounded_rectangle(
        [pad, pad, size - pad, size - pad],
        radius=radius,
        fill=(11, 11, 16, 255),
        outline=(255, 255, 255, 52),
        width=12,
    )

    # Emerald eighth-note pair (#5CE1A6)
    note_color = (92, 225, 166, 255)
    # Left & right note heads
    draw.ellipse([136, 304, 232, 384], fill=note_color)
    draw.ellipse([276, 274, 372, 354], fill=note_color)

    # Stems
    stem_w = 28
    draw.rounded_rectangle([206, 152, 206 + stem_w, 344], radius=12, fill=note_color)
    draw.rounded_rectangle([346, 122, 346 + stem_w, 314], radius=12, fill=note_color)

    # Top angled beam connecting stems
    draw.polygon(
        [(206, 152), (374, 122), (374, 174), (206, 204)],
        fill=note_color,
    )

    out_path.parent.mkdir(parents=True, exist_ok=True)
    img.save(
        out_path,
        format="ICO",
        sizes=[(16, 16), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)],
    )
    print(f"Generated {out_path} ({out_path.stat().st_size} bytes)")


if __name__ == "__main__":
    root = Path(__file__).resolve().parent.parent
    build_icon(root / "assets" / "icon.ico")
