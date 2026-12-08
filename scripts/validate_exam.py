#!/usr/bin/env python3
"""
Deterministic QA validator for exam_paper.json before rendering to HWPX/DOCX.
Catches every numeric/structural error LLMs frequently make:
  - Total score mismatch, missing points
  - Skipped/duplicate question numbers
  - Missing/duplicate choices or answer symbol mismatch
  - Missing underline/circled markers (①~⑤, ⓐ~ⓔ) referenced by the stem
  - Exact word count & word bank violations in subjective writing questions
  - Missing academy name for bottom footer

Usage:
  python validate_exam.py --exam exam_paper.json --out qa_deterministic.json
"""

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path

CHOICE_SYMBOLS = ["①", "②", "③", "④", "⑤"]
LETTER_CIRCLES = ["ⓐ", "ⓑ", "ⓒ", "ⓓ", "ⓔ"]
WORD_RE = re.compile(r"[A-Za-z]+(?:['-][A-Za-z]+)*|\d+")


def count_english_words(text: str) -> list[str]:
    cleaned = re.sub(r"__|\*\*|\^\^", "", text or "")
    return WORD_RE.findall(cleaned)


def simple_stem(word: str) -> str:
    w = word.lower().strip(".,!?;:\"'()[]")
    # Handle common English irregular verb/noun families & suffixes for loose allow_form_change matching
    irregular = {
        "went": "go", "gone": "go", "made": "make", "took": "take", "taken": "take",
        "gave": "give", "given": "give", "saw": "see", "seen": "see", "came": "come",
        "wrote": "write", "written": "write", "spoke": "speak", "spoken": "speak",
        "broke": "break", "broken": "break", "knew": "know", "known": "know",
        "found": "find", "told": "tell", "felt": "feel", "kept": "keep",
        "left": "leave", "brought": "bring", "thought": "think", "bought": "buy",
        "caught": "catch", "taught": "teach", "built": "build", "sent": "send",
        "spent": "spend", "became": "become", "began": "begin", "begun": "begin",
        "chose": "choose", "chosen": "choose", "ran": "run", "ate": "eat", "eaten": "eat",
        "was": "be", "were": "be", "been": "be", "am": "be", "is": "be", "are": "be",
        "had": "have", "has": "have", "did": "do", "does": "do", "done": "do",
        "better": "good", "best": "good", "worse": "bad", "worst": "bad",
        "children": "child", "people": "person", "men": "man", "women": "woman",
        "him": "he", "his": "he", "her": "she", "hers": "she", "them": "they", "their": "they",
        "me": "i", "my": "i", "us": "we", "our": "we",
    }
    if w in irregular:
        return irregular[w]
    for suf in ("ies", "ied", "ing", "ed", "es", "s", "er", "est", "ly"):
        if len(w) > len(suf) + 2 and w.endswith(suf):
            base = w[: -len(suf)]
            if suf in ("ies", "ied"):
                return base + "y"
            return base
    return w


def validate_exam(data: dict) -> dict:
    errors: list[dict] = []
    warnings: list[dict] = []

    meta = data.get("meta") or {}
    items = data.get("items") or []

    # 1. Academy name check (mandatory for bottom footer)
    if not (meta.get("academy_name") or "").strip():
        errors.append({"code": "MISSING_ACADEMY_NAME", "item": "meta", "msg": "meta.academy_name is empty; bottom footer requires academy name."})

    if not items:
        errors.append({"code": "NO_ITEMS", "item": "items", "msg": "Exam has zero items."})
        return {"passed": False, "error_count": len(errors), "warning_count": len(warnings), "errors": errors, "warnings": warnings}

    # 2. Score summation & item numbering
    seen_nos = set()
    sum_points = 0.0
    obj_count = 0
    subj_count = 0

    for idx, it in enumerate(items, start=1):
        ino = it.get("item_no")
        disp = str(it.get("display_no") or ino or idx)
        if ino in seen_nos:
            errors.append({"code": "DUPLICATE_ITEM_NO", "item": disp, "msg": f"Duplicate item_no: {ino}"})
        seen_nos.add(ino)

        pts = it.get("points")
        if pts is None or float(pts) <= 0:
            errors.append({"code": "INVALID_POINTS", "item": disp, "msg": f"Invalid or missing points: {pts}"})
        else:
            sum_points += float(pts)

        stem = (it.get("stem") or "").strip()
        if not stem:
            errors.append({"code": "EMPTY_STEM", "item": disp, "msg": "Question stem is empty."})

        passage_joined = "\n".join(it.get("passage_lines") or [])
        sub_box = it.get("sub_box") or {}
        sub_box_joined = "\n".join(sub_box.get("lines") or [])
        full_body = f"{stem}\n{passage_joined}\n{sub_box_joined}"

        is_subj = bool(it.get("is_subjective"))
        if is_subj:
            subj_count += 1
            ans = (it.get("answer") or "").strip()
            if not ans:
                errors.append({"code": "MISSING_ANSWER", "item": disp, "msg": "Subjective item has empty model answer."})
            wc = it.get("writing_constraints")
            if isinstance(wc, dict) and ans:
                ans_words = count_english_words(ans)
                n_words = len(ans_words)
                exact_wc = wc.get("exact_word_count")
                min_wc = wc.get("min_word_count")
                max_wc = wc.get("max_word_count")
                if exact_wc is not None and n_words != int(exact_wc):
                    errors.append({
                        "code": "WORD_COUNT_MISMATCH",
                        "item": disp,
                        "msg": f"Model answer has {n_words} words ({ans_words}), but condition requires exactly {exact_wc} words.",
                    })
                if min_wc is not None and n_words < int(min_wc):
                    errors.append({
                        "code": "WORD_COUNT_TOO_SHORT",
                        "item": disp,
                        "msg": f"Model answer has {n_words} words, fewer than min_word_count={min_wc}.",
                    })
                if max_wc is not None and n_words > int(max_wc):
                    errors.append({
                        "code": "WORD_COUNT_TOO_LONG",
                        "item": disp,
                        "msg": f"Model answer has {n_words} words, exceeding max_word_count={max_wc}.",
                    })

                bank = wc.get("word_bank") or []
                if bank and wc.get("use_all_word_bank", True):
                    allow_chg = bool(wc.get("allow_form_change", True))
                    ans_low = [w.lower() for w in ans_words]
                    ans_stems = [simple_stem(w) for w in ans_words]
                    missing = []
                    for bw in bank:
                        # Support multi-word phrase entries in word bank
                        sub_tokens = count_english_words(str(bw))
                        for tok in sub_tokens:
                            tl = tok.lower()
                            if tl in ans_low:
                                continue
                            if allow_chg:
                                st = simple_stem(tl)
                                if any(a_st == st or a_w.startswith(st[: max(3, len(st) - 1)]) for a_st, a_w in zip(ans_stems, ans_low)):
                                    continue
                            missing.append(tok)
                    if missing:
                        errors.append({
                            "code": "WORD_BANK_MISSING",
                            "item": disp,
                            "msg": f"Model answer '{ans}' appears to miss word_bank token(s): {missing}",
                        })
        else:
            obj_count += 1
            choices = it.get("choices") or []
            if len(choices) != 5:
                errors.append({"code": "INVALID_CHOICE_COUNT", "item": disp, "msg": f"Expected 5 choices, got {len(choices)}."})
            norm_choices = [re.sub(r"\s+", " ", str(c)).strip().lower() for c in choices]
            if len(set(norm_choices)) != len(norm_choices):
                errors.append({"code": "DUPLICATE_CHOICES", "item": disp, "msg": f"Duplicate choices detected: {choices}"})
            if any(not c for c in norm_choices):
                errors.append({"code": "EMPTY_CHOICE", "item": disp, "msg": "One or more choices are empty."})

            ans_idx = it.get("answer_index")
            ans_str = str(it.get("answer") or "").strip()
            if ans_idx is None or not (1 <= int(ans_idx) <= len(choices)):
                errors.append({"code": "INVALID_ANSWER_INDEX", "item": disp, "msg": f"Invalid answer_index: {ans_idx}"})
            elif len(choices) == 5 and ans_str and CHOICE_SYMBOLS[int(ans_idx) - 1] not in ans_str:
                errors.append({
                    "code": "ANSWER_SYMBOL_MISMATCH",
                    "item": disp,
                    "msg": f"answer='{ans_str}' does not match answer_index={ans_idx} ({CHOICE_SYMBOLS[int(ans_idx)-1]}).",
                })

            # Marker completeness checks when stem references ①~⑤ or ⓐ~ⓔ inside passage
            if any(k in stem for k in ("밑줄 친 ①~⑤", "①~⑤ 중", "①∼⑤")):
                missing_m = [m for m in CHOICE_SYMBOLS if m not in passage_joined and m not in sub_box_joined]
                if missing_m:
                    errors.append({
                        "code": "MISSING_PASSAGE_MARKERS",
                        "item": disp,
                        "msg": f"Stem references ①~⑤ in passage, but missing marker(s): {missing_m}",
                    })
            if any(k in stem for k in ("ⓐ~ⓔ", "ⓐ∼ⓔ", "밑줄 친 ⓐ")):
                missing_l = [m for m in LETTER_CIRCLES if m not in full_body]
                if missing_l:
                    errors.append({
                        "code": "MISSING_LETTER_MARKERS",
                        "item": disp,
                        "msg": f"Stem references ⓐ~ⓔ, but missing marker(s): {missing_l}",
                    })

        if not (it.get("explanation") or "").strip():
            warnings.append({"code": "MISSING_EXPLANATION", "item": disp, "msg": "Missing teacher explanation."})
        if not (it.get("examiner_intent") or "").strip():
            warnings.append({"code": "MISSING_INTENT", "item": disp, "msg": "Missing examiner_intent note."})

    expected_total = float(meta.get("total_points") or 100.0)
    if abs(sum_points - expected_total) > 0.05:
        errors.append({
            "code": "TOTAL_POINTS_MISMATCH",
            "item": "meta",
            "msg": f"Sum of item points is {round(sum_points, 2)}, but meta.total_points is {expected_total}.",
        })

    if meta.get("objective_count") is not None and int(meta["objective_count"]) != obj_count:
        warnings.append({
            "code": "OBJ_COUNT_META_MISMATCH",
            "item": "meta",
            "msg": f"meta.objective_count={meta['objective_count']} vs actual {obj_count}.",
        })
    if meta.get("subjective_count") is not None and int(meta["subjective_count"]) != subj_count:
        warnings.append({
            "code": "SUBJ_COUNT_META_MISMATCH",
            "item": "meta",
            "msg": f"meta.subjective_count={meta['subjective_count']} vs actual {subj_count}.",
        })

    # Check choice answer distribution balance (warn if one option > 45% of objective items)
    if obj_count >= 10:
        counts = {i: 0 for i in range(1, 6)}
        for it in items:
            if not it.get("is_subjective") and it.get("answer_index") in counts:
                counts[int(it["answer_index"])] += 1
        for k, v in counts.items():
            if v / obj_count > 0.45:
                warnings.append({
                    "code": "SKEWED_ANSWER_DISTRIBUTION",
                    "item": "meta",
                    "msg": f"Choice {CHOICE_SYMBOLS[k-1]} is the answer {v}/{obj_count} times ({round(v/obj_count*100,1)}%). Consider balancing.",
                })

    return {
        "passed": len(errors) == 0,
        "summary": {
            "total_items": len(items),
            "objective_count": obj_count,
            "subjective_count": subj_count,
            "sum_points": round(sum_points, 2),
            "expected_total_points": expected_total,
            "academy_name": meta.get("academy_name", ""),
        },
        "error_count": len(errors),
        "warning_count": len(warnings),
        "errors": errors,
        "warnings": warnings,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Deterministic QA validator for exam_paper.json")
    parser.add_argument("--exam", required=True, help="Path to exam_paper.json")
    parser.add_argument("--out", help="Optional output JSON report path")
    args = parser.parse_args()

    data = json.loads(Path(args.exam).expanduser().resolve().read_text(encoding="utf-8"))
    report = validate_exam(data)

    if args.out:
        out_p = Path(args.out).expanduser().resolve()
        out_p.parent.mkdir(parents=True, exist_ok=True)
        out_p.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")

    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if report["passed"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
