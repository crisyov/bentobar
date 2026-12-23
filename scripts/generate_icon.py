"""Build multi-resolution Sakura Edition icons and dark-theme logo variant."""

from __future__ import annotations

from pathlib import Path
from PIL import Image, ImageDraw

ICON_SIZES = [
    (16, 16),
    (20, 20),
    (24, 24),
    (32, 32),
    (40, 40),
    (48, 48),
    (64, 64),
    (128, 128),
    (256, 256),
]

WARM_IVORY = (255, 240, 222)


def build_ico(src_png: Path, out_ico: Path) -> None:
    """Create a multi-size Windows ICO from a square RGBA PNG without distortion."""
    img = Image.open(src_png).convert("RGBA")
    w, h = img.size
    if w != h:
        side = max(w, h)
        canvas = Image.new("RGBA", (side, side), (0, 0, 0, 0))
        canvas.paste(img, ((side - w) // 2, (side - h) // 2))
        img = canvas

    # Prepare explicit high-quality LANCZOS frames for every required Windows size
    base = img.resize((256, 256), Image.Resampling.LANCZOS)
    out_ico.parent.mkdir(parents=True, exist_ok=True)
    base.save(out_ico, format="ICO", sizes=ICON_SIZES)
    print(f"Generated {out_ico} ({out_ico.stat().st_size} bytes, {len(ICON_SIZES)} sizes)")


def build_dark_logo(src_logo: Path, out_logo: Path) -> None:
    """Create a Warm Ivory wordmark variant of Logo.png while keeping the pink emblem untouched."""
    img = Image.open(src_logo).convert("RGBA")
    pixels = img.load()
    w, h = img.size
    # Emblem occupies the left rounded-square icon (~x < 610 at 2172px width)
    emblem_cutoff = int(round(w * 0.281))

    replaced = 0
    for y in range(h):
        for x in range(emblem_cutoff, w):
            r, g, b, a = pixels[x, y]
            if a > 0 and r < 95 and g < 85 and b < 125:
                pixels[x, y] = (WARM_IVORY[0], WARM_IVORY[1], WARM_IVORY[2], a)
                replaced += 1

    out_logo.parent.mkdir(parents=True, exist_ok=True)
    img.save(out_logo, format="PNG")
    print(f"Generated {out_logo} ({out_logo.stat().st_size} bytes, {replaced} wordmark px recolored)")


def main() -> None:
    root = Path(__file__).resolve().parent.parent
    brand_dir = root / "assets" / "branding"
    src_icon = brand_dir / "Icon.png"
    src_logo = brand_dir / "Logo.png"

    if not src_icon.exists():
        raise FileNotFoundError(f"Missing branding icon: {src_icon}")

    build_ico(src_icon, brand_dir / "BentoBar.ico")
    build_ico(src_icon, root / "assets" / "icon.ico")

    if src_logo.exists():
        build_dark_logo(src_logo, brand_dir / "Logo_dark.png")

    # Generate tiny crisp checkmark icons for QCheckBox indicators
    cb_check = Image.new("RGBA", (32, 32), (0, 0, 0, 0))
    d = ImageDraw.Draw(cb_check)
    d.line([(6, 17), (13, 24), (26, 9)], fill=(25, 5, 55, 255), width=4, joint="curve")
    cb_check.save(brand_dir / "check_dark.png")
    cb_light = Image.new("RGBA", (32, 32), (0, 0, 0, 0))
    dl = ImageDraw.Draw(cb_light)
    dl.line([(6, 17), (13, 24), (26, 9)], fill=(255, 255, 255, 255), width=4, joint="curve")
    cb_light.save(brand_dir / "check_light.png")
    print("Generated check_dark.png & check_light.png")


if __name__ == "__main__":
    main()
