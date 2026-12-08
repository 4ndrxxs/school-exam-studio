#!/usr/bin/env python3
"""
Passage-to-Original Diff Engine for Korean English Naesin exam analysis.
Computes deterministic modification rate (%), exact lexical swaps, insertions, deletions,
and sentence-level shifts so the AI never hallucinates passage edits.

Usage:
  python diff_passages.py --pairs pairs.json --out diff_report.json
  python diff_passages.py --orig orig.txt --exam exam.txt --out diff_report.json
"""

from __future__ import annotations

import argparse
import difflib
import json
import re
from pathlib import Path

TOKEN_RE = re.compile(r"[A-Za-z]+(?:'[A-Za-z]+)?|\d+|[^\w\s]")
SENT_SPLIT_RE = re.compile(r"(?<=[.!?])\s+")


def normalize_text(text: str) -> str:
    # Strip exam markers like ①~⑤, (A)~(E), [A]~[C], __underline__, **bold**, blank lines
    cleaned = re.sub(r"[①②③④⑤ⓐⓑⓒⓓⓔ]", " ", text)
    cleaned = re.sub(r"__|\*\*|\^\^", "", cleaned)
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    return cleaned


def tokenize_words(text: str) -> list[str]:
    return [t for t in TOKEN_RE.findall(normalize_text(text)) if re.match(r"[A-Za-z0-9]", t)]


def split_sentences(text: str) -> list[str]:
    norm = normalize_text(text)
    if not norm:
        return []
    return [s.strip() for s in SENT_SPLIT_RE.split(norm) if s.strip()]


def analyze_pair(orig_text: str, exam_text: str, item_no: str = "") -> dict:
    orig_words = tokenize_words(orig_text)
    exam_words = tokenize_words(exam_text)
    orig_low = [w.lower() for w in orig_words]
    exam_low = [w.lower() for w in exam_words]

    sm = difflib.SequenceMatcher(None, orig_low, exam_low, autojunk=False)
    similarity = sm.ratio()
    mod_rate_pct = round((1.0 - similarity) * 100.0, 2)

    lexical_swaps = []
    insertions = []
    deletions = []

    for tag, i1, i2, j1, j2 in sm.get_opcodes():
        if tag == "equal":
            continue
        o_seg = " ".join(orig_words[i1:i2])
        e_seg = " ".join(exam_words[j1:j2])
        if tag == "replace":
            lexical_swaps.append({"orig": o_seg, "exam": e_seg, "orig_span": [i1, i2], "exam_span": [j1, j2]})
        elif tag == "insert":
            insertions.append({"exam_added": e_seg, "exam_span": [j1, j2]})
        elif tag == "delete":
            deletions.append({"orig_removed": o_seg, "orig_span": [i1, i2]})

    orig_sents = split_sentences(orig_text)
    exam_sents = split_sentences(exam_text)
    sent_alignment = []
    matched_exam = set()
    for oi, osent in enumerate(orig_sents):
        best_j, best_r = -1, 0.0
        for ej, esent in enumerate(exam_sents):
            r = difflib.SequenceMatcher(None, osent.lower(), esent.lower()).ratio()
            if r > best_r:
                best_r, best_j = r, ej
        if best_r >= 0.45 and best_j != -1:
            matched_exam.add(best_j)
            status = "unchanged" if best_r >= 0.96 else "modified"
            sent_alignment.append({
                "orig_idx": oi + 1,
                "exam_idx": best_j + 1,
                "similarity": round(best_r, 3),
                "status": status,
                "orig_sentence": osent,
                "exam_sentence": exam_sents[best_j],
            })
        else:
            sent_alignment.append({
                "orig_idx": oi + 1,
                "exam_idx": None,
                "similarity": round(best_r, 3),
                "status": "deleted_or_heavily_rewritten",
                "orig_sentence": osent,
                "exam_sentence": None,
            })

    added_sentences = [
        {"exam_idx": ej + 1, "exam_sentence": esent}
        for ej, esent in enumerate(exam_sents)
        if ej not in matched_exam
    ]

    if mod_rate_pct < 3.0:
        mod_level = "none"
    elif mod_rate_pct < 15.0:
        mod_level = "low"
    elif mod_rate_pct < 35.0:
        mod_level = "medium"
    else:
        mod_level = "high"

    return {
        "item_no": item_no,
        "orig_word_count": len(orig_words),
        "exam_word_count": len(exam_words),
        "word_count_delta": len(exam_words) - len(orig_words),
        "similarity_ratio": round(similarity, 4),
        "modification_rate_pct": mod_rate_pct,
        "modification_level": mod_level,
        "lexical_swaps": lexical_swaps,
        "insertions": insertions,
        "deletions": deletions,
        "orig_sentence_count": len(orig_sents),
        "exam_sentence_count": len(exam_sents),
        "added_sentences": added_sentences,
        "sentence_alignment": sent_alignment,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Diff exam passages against original source texts")
    parser.add_argument("--pairs", help="JSON file of [{item_no, original, exam}, ...]")
    parser.add_argument("--orig", help="Single original passage text file")
    parser.add_argument("--exam", help="Single exam passage text file")
    parser.add_argument("--out", required=True, help="Output JSON report path")
    args = parser.parse_args()

    results = []
    if args.pairs:
        pairs = json.loads(Path(args.pairs).read_text(encoding="utf-8"))
        for p in pairs:
            results.append(analyze_pair(p.get("original", ""), p.get("exam", ""), str(p.get("item_no", ""))))
    elif args.orig and args.exam:
        orig_txt = Path(args.orig).read_text(encoding="utf-8")
        exam_txt = Path(args.exam).read_text(encoding="utf-8")
        results.append(analyze_pair(orig_txt, exam_txt, "single"))
    else:
        print(json.dumps({"error": "Provide either --pairs or both --orig and --exam"}, ensure_ascii=False))
        return 1

    avg_mod = round(sum(r["modification_rate_pct"] for r in results) / max(1, len(results)), 2)
    payload = {
        "pair_count": len(results),
        "avg_modification_rate_pct": avg_mod,
        "max_modification_rate_pct": max((r["modification_rate_pct"] for r in results), default=0.0),
        "results": results,
    }
    out = Path(args.out).expanduser().resolve()
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({
        "status": "ok",
        "pair_count": payload["pair_count"],
        "avg_modification_rate_pct": avg_mod,
        "out": str(out),
    }, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
