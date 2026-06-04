# Product Spec — 공문비서 1.0 / SchoolOps Copilot MVP

## 1. 한 문장 정의
학교 공문을 **구조화된 업무 객체**로 바꾸는 로컬 우선 AI 학교 행정 OS.

## 2. 문제
교사는 공문을 읽고 → 마감을 달력에 옮기고 → 제출물을 파악하고 → 결재/보고 문서를
작성하고 → 예산을 정산하고 → 내년 담당자에게 인계하는 반복 작업에 많은 시간을 쓴다.
이 과정은 문서마다 비슷하지만 매번 수작업이다.

## 3. 해결 방식 (Superpower)
공문 한 장을 분석해 다음을 **한 번에** 생성한다:
업무 카드 · 마감/D-Day · 연간 캘린더 · 결재 초안 · 보고서 초안 · 예산/증빙 점검 ·
인수인계서. 단순 요약이 아니라 "다음 행동이 가능한 업무 데이터"를 만든다.

## 4. 핵심 객체: 업무 카드 (Task Card)
제품의 중심. 각 카드는 7가지 질문에 답한다.
1. 무엇을 해야 하나 (title, category)
2. 언제까지인가 (due_date, D-Day)
3. 누가 담당인가 (owner)
4. 무엇을 제출하나 (required_outputs)
5. 무엇이 위험한가 (risk_level + reasons)
6. 근거 문서는 무엇인가 (source document)
7. 다음 행동은 무엇인가 (action buttons)

## 5. 데이터 모델 (SQLite)
- `documents(document_id, title, source_type, received_date, issuer, text, file_path, confidence, created_at)`
- `tasks(task_id, title, category, due_date, owner, status, source_document_id, required_outputs, risk_level, summary, confidence, privacy_warning, created_at, updated_at)`
- `budgets(budget_id, task_id, item, unit_price, quantity, total, budget_line, evidence_required)`
- `outputs(output_id, task_id, output_type, file_path, review_status, created_at)`
- `handover_notes(handover_id, task_id, purpose, yearly_timing, caution_points, related_files, next_year_tips, created_at)`

## 6. 추출 규칙 (요약)
- 마감 키워드: 제출 기한, 제출기한, 마감, 까지, 기한, 신청 기간, 제출일
- 날짜 패턴: `2026. 3. 15.`, `2026-03-15`, `3월 15일`, `03.15`
- 제출물: 계획서, 결과보고서, 명단, 신청서, 예산집행계획, 정산서, 사진, 회의록, 동의서, 첨부파일
- 예산: 예산, 품의, 집행, 정산, 원인행위, 지출, 산출내역, 단가, 수량, 금액, 원
- 담당: 담당, 담당자, 부장, 행정실, 교무부, 연구부, 정보부, 학년부, 업무담당자

## 7. 위험도 규칙
- **고위험**: 마감 7일 이내 / 개인정보 의심 / 예산·증빙 / 제출물 3건 이상 / 제출 요구하나 마감 미확인
- **중위험**: 마감·제출물·담당 중 하나라도 감지
- **저위험**: 단순 안내성 공문

## 8. 디자인 원칙
따뜻한 종이 질감, 명확한 업무 카드, 편집디자인적 여백, 분명한 다음 행동.
일반적인 파랑/보라 SaaS 대시보드처럼 보이지 않게 한다. (디자인 토큰은 `schoolops/config.py`)

## 9. 비범위 (안전상 의도적 제외)
NEIS/에듀파인 자동연동, 자동 제출, 실제 메일 발송, 실제 외부 API 업로드, OCR, 실제 개인정보.

## 10. 성공 지표
`docs/research_metrics.md` 참조 (실측 전까지 플레이스홀더 유지).
