# Data Schemas Reference (`school-exam-studio`)

All persistent files in the local `exam_vault/` follow these strict JSON/YAML schemas so Python scripts and the AI agent exchange deterministic, lossless data.

---

## 1. `config.json` (Skill Local Settings)
Stored at `<skill_dir>/config.json` (auto-created during first-run onboarding).

```json
{
  "schema_version": "1.0",
  "exam_vault_path": "D:\\ExamVault",
  "academy_name": "OO영어학원",
  "academy_footer_template": "{academy_name}  |  {school_name} {grade} {subject} 실전 대비",
  "default_school_level": "middle",
  "default_output_formats": ["hwpx", "docx"],
  "default_deliverables": ["exam_paper", "answer_key", "prediction_report", "school_report"],
  "visual_qa_enabled": true,
  "blind_qa_enabled": true,
  "libreoffice_path": "C:\\Program Files\\LibreOffice\\program\\soffice.exe"
}
```

---

## 2. `layout_profile.json` (Extracted Physical Layout & Typography Spec)
Produced by `scripts/extract_layout.py` and verified/refined by AI visual inspection of rendered PNG pages.
See `resources/sample_configs/default_layout_middle_b4.json` and `default_layout_high_b4.json` for complete fields:
- `page`: `paper_size` (`B4`|`A4`), `width_mm`, `height_mm`, `orientation`, `margins_mm` (`top`, `bottom`, `left`, `right`, `header`, `footer`)
- `columns`: `count` (usually 2), `gap_mm`, `separator_line`, `separator_width_mm`, `separator_color`, `first_page_header_spans_full_width`
- `typography`: Hangul/Latin font faces, sizes (`title_size_pt`, `question_stem_size_pt`, `passage_size_pt`, `choice_size_pt`, `box_text_size_pt`, `footnote_size_pt`, `footer_size_pt`), `line_spacing_percent`, `passage_line_spacing_percent`, `char_ratio_percent`, `char_spacing_percent`
- `spacing`: `question_gap_pt`, `stem_to_passage_pt`, `passage_to_choices_pt`, `choice_gap_pt`, `hanging_indent_pt`, `choice_indent_pt`, `box_padding_mm`
- `header_layout`: title format, meta bar, student info grid, notice text, double bottom rule
- `question_conventions`: number format, subjective prefix, points format, choice symbols, 1/2/5-column rules, box fills/titles, answer box lines
- `footer_layout`: page number format, top rule, **`academy_footer_template`** (ALWAYS rendered at the bottom of every page!)
- `visual_audit_notes`: Free-text list of exact visual quirks noticed by AI during PNG inspection (e.g., `"문항 번호 아래 짧은 밑줄 없음"`, `"공통지문 안내는 굵은 대괄호 [14~15]"`, `"서술형은 페이지 맨 뒤 6문항 몰아 배치"`).

---

## 3. `exam_analysis.json` (Per-Exam Dissected Items & Examiner Intent)
Stored at `<vault>/schools/<school>/<grade>/past_exams/<exam_id>/exam_analysis.json`.

```json
{
  "schema_version": "1.0",
  "exam_meta": {
    "exam_id": "2026_2학기_중간",
    "school_name": "화정중",
    "school_level": "middle",
    "grade": "중2",
    "year": 2026,
    "semester": "2학기",
    "exam_type": "중간고사",
    "exam_date": "2026-10-15",
    "subject": "영어",
    "total_questions": 28,
    "objective_count": 22,
    "subjective_count": 6,
    "total_points": 100.0,
    "objective_points": 70.0,
    "subjective_points": 30.0,
    "source_originals_provided": true,
    "input_files": ["raw/exam_scan.pdf"],
    "visual_pages_verified": 6
  },
  "items": [
    {
      "item_no": "1",
      "is_subjective": false,
      "points": 3.2,
      "group_id": null,
      "source_category": "textbook_dialogue",
      "source_ref": "Lesson 5 Listen & Speak 2",
      "major_type": "대화문",
      "sub_type": "빈칸_응답_추론",
      "cognitive_level": "understanding",
      "choice_language": "english",
      "stem_text": "다음 대화의 빈칸에 들어갈 말로 가장 적절한 것은?",
      "stem_template": "다음 대화의 빈칸에 들어갈 말로 가장 적절한 것은?",
      "grammar_targets": [],
      "vocab_targets": ["make sure", "recommend"],
      "distractor_types": ["context_mismatch", "pragmatic_awkwardness"],
      "modification_level": "low",
      "modification_rate_pct": 12.5,
      "modification_details": {
        "lexical_swaps": [{"orig": "suggest", "exam": "recommend"}],
        "syntactic_changes": [],
        "added_sentences": 0,
        "deleted_sentences": 0
      },
      "subjective_conditions": null,
      "examiner_intent": "교과서 의사소통 핵심 표현의 동의어 치환 대응 및 대화 맥락 파악 검증",
      "difficulty_est": "medium"
    }
  ],
  "examiner_observations": {
    "dominant_persona": "서술형_조건강화_및_어법개수_변별형",
    "recurring_traps": [
      "어법 개수 고르기(A~E 중 옳은 것의 개수)를 매 시험 2문항 이상 고배점 배치",
      "단원 핵심 문법(관계대명사 what vs 접속사 that)을 교과서 밖 예문으로 확장 출제"
    ],
    "subjective_rubric_habits": [
      "조건에 반드시 '필요시 어형 변화할 것' + 정확한 단어 수 명시"
    ],
    "visual_formatting_habits": [
      "밑줄 친 ⓐ~ⓔ는 소문자 원문자, 어법/어휘 객관식은 ①~⑤ 밑줄 사용"
    ]
  }
}
```

---

## 4. `examiner_dna.yaml` (Aggregated Multi-Exam School DNA Profile)
Automatically built by `scripts/aggregate_dna.py` from all `past_exams/*/exam_analysis.json` with **recency time-decay weights** (most recent exam gets highest weight to handle teacher rotation!).

Key sections:
- `school_meta`: school name, level (`middle`|`high`), grade, analyzed exam count, exam chronology with weights
- `structure_dna`: weighted avg question counts, objective/subjective ratio, point distribution by type, source distribution (`textbook_reading`, `textbook_dialogue`, `textbook_grammar`, `mock_exam`, `supplementary`, `handout`, `external`)
- `type_distribution_dna`: ranked `major_type` and `sub_type` percentages + typical question number positions
- `stem_phrasebook`: exact recurring Korean question stems used by this school's teachers
- `grammar_trap_dna`: ranked grammar points & error patterns most frequently tested
- `modification_dna`: average/max passage modification rate (when originals were provided), preferred paraphrase/syntax tricks
- `distractor_dna`: ranked distractor mechanisms
- `subjective_dna`: ranked writing/short-answer formats & condition clause templates
- `examiner_personas`: synthesized qualitative insights from all past exams (with recency priority)

---

## 5. `exam_paper.json` (Validated Input to HWPX & DOCX Renderers)
Produced after Stage 3 (Generation + Blind QA + `validate_exam.py`).

### Rich Inline Markup Supported by BOTH `render_docx.py` and `render_hwpx.py`
Use clean inline tags inside `stem`, `passage`, `box`, `choices`, and `conditions` so BOTH Word and Hangul render exact typographic styling:
- `**text**` → **Bold**
- `__text__` → <u>Underline</u> (e.g., `① __was taken__` or `__① was taken__`)
- `*text*` → *Italic*
- `^^text^^` → Superscript (e.g., `algorithm^^*^^`)
- `[blank]` or `________` → Exam blank underline
- `[[A]]` → Boxed/bracketed bold marker `(A)` / `[A]`

```json
{
  "schema_version": "1.0",
  "meta": {
    "school_name": "화정중학교",
    "school_level": "middle",
    "grade": "중2",
    "year": 2026,
    "semester": "2학기",
    "exam_type": "기말고사 대비 실전 모의고사 (1회)",
    "subject": "영어",
    "subject_code": "03",
    "duration_min": 45,
    "academy_name": "OO영어학원",
    "total_points": 100.0,
    "objective_count": 22,
    "subjective_count": 6,
    "scope_summary": "동아(윤) 6~7과 본문·대화문·핵심문법 + 학교 프린트"
  },
  "items": [
    {
      "item_no": 1,
      "display_no": "1",
      "is_subjective": false,
      "points": 3.5,
      "group_header": null,
      "stem": "다음 대화의 빈칸에 들어갈 말로 가장 적절한 것은?",
      "passage_type": "dialogue",
      "passage_box": true,
      "passage_lines": [
        "G: Excuse me. Could you tell me how to get to the science museum?",
        "B: Sure. Go straight two blocks and turn left. ________________________",
        "G: Thank you so much!"
      ],
      "footnotes": ["*block: 구획, 블록"],
      "sub_box": null,
      "table_data": null,
      "choices": [
        "It takes about ten minutes on foot.",
        "You can't miss it on your right.",
        "I went there with my family yesterday.",
        "Why don't we take the subway instead?",
        "The museum is closed on Mondays."
      ],
      "choice_columns": 1,
      "answer": "②",
      "answer_index": 2,
      "answer_box_lines": 0,
      "source_ref": "Lesson 6 Listen & Speak 1",
      "major_type": "대화문",
      "sub_type": "빈칸_응답_추론",
      "examiner_intent": "길 안내 대화의 핵심 표현과 자연스러운 후속 응답 파악",
      "explanation": "길을 안내한 뒤 건물을 쉽게 찾을 수 있다고 덧붙이는 'You can't miss it on your right.'가 가장 적절하다.",
      "wrong_choice_analysis": [
        "① 걸어서 10분 걸린다는 말은 방향 안내 직후 위치 확정 표현으로 다소 어색하거나 문맥상 ②가 교과서 핵심 응답임",
        "③ 과거 방문 경험으로 무관",
        "④ 지하철 제안으로 문맥 이탈",
        "⑤ 휴관일 언급으로 길 안내와 무관"
      ],
      "modification_note": "원문 'It'll be on your left.'를 'on your right'로 변형 및 선지 신규 구성",
      "writing_constraints": null
    },
    {
      "item_no": 23,
      "display_no": "[서술형 1]",
      "is_subjective": true,
      "points": 5.0,
      "group_header": null,
      "stem": "다음 우리말에 맞도록 <조건>에 따라 빈칸을 완성하시오.",
      "passage_type": "box_prompt",
      "passage_box": true,
      "passage_lines": [
        "그녀는 나에게 무엇이 나를 그렇게 행복하게 만들었는지 물었다.",
        "→ She asked me _________________________________________."
      ],
      "sub_box": {
        "title": "<조 건>",
        "lines": [
          "1. <보기>의 단어를 모두 한 번씩만 사용할 것 (필요시 어형 변화 가능)",
          "2. 간접의문문 어순을 사용하고 정확히 5단어로 작성할 것",
          "<보기> happy / make / me / so / what"
        ]
      },
      "choices": [],
      "answer": "what made me so happy",
      "answer_box_lines": 2,
      "source_ref": "Lesson 6 Grammar: 간접의문문 + 5형식 make",
      "major_type": "서술형",
      "sub_type": "조건_영작",
      "examiner_intent": "의문사가 주어인 간접의문문 어순 및 시제 일치(asked -> made) 평가",
      "explanation": "주절 동사 asked가 과거이므로 make를 made로 어형 변화하고, 의문사 what이 주어 역할을 하므로 'what made me so happy'(5단어)로 쓴다.",
      "writing_constraints": {
        "exact_word_count": 5,
        "min_word_count": null,
        "max_word_count": null,
        "word_bank": ["happy", "make", "me", "so", "what"],
        "allow_form_change": true,
        "use_all_word_bank": true
      }
    }
  ]
}
```
