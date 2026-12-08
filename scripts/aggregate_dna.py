#!/usr/bin/env python3
"""
Aggregate multiple past exam analyses into a recency-weighted School Examiner DNA profile (YAML)
and structured data for the School Comprehensive Analysis Report.

Usage:
  python aggregate_dna.py --school-dir "D:\\ExamVault\\schools\\화정중\\중2"
"""

from __future__ import annotations

import argparse
import json
import re
from collections import Counter, defaultdict
from pathlib import Path

import yaml

RECENCY_WEIGHTS = [1.0, 0.78, 0.60, 0.45, 0.35]


def exam_sort_key(meta: dict, folder_name: str) -> tuple:
    year = int(meta.get("year") or 0)
    sem_str = str(meta.get("semester", ""))
    sem = 2 if "2" in sem_str else (1 if "1" in sem_str else 0)
    etype = str(meta.get("exam_type", ""))
    term = 2 if "기말" in etype else (1 if "중간" in etype else 0)
    date_str = str(meta.get("exam_date", ""))
    return (year, sem, term, date_str, folder_name)


def parse_item_num(item_no: str) -> int | None:
    m = re.search(r"\d+", str(item_no))
    return int(m.group(0)) if m else None


def weighted_pct_table(counter: dict[str, float], top_n: int = 20) -> list[dict]:
    total = sum(counter.values())
    if total <= 0:
        return []
    ranked = sorted(counter.items(), key=lambda kv: kv[1], reverse=True)[:top_n]
    return [
        {"name": k, "weighted_score": round(v, 3), "share_pct": round((v / total) * 100.0, 1)}
        for k, v in ranked
    ]


def aggregate(school_dir: Path) -> dict:
    past_root = school_dir / "past_exams"
    analysis_files = sorted(past_root.glob("*/exam_analysis.json"))
    if not analysis_files:
        raise FileNotFoundError(f"No exam_analysis.json found under {past_root}")

    records = []
    for f in analysis_files:
        data = json.loads(f.read_text(encoding="utf-8"))
        records.append((f.parent.name, data))

    # Sort newest -> oldest so index 0 gets highest recency weight
    records.sort(key=lambda pair: exam_sort_key(pair[1].get("exam_meta", {}), pair[0]), reverse=True)

    chronology = []
    w_sum = 0.0
    w_total_q = 0.0
    w_obj_q = 0.0
    w_subj_q = 0.0
    w_obj_pts = 0.0
    w_subj_pts = 0.0

    source_w = defaultdict(float)
    major_w = defaultdict(float)
    sub_w = defaultdict(float)
    cog_w = defaultdict(float)
    choice_lang_w = defaultdict(float)
    grammar_w = defaultdict(float)
    distractor_w = defaultdict(float)
    stem_counter = Counter()
    subj_sub_w = defaultdict(float)
    subj_cond_counter = Counter()
    points_by_major = defaultdict(list)
    positions_by_major = defaultdict(list)
    mod_rates = []
    lexical_swap_examples = []
    personas = []

    latest_meta = records[0][1].get("exam_meta", {})

    for idx, (folder, data) in enumerate(records):
        w = RECENCY_WEIGHTS[idx] if idx < len(RECENCY_WEIGHTS) else 0.30
        meta = data.get("exam_meta", {})
        items = data.get("items", [])

        chronology.append({
            "exam_id": meta.get("exam_id", folder),
            "year": meta.get("year"),
            "semester": meta.get("semester"),
            "exam_type": meta.get("exam_type"),
            "recency_weight": w,
            "total_questions": meta.get("total_questions", len(items)),
            "objective_count": meta.get("objective_count"),
            "subjective_count": meta.get("subjective_count"),
            "source_originals_provided": bool(meta.get("source_originals_provided", False)),
        })

        w_sum += w
        obj_items = [it for it in items if not it.get("is_subjective")]
        subj_items = [it for it in items if it.get("is_subjective")]
        w_total_q += w * len(items)
        w_obj_q += w * len(obj_items)
        w_subj_q += w * len(subj_items)
        w_obj_pts += w * sum(float(it.get("points") or 0) for it in obj_items)
        w_subj_pts += w * sum(float(it.get("points") or 0) for it in subj_items)

        obs = data.get("examiner_observations", {})
        if obs:
            personas.append({
                "exam_id": meta.get("exam_id", folder),
                "weight": w,
                **obs,
            })

        for it in items:
            src_cat = it.get("source_category") or "unknown"
            maj = it.get("major_type") or "기타"
            sub = it.get("sub_type") or "기타"
            cog = it.get("cognitive_level") or "understanding"
            clang = it.get("choice_language") or "none"

            source_w[src_cat] += w
            major_w[maj] += w
            sub_w[f"{maj}::{sub}"] += w
            cog_w[cog] += w
            if not it.get("is_subjective"):
                choice_lang_w[clang] += w

            pts = it.get("points")
            if pts is not None:
                points_by_major[maj].append(float(pts))
            num = parse_item_num(it.get("item_no", ""))
            if num is not None and not it.get("is_subjective"):
                positions_by_major[maj].append(num)

            stem_tpl = (it.get("stem_template") or it.get("stem_text") or "").strip()
            if stem_tpl:
                stem_counter[stem_tpl] += 1

            for g in it.get("grammar_targets") or []:
                grammar_w[g] += w
            for d in it.get("distractor_types") or []:
                distractor_w[d] += w

            if it.get("is_subjective"):
                subj_sub_w[sub] += w
                for c in (it.get("subjective_conditions") or []):
                    if isinstance(c, str) and c.strip():
                        subj_cond_counter[c.strip()] += 1

            if meta.get("source_originals_provided") and it.get("modification_rate_pct") is not None:
                mod_rates.append(float(it["modification_rate_pct"]))
                md = it.get("modification_details") or {}
                for sw in (md.get("lexical_swaps") or [])[:3]:
                    lexical_swap_examples.append({"exam_id": meta.get("exam_id", folder), **sw})

    avg_points_by_major = {
        k: round(sum(v) / len(v), 2) for k, v in points_by_major.items() if v
    }
    pos_ranges_by_major = {
        k: {"min_no": min(v), "max_no": max(v), "median_no": sorted(v)[len(v) // 2]}
        for k, v in positions_by_major.items() if v
    }

    dna = {
        "schema_version": "1.0",
        "school_meta": {
            "school_name": latest_meta.get("school_name", school_dir.parent.name),
            "school_level": latest_meta.get("school_level", "middle"),
            "grade": latest_meta.get("grade", school_dir.name),
            "subject": latest_meta.get("subject", "영어"),
            "analyzed_exam_count": len(records),
            "chronology": chronology,
        },
        "structure_dna": {
            "weighted_avg_total_questions": round(w_total_q / w_sum, 1),
            "weighted_avg_objective_count": round(w_obj_q / w_sum, 1),
            "weighted_avg_subjective_count": round(w_subj_q / w_sum, 1),
            "weighted_avg_objective_points": round(w_obj_pts / w_sum, 1),
            "weighted_avg_subjective_points": round(w_subj_pts / w_sum, 1),
            "avg_points_by_major_type": avg_points_by_major,
            "typical_position_by_major_type": pos_ranges_by_major,
            "source_distribution": weighted_pct_table(source_w, 15),
        },
        "type_distribution_dna": {
            "major_types": weighted_pct_table(major_w, 15),
            "sub_types": weighted_pct_table(sub_w, 25),
            "cognitive_levels": weighted_pct_table(cog_w, 10),
            "objective_choice_languages": weighted_pct_table(choice_lang_w, 5),
        },
        "stem_phrasebook": [
            {"stem": s, "count": c} for s, c in stem_counter.most_common(25)
        ],
        "grammar_trap_dna": weighted_pct_table(grammar_w, 20),
        "distractor_dna": weighted_pct_table(distractor_w, 15),
        "modification_dna": {
            "source_diff_sample_count": len(mod_rates),
            "avg_modification_rate_pct": round(sum(mod_rates) / len(mod_rates), 2) if mod_rates else None,
            "max_modification_rate_pct": round(max(mod_rates), 2) if mod_rates else None,
            "sample_lexical_swaps": lexical_swap_examples[:20],
        },
        "subjective_dna": {
            "sub_types": weighted_pct_table(subj_sub_w, 15),
            "recurring_conditions": [
                {"condition": c, "count": cnt} for c, cnt in subj_cond_counter.most_common(15)
            ],
        },
        "examiner_personas": personas,
    }
    return dna


def main() -> int:
    parser = argparse.ArgumentParser(description="Aggregate past exams into school Examiner DNA YAML")
    parser.add_argument("--school-dir", required=True, help="Path to <vault>/schools/<school>/<grade>")
    args = parser.parse_args()

    school_dir = Path(args.school_dir).expanduser().resolve()
    dna = aggregate(school_dir)

    profile_dir = school_dir / "profile"
    profile_dir.mkdir(parents=True, exist_ok=True)
    yaml_out = profile_dir / "examiner_dna.yaml"
    json_out = profile_dir / "examiner_dna.json"

    yaml_out.write_text(yaml.safe_dump(dna, allow_unicode=True, sort_keys=False), encoding="utf-8")
    json_out.write_text(json.dumps(dna, ensure_ascii=False, indent=2), encoding="utf-8")

    print(json.dumps({
        "status": "ok",
        "analyzed_exam_count": dna["school_meta"]["analyzed_exam_count"],
        "yaml_out": str(yaml_out),
        "json_out": str(json_out),
        "top_major_types": dna["type_distribution_dna"]["major_types"][:5],
        "top_grammar_traps": dna["grammar_trap_dna"][:5],
    }, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
