#!/usr/bin/env python3
"""
Convert ANY exam or scope document (PDF, DOCX, HWPX, HWP, IMG) into high-DPI PNG pages
for mandatory AI visual inspection, with optional student pen/scribble removal.

Usage:
  python prepare_visuals.py --input "exam.pdf" --outdir "./pages" --dpi 200 --clean-scribbles
  python prepare_visuals.py --input "exam.hwpx" --outdir "./pages" --use-com
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

import cv2
import fitz  # PyMuPDF
import numpy as np
from PIL import Image

COMMON_SOFFICE = [
    r"C:\Program Files\LibreOffice\program\soffice.exe",
    r"C:\Program Files (x86)\LibreOffice\program\soffice.exe",
]


def find_soffice() -> str | None:
    found = shutil.which("soffice") or shutil.which("libreoffice")
    if found:
        return found
    for p in COMMON_SOFFICE:
        if os.path.exists(p):
            return p
    return None


def clean_colored_scribbles(img_path: Path, out_path: Path) -> Path:
    """Suppress red/blue/green pen annotations on scanned student exam sheets while keeping black print crisp."""
    data = np.fromfile(str(img_path), dtype=np.uint8)
    bgr = cv2.imdecode(data, cv2.IMREAD_COLOR)
    if bgr is None:
        shutil.copy2(img_path, out_path)
        return out_path

    hsv = cv2.cvtColor(bgr, cv2.COLOR_BGR2HSV)
    # High saturation pixels are colored ink (red/blue/green/highlighter), not black/gray printed ink.
    sat = hsv[:, :, 1]
    val = hsv[:, :, 2]
    color_mask = (sat > 55) & (val > 45)

    # Dilate mask slightly to remove colored pen halo fringes
    kernel = np.ones((3, 3), np.uint8)
    mask_u8 = (color_mask.astype(np.uint8) * 255)
    mask_u8 = cv2.dilate(mask_u8, kernel, iterations=1)

    cleaned = bgr.copy()
    cleaned[mask_u8 > 0] = (255, 255, 255)

    # Gentle contrast boost on remaining grayscale text
    gray = cv2.cvtColor(cleaned, cv2.COLOR_BGR2GRAY)
    _, ext = os.path.splitext(str(out_path))
    ok, buf = cv2.imencode(ext or ".png", gray)
    if ok:
        buf.tofile(str(out_path))
    else:
        shutil.copy2(img_path, out_path)
    return out_path


def pdf_to_pngs(pdf_path: Path, outdir: Path, dpi: int, prefix: str = "page") -> list[dict]:
    doc = fitz.open(str(pdf_path))
    pages = []
    zoom = dpi / 72.0
    mat = fitz.Matrix(zoom, zoom)
    for idx, page in enumerate(doc, start=1):
        pix = page.get_pixmap(matrix=mat, alpha=False)
        out_file = outdir / f"{prefix}_{idx:03d}.png"
        pix.save(str(out_file))
        pages.append({
            "page": idx,
            "path": str(out_file.resolve()),
            "width_px": pix.width,
            "height_px": pix.height,
            "width_mm": round(page.rect.width * 25.4 / 72.0, 2),
            "height_mm": round(page.rect.height * 25.4 / 72.0, 2),
        })
    doc.close()
    return pages


def docx_to_pdf(docx_path: Path, tmp_dir: Path) -> Path | None:
    soffice = find_soffice()
    if not soffice:
        return None
    profile_uri = (tmp_dir / "lo_profile").resolve().as_uri()
    cmd = [
        soffice,
        f"-env:UserInstallation={profile_uri}",
        "--headless",
        "--convert-to",
        "pdf",
        "--outdir",
        str(tmp_dir),
        str(docx_path),
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=60)
    if proc.returncode != 0:
        return None
    candidate = tmp_dir / f"{docx_path.stem}.pdf"
    return candidate if candidate.exists() else None


def hwp_to_pdf_via_com(hwp_path: Path, pdf_out: Path, timeout_sec: int = 18) -> tuple[bool, str]:
    """Run pyhwpx in an isolated child process with a strict timeout so Hancom login popups never hang."""
    helper_code = (
        "import sys, pyhwpx\n"
        "src, dst = sys.argv[1], sys.argv[2]\n"
        "hwp = pyhwpx.Hwp(visible=False)\n"
        "try:\n"
        "    hwp.open(src)\n"
        "    hwp.save_as(dst, format='PDF')\n"
        "finally:\n"
        "    hwp.quit()\n"
    )
    try:
        proc = subprocess.run(
            [sys.executable, "-c", helper_code, str(hwp_path.resolve()), str(pdf_out.resolve())],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout_sec,
        )
        if proc.returncode == 0 and pdf_out.exists() and pdf_out.stat().st_size > 0:
            return True, "ok"
        return False, (proc.stderr or proc.stdout or "COM export failed").strip()[:300]
    except subprocess.TimeoutExpired:
        return False, f"Hancom COM timed out after {timeout_sec}s (likely waiting on login/security dialog)."
    except Exception as exc:
        return False, str(exc)


def extract_hwpx_preview(hwpx_path: Path, outdir: Path) -> list[dict]:
    """Fallback: extract embedded Preview/PrvImage.png from HWPX if COM rendering is unavailable."""
    pages = []
    try:
        with zipfile.ZipFile(hwpx_path, "r") as z:
            for name in z.namelist():
                if name.lower().endswith(".png") and "preview" in name.lower():
                    out_file = outdir / "page_001_preview.png"
                    out_file.write_bytes(z.read(name))
                    im = Image.open(out_file)
                    pages.append({
                        "page": 1,
                        "path": str(out_file.resolve()),
                        "width_px": im.width,
                        "height_px": im.height,
                        "note": "Embedded HWPX Preview/PrvImage.png (page 1 preview only; open in Hangul or export PDF for all pages).",
                    })
                    break
    except Exception:
        pass
    return pages


def main() -> int:
    parser = argparse.ArgumentParser(description="Render exam/scope documents to PNG pages for visual inspection")
    parser.add_argument("--input", required=True, help="Input file path (PDF, DOCX, HWPX, HWP, PNG/JPG)")
    parser.add_argument("--outdir", required=True, help="Output directory for rendered PNGs")
    parser.add_argument("--dpi", type=int, default=200, help="Render DPI (default: 200)")
    parser.add_argument("--clean-scribbles", action="store_true", help="Also generate pen-mark-cleaned PNGs")
    parser.add_argument("--use-com", action="store_true", help="Attempt Hancom COM PDF export for HWP/HWPX (with timeout guard)")
    parser.add_argument("--com-timeout", type=int, default=18, help="Timeout seconds for Hancom COM subprocess")
    args = parser.parse_args()

    src = Path(args.input).expanduser().resolve()
    if not src.exists():
        print(json.dumps({"error": f"Input file not found: {src}"}, ensure_ascii=False))
        return 1

    outdir = Path(args.outdir).expanduser().resolve()
    outdir.mkdir(parents=True, exist_ok=True)
    ext = src.suffix.lower()

    result = {
        "input": str(src),
        "extension": ext,
        "outdir": str(outdir),
        "method": "",
        "pages": [],
        "warnings": [],
    }

    with tempfile.TemporaryDirectory() as tmp:
        tmp_dir = Path(tmp)
        if ext == ".pdf":
            result["method"] = "pymupdf_direct"
            result["pages"] = pdf_to_pngs(src, outdir, args.dpi)
        elif ext in (".docx", ".doc", ".odt", ".rtf"):
            pdf_file = docx_to_pdf(src, tmp_dir)
            if pdf_file:
                result["method"] = "libreoffice_to_pymupdf"
                result["pages"] = pdf_to_pngs(pdf_file, outdir, args.dpi)
            else:
                result["warnings"].append("LibreOffice conversion failed or soffice.exe not found.")
        elif ext in (".hwpx", ".hwp"):
            com_ok = False
            if args.use_com:
                pdf_file = tmp_dir / f"{src.stem}.pdf"
                com_ok, msg = hwp_to_pdf_via_com(src, pdf_file, args.com_timeout)
                if com_ok:
                    result["method"] = "hancom_com_to_pymupdf"
                    result["pages"] = pdf_to_pngs(pdf_file, outdir, args.dpi)
                else:
                    result["warnings"].append(f"Hancom COM skipped/failed: {msg}")
            if not com_ok and ext == ".hwpx":
                result["method"] = "hwpx_embedded_preview_fallback"
                result["pages"] = extract_hwpx_preview(src, outdir)
                if not args.use_com:
                    result["warnings"].append(
                        "HWPX full-page rendering requires --use-com (when Hangul is logged in) or exporting PDF from Hangul."
                    )
            elif not com_ok and ext == ".hwp":
                result["warnings"].append(
                    "Legacy .hwp visual rendering requires Hancom COM (--use-com) or saving as PDF/HWPX in Hangul."
                )
        elif ext in (".png", ".jpg", ".jpeg", ".bmp", ".tif", ".tiff", ".webp"):
            result["method"] = "image_copy"
            im = Image.open(src)
            out_file = outdir / "page_001.png"
            im.convert("RGB").save(out_file)
            result["pages"].append({
                "page": 1,
                "path": str(out_file.resolve()),
                "width_px": im.width,
                "height_px": im.height,
            })
        else:
            result["warnings"].append(f"Unsupported visual file extension: {ext}")

    if args.clean_scribbles and result["pages"]:
        for p in result["pages"]:
            orig = Path(p["path"])
            clean_path = orig.with_name(f"{orig.stem}_clean.png")
            clean_colored_scribbles(orig, clean_path)
            p["clean_path"] = str(clean_path.resolve())

    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
