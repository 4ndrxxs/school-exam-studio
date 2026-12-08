#!/usr/bin/env python3
"""
Environment checker & first-run config manager for school-exam-studio.

Usage:
  python setup_env.py check
  python setup_env.py init --vault "D:\\ExamVault" --academy "OO영어학원" --level middle
  python setup_env.py show
  python setup_env.py ensure-school --school "화정중" --grade "중2"
"""

from __future__ import annotations

import argparse
import importlib
import json
import os
import platform
import shutil
import sys
from pathlib import Path

SKILL_DIR = Path(__file__).resolve().parent.parent
CONFIG_PATH = SKILL_DIR / "config.json"

REQUIRED_MODULES = [
    ("docx", "python-docx"),
    ("hwpx", "python-hwpx"),
    ("fitz", "PyMuPDF"),
    ("pdfplumber", "pdfplumber"),
    ("lxml", "lxml"),
    ("yaml", "PyYAML"),
    ("PIL", "Pillow"),
    ("cv2", "opencv-python-headless"),
]

OPTIONAL_WINDOWS_MODULES = [
    ("pyhwpx", "pyhwpx"),
    ("win32com", "pywin32"),
]

COMMON_LIBREOFFICE_PATHS = [
    r"C:\Program Files\LibreOffice\program\soffice.exe",
    r"C:\Program Files (x86)\LibreOffice\program\soffice.exe",
]


def find_libreoffice() -> str | None:
    which = shutil.which("soffice") or shutil.which("libreoffice")
    if which:
        return which
    for p in COMMON_LIBREOFFICE_PATHS:
        if os.path.exists(p):
            return p
    return None


def find_korean_fonts() -> list[str]:
    font_dirs = []
    if platform.system() == "Windows":
        font_dirs.append(Path(os.environ.get("WINDIR", r"C:\Windows")) / "Fonts")
        local_app = os.environ.get("LOCALAPPDATA")
        if local_app:
            font_dirs.append(Path(local_app) / "Microsoft" / "Windows" / "Fonts")
    keywords = ("hanbatang", "handotum", "hancom", "batang", "gulim", "malgun", "hy", "hcr", "nanum", "times", "arial")
    found = set()
    for d in font_dirs:
        if d.exists():
            for f in d.iterdir():
                low = f.name.lower()
                if any(k in low for k in keywords):
                    found.add(f.name)
    return sorted(found)[:40]


def cmd_check() -> int:
    report = {
        "os": platform.platform(),
        "python": sys.version.split()[0],
        "skill_dir": str(SKILL_DIR),
        "config_exists": CONFIG_PATH.exists(),
        "config_path": str(CONFIG_PATH),
        "modules": {},
        "optional_modules": {},
        "libreoffice_path": find_libreoffice(),
        "sample_fonts_found": find_korean_fonts(),
        "missing_required": [],
    }
    for mod, pkg in REQUIRED_MODULES:
        try:
            importlib.import_module(mod)
            report["modules"][pkg] = "ok"
        except Exception:
            report["modules"][pkg] = "missing"
            report["missing_required"].append(pkg)

    for mod, pkg in OPTIONAL_WINDOWS_MODULES:
        try:
            importlib.import_module(mod)
            report["optional_modules"][pkg] = "ok"
        except Exception:
            report["optional_modules"][pkg] = "missing"

    if CONFIG_PATH.exists():
        try:
            report["config"] = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
        except Exception as exc:
            report["config_error"] = str(exc)

    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if not report["missing_required"] else 2


def cmd_init(args: argparse.Namespace) -> int:
    vault = Path(args.vault).expanduser().resolve()
    vault.mkdir(parents=True, exist_ok=True)
    (vault / "schools").mkdir(parents=True, exist_ok=True)

    existing = {}
    if CONFIG_PATH.exists():
        try:
            existing = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
        except Exception:
            existing = {}

    cfg = {
        "schema_version": "1.0",
        "exam_vault_path": str(vault),
        "academy_name": args.academy,
        "academy_footer_template": args.footer_template
        or "{academy_name}  |  {school_name} {grade} {subject} 실전 대비",
        "default_school_level": args.level or existing.get("default_school_level", "middle"),
        "default_output_formats": args.formats.split(",") if args.formats else ["hwpx", "docx"],
        "default_deliverables": ["exam_paper", "answer_key", "prediction_report", "school_report"],
        "visual_qa_enabled": True,
        "blind_qa_enabled": True,
        "libreoffice_path": find_libreoffice() or existing.get("libreoffice_path", ""),
    }
    CONFIG_PATH.write_text(json.dumps(cfg, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({"status": "initialized", "config_path": str(CONFIG_PATH), "config": cfg}, ensure_ascii=False, indent=2))
    return 0


def cmd_show() -> int:
    if not CONFIG_PATH.exists():
        print(json.dumps({"status": "not_configured", "config_path": str(CONFIG_PATH)}, ensure_ascii=False, indent=2))
        return 1
    print(CONFIG_PATH.read_text(encoding="utf-8"))
    return 0


def cmd_ensure_school(args: argparse.Namespace) -> int:
    if not CONFIG_PATH.exists():
        print(json.dumps({"error": "config.json not found. Run setup_env.py init first."}, ensure_ascii=False))
        return 1
    cfg = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
    vault = Path(cfg["exam_vault_path"])
    base = vault / "schools" / args.school / args.grade
    for sub in ("profile", "past_exams", "generated_exams", "scope_materials"):
        (base / sub).mkdir(parents=True, exist_ok=True)
    print(json.dumps({"status": "ready", "school_dir": str(base)}, ensure_ascii=False, indent=2))
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="school-exam-studio environment & config utility")
    sub = parser.add_subparsers(dest="cmd", required=True)

    sub.add_parser("check", help="Check Python packages, LibreOffice, fonts, and config")
    sub.add_parser("show", help="Display current config.json")

    p_init = sub.add_parser("init", help="Initialize or update config.json and Exam Vault")
    p_init.add_argument("--vault", required=True, help="Local directory path for school Exam Vault DB")
    p_init.add_argument("--academy", required=True, help="Academy name to display at bottom of generated exams")
    p_init.add_argument("--level", choices=["middle", "high"], default="middle", help="Default school level")
    p_init.add_argument("--formats", default="hwpx,docx", help="Comma-separated output formats (hwpx,docx)")
    p_init.add_argument("--footer-template", default="", help="Custom bottom footer template")

    p_school = sub.add_parser("ensure-school", help="Create folder tree for a school and grade")
    p_school.add_argument("--school", required=True, help="School name (e.g., 화정중, 화정고)")
    p_school.add_argument("--grade", required=True, help="Grade (e.g., 중2, 고1)")

    args = parser.parse_args()
    if args.cmd == "check":
        return cmd_check()
    if args.cmd == "show":
        return cmd_show()
    if args.cmd == "init":
        return cmd_init(args)
    if args.cmd == "ensure-school":
        return cmd_ensure_school(args)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
