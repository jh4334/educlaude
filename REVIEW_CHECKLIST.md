# REVIEW_CHECKLIST.md — 출시 전 점검

각 항목을 실행해 확인한 뒤 체크하세요.

## 실행 (Execution)
- [ ] `python3 -m venv .venv && source .venv/bin/activate`
- [ ] `pip install -r requirements.txt` 성공
- [ ] `streamlit run app.py` 실행 후 사이드바 8개 메뉴 표시
- [ ] `python3 -m py_compile app.py` 통과
- [ ] `python3 -m compileall schoolops` 통과

## 샘플 분석 (Sample analysis)
- [ ] "샘플 공문 폴더 분석"으로 4개 샘플이 분석됨
- [ ] 과학의 날/예산 정산/연수 신청 각각 업무 카드 생성
- [ ] 마감일·담당·제출물·위험도가 카드에 표시됨

## DB 저장 (DB save)
- [ ] `schoolops.db` 생성됨
- [ ] documents·tasks 행이 채워짐
- [ ] 산출물 생성 시 outputs 행이 추가됨

## 엑셀 생성 (Excel generation)
- [ ] `output/연간업무캘린더.xlsx` 생성
- [ ] `output/월별업무표.xlsx` 생성
- [ ] `output/D-Day체크리스트.xlsx` 에 D-30/14/7/3/1/D-Day 행 존재
- [ ] `output/업무위험도목록.xlsx` 위험도순 정렬
- [ ] 마감 없는 업무는 "날짜 확인 필요"로 표시

## DOCX 생성 (DOCX generation)
- [ ] 결재/공문/결과보고서/안내문/인수인계서 초안 생성
- [ ] 모든 초안에 "AI-generated draft — teacher must review" 경고 포함
- [ ] 출처 문서명·신뢰도 표기됨

## 개인정보 경고 (Privacy warning)
- [ ] 연수 신청 샘플(개인정보 키워드 포함)에서 카드에 경고 표시
- [ ] 설정/안전 페이지의 점검 도구가 전화번호/주민번호 형식 감지

## 실제 개인정보 없음 (No real personal data)
- [ ] `sample_data/` 에 실제 이름/연락처/주민번호 없음
- [ ] 코드·문서에 실제 학교 비공개 자료 없음

## API 키 없이 실행 (No-API-key execution)
- [ ] `.env` 없이도 분석·생성 전 기능 동작
- [ ] 외부 자동 전송이 발생하지 않음(설정/안전 페이지에서 정책 확인)
