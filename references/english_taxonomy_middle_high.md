# Korean Middle-School (Priority #1) & High-School English Naesin Taxonomy

Use this standardized taxonomy during **Mode 1 (Exam Forensics)** and **Mode 2 (Prediction & Generation)** so `examiner_dna.yaml` aggregates cleanly across multiple exams.

---

## 1. Source Categories (`source_category`)
- `textbook_dialogue` — 교과서 대화문 (Listen & Speak / Talk & Play / 의사소통 기능) **[Middle School Core]**
- `textbook_grammar` — 교과서 핵심 문법 (Language Focus / Grammar in Use / 단원 목표 문법 2개) **[Middle School Core]**
- `textbook_vocab` — 교과서 어휘/숙어/영영풀이 (Word Power / Words & Expressions)
- `textbook_reading` — 교과서 본문 (Main Reading / After You Read / Read More)
- `textbook_writing` — 교과서 쓰기 활동 (Think & Write / Project)
- `school_handout` — 학교 자체 프린트 / 학습지 / 수행평가 연계 자료
- `mock_exam` — 전국연합학력평가 / 모의고사 지문 **[High School Core]**
- `supplementary` — 학교 부교재 (올림포스, 수능특강, 리딩파워 등) **[High School Core]**
- `external_passage` — 시험범위 외 외부지문 / 미공개 추가 지문

---

## 2. Middle School English Naesin Taxonomy (중등 영어 — 최우선)

Korean middle school English exams (중1~중3) follow a distinctive structure where **Dialogues (25–35%), Target Grammar & Error-Count Killers (20–25%), Vocabulary/Definitions (10–15%), Textbook Reading (25–35%), and Guided Writing/Subjective (20–35% of total points)** dominate.

### A. 대화문 (`major_type: "대화문"`)
| `sub_type` | Description & Examiner Intent |
| :--- | :--- |
| `빈칸_응답_추론` | Fill in a blank turn in an A-B dialogue testing core communicative expressions (제안, 거절, 길 안내, 감정 표현, 허락, 충고, 동의 등) |
| `대화_순서_배열` | Reorder 3–5 scrambled dialogue turns (A)-(B)-(C)-(D) |
| `흐름상_어색한_대화` | Identify the dialogue exchange (①~⑤) that is pragmatically awkward or mismatched |
| `대화_문장_삽입` | Insert a given utterance into the right slot ①~⑤ of a dialogue |
| `대화_내용_일치불일치` | Check factual comprehension of a longer dialogue (한글/영어 선지 or "대답할 수 없는 질문은?") |
| `표현_바꿔쓰기_유의표현` | Choose an utterance with the same/different communicative intent (e.g., *Why don't we...?* ↔ *How about -ing?*) |

### B. 어휘 · 영영풀이 (`major_type: "어휘"`)
| `sub_type` | Description & Examiner Intent |
| :--- | :--- |
| `영영풀이_매칭` | Match English-English definitions to textbook vocabulary (or find the wrong definition pair!) |
| `다의어_용법` | Identify a word with the same/different contextual meaning across two sentences (e.g., *save, mean, run, light, right, fair, spring*) |
| `문맥상_어휘_추론` | Choose the contextually appropriate/inappropriate word (①~⑤ or (A)(B)(C) selection) |
| `공통_단어_및_숙어` | Find a single word/preposition fitting two blanks simultaneously, or textbook idiom application |
| `품사_파생어_변형` | Noun/verb/adjective/adverb derivation tested in sentence context |

### C. 문법 · 어법 (`major_type: "어법"`) — **Middle School Grade-Separator!**
| `sub_type` | Description & Examiner Intent |
| :--- | :--- |
| `어법_개수_고르기` | **[중등 최고 킬러]** Present 5–6 sentences (ⓐ~ⓔ or A~E) and ask "어법상 옳은(또는 틀린) 문장의 개수는?" (1개~5개) |
| `단원_목표문법_용법구분` | Distinguish usages of a single grammatical marker (e.g., `to부정사` 명사/형용사/부사적 용법, `that` 관계대명사/접속사/지시대명사, `what` 의문사/관계대명사, `현재분사` vs `동명사`, `현재완료` 4가지 용법, `if` 조건/명사절, `as`/`since` 의미 구분) |
| `밑줄_어법_오류` | Find the grammatically incorrect (or correct) underlined segment ①~⑤ inside a passage |
| `어법_짝짓기_ABC` | Select grammatically accurate word forms across (A), (B), (C) in a passage |
| `문장_전환_동일의미` | Identify which rewritten sentence matches the original meaning & grammar (수동태, 간접의문문, 분사구문, `so~that`↔`too~to`/`enough to`, `It~that` 가주어/강조, 비교급 최상급 전환) |

### D. 독해 (`major_type: "독해"`)
| `sub_type` | Description & Examiner Intent |
| :--- | :--- |
| `세부내용_일치불일치` | Content match/mismatch (한글 선지 또는 영어 선지) — middle school favorite |
| `답할수없는_질문` | "윗글을 읽고 답할 수 없는 질문은?" (5 English wh-questions) |
| `대의파악_주제제목요지목적` | Topic, title, main idea, purpose, mood/attitude |
| `빈칸_추론` | Word, phrase, or short clause blank (often paraphrased in upper-tier middle schools) |
| `글의_순서_및_문장삽입` | Paragraph/sentence ordering (A)-(B)-(C) or inserting a sentence into ①~⑤ |
| `무관한_문장` | Find the sentence unrelated to the passage flow |
| `지칭_추론` | Identify what underlined `it / they / this / one` refers to (or the one referring to a different entity) |
| `연결어_추론` | Choose logical connectors (`However, Therefore, For example, In addition`) |
| `요약문_완성` | Complete a 1-sentence summary with blanks (A), (B) |
| `도표_안내문_실용문` | Read a schedule, chart, notice, or menu table and verify details |

### E. 서술형 (`major_type: "서술형"`) — **Middle School & High School Decider**
| `sub_type` | Description & Typical Condition Clauses |
| :--- | :--- |
| `조건_영작` | Translate Korean prompt using target grammar + exact word count + `<보기>` word bank + "필요시 어형 변화" |
| `스크램블_단어배열` | Reorder scrambled words (often with 1–2 words requiring tense/voice/form change or 1 distractor word excluded) |
| `오류_찾아_고치기` | Locate 1–3 grammatical errors in a passage/box, write the incorrect symbol/word and corrected form |
| `어법_문장_전환` | Rewrite a sentence applying target grammar (능동→수동, 직접→간접의문문, 두 문장→관계대명사/분사구문 결합, `too~to`↔`so~that`) |
| `그림_표_기반_문장쓰기` | Look at a structured table/schedule/comparison chart and write 1–2 complete English sentences using target grammar |
| `대화문_완성` | Complete a blank in a dialogue using Korean cue / `<보기>` words |
| `요약문_빈칸_영작` | Fill summary blanks (A)(B) by finding words from passage (with or without form change) |
| `본문_근거_내용서술` | Answer a comprehension question in Korean or complete English sentence based on the passage |
| `영영풀이_단어쓰기` | Write the exact spelled English word matching an English definition (often given first letter) |

---

## 3. High School English Naesin Extensions (고등 영어 심화)

In addition to the applicable types above, high school exams heavily emphasize:
- `독해::함축_의미_추론` — Underlined figurative/abstract phrase meaning in context
- `독해::빈칸_절_고난도패러프레이징` — Clause-level blank where the correct choice uses high-level C1/B2 paraphrasing rather than verbatim passage words
- `어휘::문맥상_어휘_반전변형` — Original passage words silently swapped to antonyms/synonyms before setting the question
- `어법::복수_오류_개수_및_모두고르기` — "어법상 틀린 것을 모두 고르면? (2개)" or "틀린 것의 개수는?"
- `서술형::고난도_요약문_직접영작` — Paraphrased summary blanks requiring part-of-speech conversion from passage words
- `서술형::조건부_구문영작_복합` — Multi-constraint writing combining 2+ advanced structures (도치, 가정법 과거완료, `with + O + 분사`, 전치사+관계대명사, 강조구문)

---

## 4. Standardized Grammar Trap Tags (`grammar_targets`)
Use consistent Korean tags so `aggregate_dna.py` ranks traps cleanly:
- **Middle School Frequent**: `관계대명사_주격목적격`, `관계대명사_what`, `관계대명사_계속적용법`, `접속사_that_vs_관계대명사`, `간접의문문`, `현재완료_용법`, `수동태_시제조동사`, `to부정사_용법`, `to부정사_의미상주어`, `가주어_진주어`, `동명사_vs_to부정사`, `사역동사_지각동사`, `5형식_목적격보어`, `분사_현재분사_과거분사`, `분사구문`, `비교급_최상급_원급`, `접속사_if_whether`, `접속사_부사절`, `so_that_too_to_enough`, `가정법_과거`, `관계부사`, `수일치`
- **High School Frequent**: `수일치_복잡한주어`, `분사_능수동`, `관계대명사_vs_관계부사`, `전치사_관계대명사`, `관계대명사_what_vs_that`, `대동사_do_be`, `병렬구조`, `도치구문`, `가정법_과거완료_혼합`, `준동사_vs_정동사`, `목적격보어_분사원형`, `with_분사구문`, `it_that_강조구문`, `시제일치_완료부정사`

---

## 5. Standardized Distractor Tags (`distractor_types`)
- `verbatim_word_trap` (원문 단어 재활용 함정 — 본문 단어를 섞어 넣었지만 논리 불일치)
- `partial_truth_narrow_scope` (부분 진술 — 지엽적 사실을 전체 주제로 오인 유도)
- `antonym_polarity_flip` (반의어/긍부정 반전 함정)
- `causal_reversal` (인과관계 뒤바꿈)
- `overgeneralization_unmentioned` (과잉 일반화 / 지문 밖 추론)
- `pragmatic_awkwardness` (대화문 화용론적 부자연스러움)
- `syntax_surface_lure` (형태적 유사 문법 함정 — 예: 선행사 바로 앞 복수명사로 수일치 교란, `that` vs `what`)
- `spelling_phonetic_lure` (유사 철자/혼동 어휘 함정 — 예: *adapt/adopt*, *affect/effect*)
