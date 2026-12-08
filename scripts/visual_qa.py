#!/usr/bin/env python3
"""
Visual QA renderer & side-by-side comparison sheet generator.
Renders generated DOCX (via LibreOffice -> PDF -> PNG) and optionally HWPX (via guarded Hancom COM),
and optionally stitches side-by-side comparison PNGs against original school exam pages so the AI
can visually verify EVERY page with `read_file`.

Usage:
  python visual_qa.py --generated exam.docx --outdir ./qa_imgs --original-dir ./orig_pages
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

from PIL import Image, ImageDraw

SCRIPT_DIR = Path(__file__).resolve().parent


def stitch_side_by_side(orig_img: Path, gen_img: Path, out_img: Path) -> dict:
    im1 = Image.open(orig_img).convert("RGB")
    im2 = Image.open(gen_img).convert("RGB")

    # Normalize height to match the smaller of 1800px or max height
    target_h = min(1800, max(im1.height, im2.height))
    w1 = int(round(im1.width * target_h / im1.height))
    w2 = int(round(im2.width * target_h / im2.height))
    im1_r = im1.resize((w1, target_h), Image.Resampling.LANCZOS)
    im2_r = im2.resize((w2, target_h), Image.Resampling.LANCZOS)

    banner_h = 44
    gap = 20
    canvas = Image.new("RGB", (w1 + w2 + gap, target_h + banner_h), (240, 242, 245))
    draw = ImageDraw.Draw(canvas)
    draw.rectangle([(0, 0), (w1, banner_h)], fill=(35, 55, 85))
    draw.rectangle([(w1 + gap, 0), (w1 + gap + w2, banner_h)], fill=(25, 95, 65))
    draw.text((16, 14), f"ORIGINAL SCHOOL EXAM ({orig_img.name})", fill=(255, 255, 255))
    draw.text((w1 + gap + 16, 14), f"GENERATED EXAM ({gen_img.name})", fill=(255, 255, 255))

    canvas.paste(im1_r, (0, banner_h))
    canvas.paste(im2_r, (w1 + gap, banner_h))
    canvas.save(out_img)
    return {"path": str(out_img.resolve()), "width": canvas.width, "height": canvas.height}


def main() -> int:
    parser = argparse.ArgumentParser(description="Render generated exam to PNGs & create side-by-side comparison sheets")
    parser.add_argument("--generated", required=True, help="Generated .docx or .hwpx file")
    parser.add_argument("--outdir", required=True, help="Directory for QA rendered PNGs")
    parser.add_argument("--original-dir", help="Optional folder of original exam page PNGs (page_001.png ...)")
    parser.add_argument("--dpi", type=int, default=180)
    parser.add_argument("--use-com", action="store_true", help="Attempt Hancom COM rendering if generated file is HWPX")
    args = parser.parse_args()

    outdir = Path(args.outdir).expanduser().resolve()
    gen_pages_dir = outdir / "generated_pages"
    gen_pages_dir.mkdir(parents=True, exist_ok=True)

    cmd = [
        sys.executable,
        str(SCRIPT_DIR / "prepare_visuals.py"),
        "--input",
        str(Path(args.generated).expanduser().resolve()),
        "--outdir",
        str(gen_pages_dir),
        "--dpi",
        str(args.dpi),
    ]
    if args.use_com:
        cmd.append("--use-com")

    proc = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if proc.returncode != 0:
        print(json.dumps({"error": "prepare_visuals failed", "stderr": proc.stderr, "stdout": proc.stdout}, ensure_ascii=False))
        return 1

    vis_info = json.loads(proc.stdout)
    comparisons = []

    if args.original_dir and vis_info.get("pages"):
        orig_dir = Path(args.original_dir).expanduser().resolve()
        orig_imgs = sorted(p for p in orig_dir.glob("page_*.png") if "_clean" not in p.stem)
        comp_dir = outdir / "side_by_side"
        comp_dir.mkdir(parents=True, exist_ok=True)
        for idx, gp in enumerate(vis_info["pages"]):
            if idx < len(orig_imgs):
                out_c = comp_dir / f"compare_{idx+1:03d}.png"
                comparisons.append(stitch_side_by_side(orig_imgs[idx], Path(gp["path"]), out_c))

    result = {
        "status": "ok",
        "generated_file": args.generated,
        "render_method": vis_info.get("method"),
        "page_count": len(vis_info.get("pages") or []),
        "generated_pages": vis_info.get("pages") or [],
        "side_by_side_comparisons": comparisons,
        "warnings": vis_info.get("warnings") or [],
    }
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
