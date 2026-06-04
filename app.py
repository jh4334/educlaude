"""SchoolOps Copilot — 공문비서 1.0 (Streamlit MVP).

Local-first AI school administration OS for Korean teachers.

Superpower: turn a school notice into a complete WORK OBJECT — task cards,
deadlines, D-Day checklists, annual calendars, draft approval documents,
draft reports, budget/evidence checks, and handover notes.

Run:  streamlit run app.py
The app works fully without any API key (rule-based extraction).
"""
from __future__ import annotations

import datetime as _dt
import html
from pathlib import Path

import streamlit as st

from schoolops import database as db
from schoolops import extractors
from schoolops.analyzers import ai_analyzer, similarity_search
from schoolops.config import (
    CONFIG,
    OUTPUT_DIR,
    PRIVACY_BANNER,
    PRIVACY_BANNER_KO,
    PRODUCT_NAME,
    PRODUCT_SUBTITLE,
    SAMPLE_DATA_DIR,
    SUPERPOWER_LINE,
)
from schoolops.generators import calendar_generator, docx_generator
from schoolops.models import (
    RISK_HIGH,
    RISK_LOW,
    RISK_MEDIUM,
    STATUS_DONE,
    STATUS_IN_PROGRESS,
)
from schoolops.services import (
    brief_service,
    document_service,
    export_service,
    learning_service,
    task_service,
)
from schoolops.ui_theme import css
from schoolops.utils import privacy_utils

st.set_page_config(
    page_title=f"{PRODUCT_NAME} · {PRODUCT_SUBTITLE}",
    page_icon="📄",
    layout="wide",
)

# Ensure DB exists from the first run.
db.init_db()

st.markdown(css(), unsafe_allow_html=True)

TODAY = _dt.date.today()

RISK_LABELS = {RISK_HIGH: "높음", RISK_MEDIUM: "중간", RISK_LOW: "낮음"}


# --------------------------------------------------------------------------
# Reusable UI fragments
# --------------------------------------------------------------------------
def privacy_banner() -> None:
    st.markdown(
        f"""<div class="schoolops-banner">
        <b>안전 안내</b> · {html.escape(PRIVACY_BANNER_KO)}<br>
        <span style="opacity:.85">{html.escape(PRIVACY_BANNER)}</span>
        </div>""",
        unsafe_allow_html=True,
    )


def page_header(title: str, one_liner: str) -> None:
    st.markdown(f'<div class="schoolops-section-title">{html.escape(title)}</div>',
                unsafe_allow_html=True)
    st.markdown(f'<div class="schoolops-oneliner">{html.escape(one_liner)}</div>',
                unsafe_allow_html=True)


def risk_badge(level: str) -> str:
    cls = {RISK_HIGH: "high", RISK_MEDIUM: "medium", RISK_LOW: "low"}.get(level, "low")
    return (f'<span class="schoolops-badge schoolops-badge-{cls}">'
            f'위험 {RISK_LABELS.get(level, level)}</span>')


def dday_badge(task) -> str:
    label = task_service.d_day_label(task, TODAY)
    return f'<span class="schoolops-badge schoolops-badge-dday">{html.escape(label)}</span>'


def render_task_card(task, source_map: dict[int, str]) -> None:
    """The central object of the product — a complete work card."""
    risk_cls = {RISK_HIGH: "risk-high", RISK_MEDIUM: "risk-medium",
                RISK_LOW: "risk-low"}.get(task.risk_level, "risk-low")
    source = source_map.get(task.document_id or -1, "출처 미상")
    outputs = task.outputs_text() or "감지된 제출물 없음"
    due = task.due_date or "날짜 확인 필요"
    conf = int(round(task.confidence * 100))

    cat_badge = f'<span class="schoolops-badge schoolops-badge-cat">{html.escape(task.category)}</span>'

    card = f"""<div class="schoolops-task-card {risk_cls}">
        <div class="title">{html.escape(task.title)}</div>
        <div class="meta">출처: <span class="schoolops-file-path">{html.escape(source)}</span>
            · 상태: {html.escape(task.status)} · 신뢰도 {conf}%</div>
        <div style="margin:.5rem 0;">{cat_badge}{risk_badge(task.risk_level)}{dday_badge(task)}</div>
        <div class="schoolops-kv"><span class="k">마감(언제)</span><br>
            <span class="v">{html.escape(due)}</span></div>
        <div class="schoolops-kv"><span class="k">담당(누가)</span><br>
            <span class="v">{html.escape(task.owner or '미지정 — 확인 필요')}</span></div>
        <div class="schoolops-kv"><span class="k">제출물(무엇을)</span><br>
            <span class="v">{html.escape(outputs)}</span></div>
        <div class="schoolops-kv"><span class="k">요약 / 위험요인</span><br>
            <span class="v">{html.escape(task.summary or '-')}</span></div>
    </div>"""
    st.markdown(card, unsafe_allow_html=True)

    if task.privacy_warning:
        st.markdown(
            f'<div class="schoolops-privacy">🔒 개인정보 주의: {html.escape(task.privacy_warning)} '
            f'— 명단·동의서 등은 안전한 방법으로만 처리하세요.</div>',
            unsafe_allow_html=True,
        )

    render_evidence(task)
    render_budget_panel(task)


def render_evidence(task) -> None:
    """Show where each extracted value came from in the source document."""
    if not task.evidence:
        return
    rows = "".join(
        f'<div class="schoolops-kv"><span class="k">{html.escape(field)}</span><br>'
        f'<span class="schoolops-file-path">{html.escape(snippet)}</span></div>'
        for field, snippet in task.evidence.items() if snippet
    )
    if not rows:
        return
    with st.expander("🔎 추출 근거 (원문 출처) — 교사 검증용"):
        st.markdown(
            '<div class="schoolops-muted">아래는 각 항목을 추출한 원문 문장입니다. '
            '값이 맞는지 1초 만에 확인하세요.</div>' + rows,
            unsafe_allow_html=True,
        )


def render_budget_panel(task) -> None:
    """Show auto-extracted budget lines for a task, if any."""
    if not task.task_id:
        return
    summary = export_service.get_budget_summary(task.task_id)
    if summary["count"] == 0:
        return

    total_fmt = f"{summary['total']:,.0f}"
    items_html = "".join(
        f'<tr><td>{html.escape(b.item)}</td>'
        f'<td style="text-align:right">{b.unit_price:,.0f}원</td>'
        f'<td style="text-align:right">{b.quantity:g}</td>'
        f'<td style="text-align:right">{b.total:,.0f}원</td>'
        f'<td><span class="schoolops-badge '
        f'schoolops-badge-{"high" if b.evidence_status == "미확인" else "low"}">'
        f'{html.escape(b.evidence_status)}</span></td></tr>'
        for b in summary["items"]
    )
    evidence_warning = (
        '<div class="schoolops-warning" style="margin-top:.4rem">증빙 미확인 항목이 있습니다 — '
        '영수증·사진 등 증빙을 확보하세요.</div>' if summary["needs_evidence"] else ""
    )
    st.markdown(
        f"""<div class="schoolops-card" style="margin-top:.3rem">
        <div class="schoolops-kv"><span class="k">예산 내역 (자동 추출 {summary["count"]}건 · 합계 {total_fmt}원)</span></div>
        <table style="width:100%;border-collapse:collapse;font-size:.88rem;margin:.4rem 0">
        <thead><tr style="color:#87867f;font-size:.75rem">
        <th style="text-align:left">품목</th><th style="text-align:right">단가</th>
        <th style="text-align:right">수량</th><th style="text-align:right">합계</th>
        <th>증빙</th></tr></thead><tbody>{items_html}</tbody></table>
        {evidence_warning}
        </div>""",
        unsafe_allow_html=True,
    )

    # Evidence status toggle buttons
    for b in summary["items"]:
        if b.evidence_status == "미확인" and b.budget_id:
            if st.button(f"✓ 증빙 확인됨: {b.item[:20]}", key=f"ev_{b.budget_id}"):
                db.update_budget_evidence(b.budget_id, "확인됨")
                st.rerun()


def render_action_panel(task, source_map: dict[int, str]) -> None:
    source = source_map.get(task.document_id or -1, "")
    st.markdown('<div class="schoolops-action-panel"><div class="label">다음 행동</div>',
                unsafe_allow_html=True)
    c1, c2, c3 = st.columns(3)
    drafts = [
        ("approval", "내부결재 초안 생성"),
        ("report", "결과보고서 초안 생성"),
        ("handover", "인수인계서 작성"),
    ]
    for col, (dtype, label) in zip((c1, c2, c3), drafts):
        with col:
            if st.button(label, key=f"draft_{dtype}_{task.task_id}"):
                path = export_service.generate_draft(task, dtype, source)
                st.session_state[f"last_draft_{task.task_id}"] = str(path)
                st.success(f"생성됨: {Path(path).name}")

    c4, c5 = st.columns(2)
    with c4:
        if st.button("진행중으로 표시", key=f"prog_{task.task_id}"):
            task_service.mark_status(task.task_id, STATUS_IN_PROGRESS)
            st.rerun()
    with c5:
        if st.button("완료 처리", key=f"done_{task.task_id}"):
            task_service.mark_status(task.task_id, STATUS_DONE)
            st.rerun()

    last = st.session_state.get(f"last_draft_{task.task_id}")
    if last and Path(last).exists():
        with open(last, "rb") as fh:
            st.download_button(
                "생성된 초안 내려받기 (DOCX)", fh.read(), file_name=Path(last).name,
                mime="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                key=f"dl_{task.task_id}",
            )
    st.markdown("</div>", unsafe_allow_html=True)

    render_correction_form(task)


def render_correction_form(task) -> None:
    """Teacher correction form — edits the task and teaches the extractor."""
    with st.expander("✏️ 정보 수정 / 추출 규칙 학습"):
        st.markdown('<div class="schoolops-muted">담당·업무유형을 고치면 같은 키워드의 '
                    '다음 공문에 자동 적용됩니다(로컬 학습, 외부 전송 없음).</div>',
                    unsafe_allow_html=True)
        c1, c2 = st.columns(2)
        with c1:
            new_owner = st.text_input("담당", value=task.owner or "",
                                      key=f"edit_owner_{task.task_id}")
            new_due = st.text_input("마감일 (YYYY-MM-DD)", value=task.due_date or "",
                                    key=f"edit_due_{task.task_id}")
        with c2:
            cats = ["행사", "예산", "연수", "보고", "공모", "일반"]
            cur_idx = cats.index(task.category) if task.category in cats else len(cats) - 1
            new_cat = st.selectbox("업무유형", cats, index=cur_idx,
                                   key=f"edit_cat_{task.task_id}")
            new_title = st.text_input("제목", value=task.title,
                                      key=f"edit_title_{task.task_id}")

        if st.button("수정 저장 + 학습", type="primary", key=f"save_edit_{task.task_id}"):
            db.update_task_fields(
                task.task_id,
                title=new_title or None,
                category=new_cat,
                due_date=(new_due.strip() or None),
                owner=(new_owner.strip() or None),
            )
            learned_triggers: list[str] = []
            if new_owner.strip() and new_owner.strip() != (task.owner or ""):
                learned_triggers += learning_service.record_correction(task, "owner", new_owner)
            if new_cat != task.category:
                learning_service.record_correction(task, "category", new_cat)
                learned_triggers.append(f"유형→{new_cat}")
            if learned_triggers:
                st.success("수정 저장됨. 학습된 트리거: " + ", ".join(learned_triggers))
            else:
                st.success("수정이 저장되었습니다.")
            st.rerun()


# --------------------------------------------------------------------------
# Pages
# --------------------------------------------------------------------------
def page_today() -> None:
    page_header("오늘의 업무", "공문 한 장이 곧바로 '해야 할 일'로 바뀌어 한눈에 보입니다.")

    st.markdown(
        f"""<div class="schoolops-hero">
        <h1>{html.escape(PRODUCT_NAME)} <span class="sub">· {html.escape(PRODUCT_SUBTITLE)}</span></h1>
        <div class="superpower">{html.escape(SUPERPOWER_LINE)}</div>
        <div class="sub">PDF·DOCX·XLSX·공문 텍스트를 업무 카드, 마감 D-Day, 결재/보고 초안,
        예산·증빙 점검, 인수인계서로 바꿉니다. 교사의 판단을 대체하지 않고 반복 행정을 줄입니다.</div>
        </div>""",
        unsafe_allow_html=True,
    )

    stats = task_service.get_dashboard_stats(TODAY)
    if stats.total_tasks == 0:
        st.info("아직 분석된 공문이 없습니다. 아래 버튼으로 샘플 공문을 분석해 제품을 바로 체험하세요.")
        if st.button("샘플 공문 폴더 분석", type="primary", key="today_sample"):
            with st.spinner("샘플 공문을 업무 데이터로 변환 중..."):
                report = document_service.analyze_sample_data()
            st.success(f"문서 {len(report.succeeded)}건 분석 · 업무카드 {report.task_count}건 생성")
            st.rerun()
        return

    c1, c2, c3, c4, c5 = st.columns(5)
    c1.metric("분석 문서", stats.total_documents)
    c2.metric("추출 업무", stats.total_tasks)
    c3.metric("이번 주 마감", stats.due_this_week)
    c4.metric("고위험 업무", stats.high_risk)
    c5.metric("검토 필요", stats.needs_review)

    source_map = document_service.source_name_map()

    st.markdown('<div class="schoolops-section-title">마감 임박 / 고위험 업무</div>',
                unsafe_allow_html=True)
    urgent = task_service.due_this_week(TODAY) or task_service.high_risk_tasks()
    if not urgent:
        st.markdown('<div class="schoolops-muted">이번 주 마감이거나 고위험으로 분류된 업무가 없습니다.</div>',
                    unsafe_allow_html=True)
    for task in urgent[:6]:
        render_task_card(task, source_map)


def page_notice_analysis() -> None:
    page_header("공문 분석", "폴더 경로를 입력하거나 샘플을 분석하면 공문이 업무 데이터로 변환됩니다.")
    privacy_banner()

    st.markdown('<div class="schoolops-section-title">현재 상태</div>', unsafe_allow_html=True)
    stats = task_service.get_dashboard_stats(TODAY)
    st.markdown(
        f'<div class="schoolops-muted">분석 문서 {stats.total_documents}건 · '
        f'추출 업무 {stats.total_tasks}건</div>', unsafe_allow_html=True)

    st.markdown('<div class="schoolops-section-title">공문 분석 실행</div>', unsafe_allow_html=True)
    folder = st.text_input(
        "공문 폴더 경로 (PDF·DOCX·XLSX·TXT 지원)",
        placeholder=str(SAMPLE_DATA_DIR),
        help="비워두고 '샘플 공문 폴더 분석'을 누르면 내장 샘플을 사용합니다.",
    )
    st.markdown(f'<span class="schoolops-file-path">샘플 경로: {SAMPLE_DATA_DIR}</span>',
                unsafe_allow_html=True)

    c1, c2 = st.columns(2)
    report = None
    with c1:
        if st.button("공문 폴더 분석", type="primary", key="analyze_folder"):
            target = folder.strip() or str(SAMPLE_DATA_DIR)
            if not Path(target).expanduser().is_dir():
                st.error("폴더를 찾을 수 없습니다. 경로를 확인하세요.")
            else:
                with st.spinner("문서를 추출하고 업무 카드를 생성 중..."):
                    report = document_service.analyze_folder(target)
    with c2:
        if st.button("샘플 공문 폴더 분석", key="analyze_sample"):
            with st.spinner("샘플 공문을 분석 중..."):
                report = document_service.analyze_sample_data()

    if report is not None:
        st.success(f"성공 {len(report.succeeded)}건 · 업무카드 {report.task_count}건 생성")
        if report.failed:
            st.markdown('<div class="schoolops-warning">검토 필요 — 일부 파일을 처리하지 못했습니다:</div>',
                        unsafe_allow_html=True)
            for item in report.failed:
                st.markdown(f'- <span class="schoolops-file-path">{html.escape(item.file_name)}</span>: '
                            f'{html.escape(item.error or "알 수 없는 오류")}', unsafe_allow_html=True)

    # AI status transparency
    status = ai_analyzer.analyze_with_ai("", user_consent=False)
    st.markdown(f'<div class="schoolops-muted">AI 분석 상태: {html.escape(status.message)}</div>',
                unsafe_allow_html=True)

    # OCR status transparency (scanned PDFs)
    ocr_ok, ocr_msg = extractors.ocr_availability()
    icon = "🟢" if ocr_ok else "⚪"
    st.markdown(
        f'<div class="schoolops-muted">{icon} 스캔 PDF OCR: {html.escape(ocr_msg)} '
        '(OCR은 기기 내에서만 처리되며 외부로 전송되지 않습니다.)</div>',
        unsafe_allow_html=True)


def page_inbox() -> None:
    page_header("공문 분석 결과 (받은 문서함)", "분석된 공문을 상태·마감·업무유형·위험도·담당과 함께 한눈에 봅니다.")
    tasks = task_service.all_tasks()
    if not tasks:
        st.info("분석된 공문이 없습니다. '공문 분석' 페이지에서 먼저 분석하세요.")
        return

    source_map = document_service.source_name_map()
    rows = []
    for t in tasks:
        rows.append({
            "상태": t.status,
            "공문 제목": t.title,
            "마감": t.due_date or "날짜 확인 필요",
            "D-Day": task_service.d_day_label(t, TODAY),
            "업무유형": t.category,
            "위험도": RISK_LABELS.get(t.risk_level, t.risk_level),
            "담당": t.owner or "미지정",
            "개인정보": "⚠" if t.privacy_warning else "",
            "출처": source_map.get(t.document_id or -1, ""),
        })
    st.dataframe(rows, use_container_width=True, hide_index=True)

    st.markdown('<div class="schoolops-muted">아래에서 개별 업무 카드를 펼쳐 다음 행동을 실행할 수 있습니다.</div>',
                unsafe_allow_html=True)
    for t in tasks:
        with st.expander(f"{task_service.d_day_label(t, TODAY)} · {t.title} ({RISK_LABELS.get(t.risk_level)})"):
            render_task_card(t, source_map)
            render_action_panel(t, source_map)


def page_task_cards() -> None:
    page_header("업무 카드", "각 카드는 '무엇을·언제·누가·무엇을 제출·무엇이 위험·근거 문서·다음 행동'에 답합니다.")
    tasks = task_service.all_tasks()
    if not tasks:
        st.info("업무 카드가 없습니다. '공문 분석'을 먼저 실행하세요.")
        return

    source_map = document_service.source_name_map()
    colf1, colf2 = st.columns([1, 1])
    with colf1:
        risk_filter = st.multiselect("위험도 필터", [RISK_HIGH, RISK_MEDIUM, RISK_LOW],
                                     default=[], format_func=lambda r: RISK_LABELS[r])
    with colf2:
        only_review = st.checkbox("검토 필요(개인정보/날짜 미확인)만 보기")

    filtered = tasks
    if risk_filter:
        filtered = [t for t in filtered if t.risk_level in risk_filter]
    if only_review:
        filtered = [t for t in filtered if t.privacy_warning or (not t.due_date and t.required_outputs)]

    st.markdown(f'<div class="schoolops-muted">표시 중인 업무: {len(filtered)} / 전체 {len(tasks)}</div>',
                unsafe_allow_html=True)

    for t in filtered:
        render_task_card(t, source_map)
        render_action_panel(t, source_map)


def page_calendar() -> None:
    page_header("캘린더 / D-Day", "연간 업무 흐름과 D-30~D-Day 체크리스트를 만들고 엑셀로 내보냅니다.")
    tasks = task_service.all_tasks()
    if not tasks:
        st.info("표시할 업무가 없습니다. 먼저 공문을 분석하세요.")
        return

    entries = calendar_generator.build_calendar(tasks, TODAY)
    rows = [{
        "마감": e.due_date.isoformat() if e.due_date else "날짜 확인 필요",
        "D-Day": e.d_day, "업무명": e.title, "담당": e.owner,
        "제출물": e.outputs, "위험도": RISK_LABELS.get(e.risk, e.risk), "상태": e.status,
    } for e in entries]
    st.dataframe(rows, use_container_width=True, hide_index=True)

    st.markdown('<div class="schoolops-section-title">엑셀 내보내기</div>', unsafe_allow_html=True)
    c1, c2, c3, c4 = st.columns(4)
    export_buttons = [
        (c1, "연간업무캘린더 생성", "calendar"),
        (c2, "월별업무표 생성", "monthly"),
        (c3, "D-Day 체크리스트 생성", "dday"),
        (c4, "업무위험도목록 생성", "risk"),
    ]
    budgets = db.get_all_budgets()
    if budgets:
        st.markdown('<div class="schoolops-muted" style="margin-top:.5rem">'
                    f'예산 내역 {len(budgets)}건이 추출되어 있습니다.</div>', unsafe_allow_html=True)
        if st.button("예산집행내역 엑셀 생성", key="xl_budget"):
            path = export_service.export_single_excel("budget")
            st.success(f"생성됨: {Path(path).name}")
    for col, label, kind in export_buttons:
        with col:
            if st.button(label, key=f"xl_{kind}"):
                path = export_service.export_single_excel(kind)
                st.session_state[f"xl_path_{kind}"] = str(path)
                st.success(f"생성됨: {Path(path).name}")

    if st.button("모든 엑셀 한 번에 생성", type="primary", key="xl_all"):
        with st.spinner("엑셀 산출물 생성 중..."):
            paths = export_service.export_all_excel()
        for p in paths:
            st.session_state[f"xl_path_all_{p.stem}"] = str(p)
        st.success(f"{len(paths)}개 엑셀 파일을 output/ 에 생성했습니다.")

    # Download area for any generated excel in OUTPUT_DIR
    st.markdown('<div class="schoolops-section-title">생성된 엑셀 내려받기</div>', unsafe_allow_html=True)
    for xlsx in sorted(OUTPUT_DIR.glob("*.xlsx")):
        with open(xlsx, "rb") as fh:
            st.download_button(
                f"⬇ {xlsx.name}", fh.read(), file_name=xlsx.name,
                mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                key=f"dlx_{xlsx.name}",
            )


def _brief_task_table(tasks) -> None:
    if not tasks:
        st.markdown('<div class="schoolops-muted">해당 항목이 없습니다.</div>',
                    unsafe_allow_html=True)
        return
    st.dataframe(
        [{
            "마감": t.due_date or "날짜 확인 필요",
            "D-Day": task_service.d_day_label(t, TODAY),
            "업무명": t.title,
            "담당": t.owner or "미지정",
            "제출물": t.outputs_text() or "-",
            "위험도": RISK_LABELS.get(t.risk_level, t.risk_level),
        } for t in tasks],
        use_container_width=True, hide_index=True,
    )


def page_weekly_brief() -> None:
    page_header("주간 브리핑", "이번 주 해야 할 일을 한 장으로 모았습니다. 인쇄용 문서로 내보낼 수 있습니다.")
    tasks = task_service.all_tasks()
    if not tasks:
        st.info("분석된 업무가 없습니다. '공문 분석'에서 먼저 분석하세요.")
        return

    brief = brief_service.build_weekly_brief(TODAY)

    c1, c2, c3, c4 = st.columns(4)
    c1.metric("이번 주 마감", len(brief.due_this_week))
    c2.metric("마감 경과", len(brief.overdue))
    c3.metric("증빙 미확인", len(brief.evidence_pending))
    c4.metric("검토 필요", len(brief.needs_review))

    if brief.overdue:
        st.markdown('<div class="schoolops-section-title">① 마감 경과 — 즉시 확인</div>',
                    unsafe_allow_html=True)
        _brief_task_table(brief.overdue)

    st.markdown('<div class="schoolops-section-title">② 이번 주 마감</div>', unsafe_allow_html=True)
    _brief_task_table(brief.due_this_week)

    st.markdown('<div class="schoolops-section-title">③ 고위험 업무</div>', unsafe_allow_html=True)
    _brief_task_table(brief.high_risk)

    st.markdown('<div class="schoolops-section-title">④ 증빙 미확인 예산</div>', unsafe_allow_html=True)
    if not brief.evidence_pending:
        st.markdown('<div class="schoolops-muted">증빙 확인이 필요한 예산 항목이 없습니다.</div>',
                    unsafe_allow_html=True)
    else:
        rows = []
        for ep in brief.evidence_pending:
            for b in ep.budgets:
                rows.append({
                    "업무명": ep.task.title, "품목": b.item,
                    "금액(원)": f"{b.total:,.0f}",
                    "증빙 요구사항": b.evidence_required or "확인 필요",
                })
        st.dataframe(rows, use_container_width=True, hide_index=True)

    st.markdown('<div class="schoolops-section-title">⑤ 검토 필요</div>', unsafe_allow_html=True)
    if not brief.needs_review:
        st.markdown('<div class="schoolops-muted">검토가 필요한 업무가 없습니다.</div>',
                    unsafe_allow_html=True)
    else:
        for t in brief.needs_review:
            flag = "🔒 개인정보 주의" if t.privacy_warning else "확인 필요"
            st.markdown(f'<div class="schoolops-muted">· [{flag}] {html.escape(t.title)}</div>',
                        unsafe_allow_html=True)

    st.markdown('<div class="schoolops-section-title">브리핑 내보내기</div>', unsafe_allow_html=True)
    if st.button("주간 브리핑 생성 (DOCX + Excel)", type="primary", key="gen_brief"):
        with st.spinner("브리핑 생성 중..."):
            docx_path, xlsx_path = export_service.export_weekly_brief(TODAY)
        st.session_state["brief_docx"] = str(docx_path)
        st.session_state["brief_xlsx"] = str(xlsx_path)
        st.success(f"생성됨: {Path(docx_path).name}, {Path(xlsx_path).name}")

    bd, bx = st.session_state.get("brief_docx"), st.session_state.get("brief_xlsx")
    cols = st.columns(2)
    if bd and Path(bd).exists():
        with cols[0], open(bd, "rb") as fh:
            st.download_button(
                f"⬇ {Path(bd).name}", fh.read(), file_name=Path(bd).name,
                mime="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                key="dl_brief_docx",
            )
    if bx and Path(bx).exists():
        with cols[1], open(bx, "rb") as fh:
            st.download_button(
                f"⬇ {Path(bx).name}", fh.read(), file_name=Path(bx).name,
                mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                key="dl_brief_xlsx",
            )


def page_drafts() -> None:
    page_header("문서 초안 생성", "결재·공문·결과보고서·안내문·인수인계서 초안을 만듭니다. 모든 초안은 교사 검토가 필요합니다.")
    st.markdown(
        '<div class="schoolops-warning">생성되는 모든 문서에는 '
        '"AI가 생성한 초안 — 사용 전 교사 검토 필수" 경고와 출처·신뢰도가 포함됩니다.</div>',
        unsafe_allow_html=True)

    tasks = task_service.all_tasks()
    if not tasks:
        st.info("업무가 없습니다. 먼저 공문을 분석하세요.")
        return

    source_map = document_service.source_name_map()
    options = {f"{t.title}  ·  {task_service.d_day_label(t, TODAY)}": t for t in tasks}
    chosen = st.selectbox("초안을 만들 업무 선택", list(options.keys()))
    task = options[chosen]
    render_task_card(task, source_map)

    st.markdown('<div class="schoolops-section-title">초안 유형 선택</div>', unsafe_allow_html=True)
    source = source_map.get(task.document_id or -1, "")
    cols = st.columns(len(docx_generator.DRAFT_GENERATORS))
    for col, (dtype, (label, _fn)) in zip(cols, docx_generator.DRAFT_GENERATORS.items()):
        with col:
            if st.button(label, key=f"page_draft_{dtype}"):
                path = export_service.generate_draft(task, dtype, source)
                st.session_state["draft_page_path"] = str(path)
                st.success(f"생성됨: {Path(path).name}")

    last = st.session_state.get("draft_page_path")
    if last and Path(last).exists():
        st.markdown('<div class="schoolops-download">', unsafe_allow_html=True)
        with open(last, "rb") as fh:
            st.download_button(
                f"⬇ {Path(last).name} 내려받기", fh.read(), file_name=Path(last).name,
                mime="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                key="dl_draft_page",
            )
        st.markdown("</div>", unsafe_allow_html=True)


def page_find_last_year() -> None:
    page_header("작년 문서 찾기", "올해 공문과 비슷한 작년 문서를 찾아 무엇을 바꿔야 하는지 알려줍니다.")
    st.markdown('<div class="schoolops-muted">키워드 겹침 + TF-IDF 유사도로 비교합니다. '
                '외부 전송 없이 로컬에서만 동작합니다.</div>', unsafe_allow_html=True)

    prev_folder = st.text_input(
        "작년 문서 폴더 경로 (비우면 내장 샘플 사용)",
        placeholder=str(SAMPLE_DATA_DIR),
    )
    query = st.text_area("올해 공문 내용 또는 제목 붙여넣기", height=140,
                         placeholder="예: 2026 과학의 날 행사 운영계획 제출 안내 ...")

    if st.button("작년 유사 문서 검색", type="primary", key="sim_search"):
        if not query.strip():
            st.warning("비교할 올해 공문 내용을 입력하세요.")
        else:
            if prev_folder.strip() and Path(prev_folder).expanduser().is_dir():
                index = similarity_search.build_index_from_folder(prev_folder.strip())
            else:
                index = similarity_search.build_index_from_sample()
            results = index.search(query, top_k=3)
            st.session_state["sim_results"] = results

    results = st.session_state.get("sim_results")
    if results is not None:
        if not results:
            st.info("유사한 문서를 찾지 못했습니다.")
        for r in results:
            shared = ", ".join(r.shared_keywords) or "-"
            changes = " · ".join(r.likely_changes)
            st.markdown(
                f"""<div class="schoolops-card">
                <div style="font-family:Georgia,serif;font-size:1.05rem">{html.escape(r.name)}
                <span class="schoolops-badge schoolops-badge-cat">유사도 {r.score}</span></div>
                <div class="schoolops-kv"><span class="k">공통 키워드</span><br>
                    <span class="v">{html.escape(shared)}</span></div>
                <div class="schoolops-kv"><span class="k">올해 바꿔야 할 점</span><br>
                    <span class="v">{html.escape(changes)}</span></div>
                <div class="schoolops-muted">{html.escape(r.snippet)}</div>
                </div>""",
                unsafe_allow_html=True,
            )


def page_handover() -> None:
    page_header("인수인계", "업무 인계서를 만들고, 연도별 인계서 아카이브를 검색합니다.")
    tasks = task_service.all_tasks()

    tab_new, tab_archive = st.tabs(["인계서 초안 만들기", "다년도 아카이브 / 검색"])

    # ── Tab 1: Create new handover draft ────────────────────────────────
    with tab_new:
        if not tasks:
            st.info("업무가 없습니다. 먼저 공문을 분석하세요.")
        else:
            source_map = document_service.source_name_map()
            completed = task_service.completed_tasks()
            st.markdown(
                f'<div class="schoolops-muted">완료 처리된 업무 {len(completed)}건 — '
                '완료가 아니어도 인계서 초안을 만들 수 있습니다.</div>', unsafe_allow_html=True)

            options = {f"{t.title}  ·  {t.status}": t for t in tasks}
            chosen = st.selectbox("인계서를 만들 업무 선택", list(options.keys()))
            task = options[chosen]
            source = source_map.get(task.document_id or -1, "")

            from schoolops.generators import handover_generator
            note = handover_generator.build_handover_note(task, related_files=source)
            st.markdown(
                f"""<div class="schoolops-card">
                <div style="font-family:Georgia,serif;font-size:1.1rem;margin-bottom:.5rem">
                {html.escape(task.title)}
                <span class="schoolops-badge schoolops-badge-cat">{note.year}년도</span></div>
                <div class="schoolops-kv"><span class="k">목적</span><br>
                    <span class="v">{html.escape(note.purpose)}</span></div>
                <div class="schoolops-kv"><span class="k">연간 시기</span><br>
                    <span class="v">{html.escape(note.yearly_timing)}</span></div>
                <div class="schoolops-kv"><span class="k">추진 절차</span><br>
                    <span class="v" style="white-space:pre-line">{html.escape(note.procedure)}</span></div>
                <div class="schoolops-kv"><span class="k">유의사항 / 자주 하는 실수</span><br>
                    <span class="v" style="white-space:pre-line">{html.escape(note.caution_points)}</span></div>
                <div class="schoolops-kv"><span class="k">내년 담당자 팁</span><br>
                    <span class="v">{html.escape(note.next_year_tips)}</span></div>
                </div>""",
                unsafe_allow_html=True,
            )

            c1, c2 = st.columns(2)
            with c1:
                if st.button("인계서 DB에 저장", key="save_handover"):
                    export_service.save_handover(task, source)
                    st.success(f"{note.year}년도 인수인계 메모가 저장되었습니다.")
            with c2:
                if st.button("인수인계서 초안(DOCX) 생성", type="primary", key="gen_handover"):
                    path = export_service.generate_draft(task, "handover", source)
                    st.session_state["handover_path"] = str(path)
                    st.success(f"생성됨: {Path(path).name}")

            last = st.session_state.get("handover_path")
            if last and Path(last).exists():
                with open(last, "rb") as fh:
                    st.download_button(
                        f"⬇ {Path(last).name} 내려받기", fh.read(), file_name=Path(last).name,
                        mime="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                        key="dl_handover",
                    )

    # ── Tab 2: Multi-year archive + search ─────────────────────────────
    with tab_archive:
        st.markdown('<div class="schoolops-section-title">다년도 인수인계 아카이브</div>',
                    unsafe_allow_html=True)

        years = db.get_handover_years()
        col_f1, col_f2 = st.columns([1, 2])
        with col_f1:
            year_options = ["전체"] + [str(y) for y in years]
            sel_year = st.selectbox("연도 필터", year_options, key="ho_year")
        with col_f2:
            kw = st.text_input("키워드 검색 (목적·유의사항·팁)", key="ho_kw",
                               placeholder="예: 예산 정산, 과학의 날, 명단 동의서")

        filter_year = None if sel_year == "전체" else int(sel_year)
        notes = db.get_handover_notes(year=filter_year, keyword=kw.strip() or None)

        if not notes:
            st.info("저장된 인수인계 메모가 없습니다. '인계서 초안 만들기' 탭에서 저장하세요.")
        else:
            st.markdown(f'<div class="schoolops-muted">검색 결과 {len(notes)}건</div>',
                        unsafe_allow_html=True)
            for note in notes:
                year_lbl = str(note.year) + "년도" if note.year else "연도 미상"
                with st.expander(f"{year_lbl}  ·  {note.purpose[:50]}"):
                    st.markdown(
                        f"""<div class="schoolops-card">
                        <div class="schoolops-kv"><span class="k">연간 시기</span><br>
                            <span class="v">{html.escape(note.yearly_timing)}</span></div>
                        <div class="schoolops-kv"><span class="k">추진 절차</span><br>
                            <span class="v" style="white-space:pre-line">{html.escape(note.procedure or '기록 없음')}</span></div>
                        <div class="schoolops-kv"><span class="k">유의사항</span><br>
                            <span class="v" style="white-space:pre-line">{html.escape(note.caution_points)}</span></div>
                        <div class="schoolops-kv"><span class="k">내년 팁</span><br>
                            <span class="v">{html.escape(note.next_year_tips)}</span></div>
                        <div class="schoolops-kv"><span class="k">관련 파일</span><br>
                            <span class="schoolops-file-path">{html.escape(note.related_files)}</span></div>
                        <div class="schoolops-muted" style="margin-top:.4rem">
                            저장일: {note.created_at[:10] if note.created_at else '-'}</div>
                        </div>""",
                        unsafe_allow_html=True,
                    )


def page_settings() -> None:
    page_header("설정 / 안전", "개인정보 보호 원칙, AI 사용 정책, 데이터 초기화를 관리합니다.")
    privacy_banner()

    st.markdown('<div class="schoolops-section-title">AI(외부 API) 정책</div>', unsafe_allow_html=True)
    st.markdown(
        f"""<div class="schoolops-card">
        <p>• API 키 감지 여부: <b>{'있음' if CONFIG.ai_available else '없음'}</b></p>
        <p>• 키가 없어도 규칙 기반 분석으로 모든 기능이 동작합니다.</p>
        <p>• 외부 전송은 교사의 <b>명시적 동의</b>가 있어야만 가능하며, 전송 전 개인정보가 마스킹됩니다.</p>
        <p>• 본 MVP는 안전을 위해 실제 외부 업로드를 구현하지 않았습니다(원문 자동 전송 없음).</p>
        </div>""",
        unsafe_allow_html=True,
    )

    st.markdown('<div class="schoolops-section-title">스캔 PDF OCR (로컬)</div>', unsafe_allow_html=True)
    ocr_ok, ocr_msg = extractors.ocr_availability()
    st.markdown(
        f"""<div class="schoolops-card">
        <p>• OCR 상태: <b>{'사용 가능' if ocr_ok else '미설치'}</b></p>
        <p>• {html.escape(ocr_msg)}</p>
        <p>• 텍스트가 없는 스캔본 PDF를 자동 감지해 <b>기기 내에서만</b> OCR합니다.
        이미지·텍스트가 외부로 전송되지 않습니다.</p>
        <p>• 설치: <span class="schoolops-file-path">pip install pymupdf pytesseract pillow</span>
        + Tesseract(한국어팩) 설치.</p>
        </div>""",
        unsafe_allow_html=True,
    )

    st.markdown('<div class="schoolops-section-title">개인정보 점검 도구</div>', unsafe_allow_html=True)
    sample_text = st.text_area("텍스트를 붙여넣어 개인정보 패턴을 점검(로컬에서만 처리)", height=120)
    if st.button("개인정보 패턴 점검", key="privacy_check"):
        finding = privacy_utils.scan(sample_text)
        if finding.has_privacy:
            st.markdown(f'<div class="schoolops-warning">⚠ {html.escape(finding.summary())}</div>',
                        unsafe_allow_html=True)
            st.text(privacy_utils.redact(sample_text)[:500])
        else:
            st.success("개인정보 의심 패턴이 발견되지 않았습니다.")

    st.markdown('<div class="schoolops-section-title">학습된 추출 규칙</div>', unsafe_allow_html=True)
    rules = learning_service.learned_summary()
    st.markdown(
        f'<div class="schoolops-muted">교사 수정으로 학습된 규칙 {len(rules)}건 — '
        '같은 키워드의 공문에 담당·업무유형을 자동 적용합니다. 모두 로컬 저장입니다.</div>',
        unsafe_allow_html=True)
    if rules:
        field_ko = {"owner": "담당", "category": "업무유형"}
        st.dataframe(
            [{
                "필드": field_ko.get(r["field"], r["field"]),
                "트리거 키워드": r["trigger"],
                "적용 값": r["value"],
                "강화 횟수": r["hits"],
            } for r in rules],
            use_container_width=True, hide_index=True,
        )
        if st.button("학습 규칙 모두 삭제", key="reset_rules"):
            db.reset_learned_rules()
            st.success("학습 규칙을 초기화했습니다.")
            st.rerun()

    st.markdown('<div class="schoolops-section-title">데이터 초기화</div>', unsafe_allow_html=True)
    st.markdown('<div class="schoolops-muted">분석된 문서·업무·산출 기록을 삭제합니다(학습 규칙은 유지).</div>',
                unsafe_allow_html=True)
    if st.button("모든 분석 데이터 삭제", key="reset_db"):
        db.reset_db()
        for k in list(st.session_state.keys()):
            del st.session_state[k]
        st.success("초기화했습니다(학습 규칙은 유지됨).")
        st.rerun()


# --------------------------------------------------------------------------
# Sidebar navigation
# --------------------------------------------------------------------------
PAGES = {
    "오늘의 업무": page_today,
    "공문 분석": page_notice_analysis,
    "받은 문서함": page_inbox,
    "업무 카드": page_task_cards,
    "캘린더 / D-Day": page_calendar,
    "주간 브리핑": page_weekly_brief,
    "문서 초안": page_drafts,
    "작년 문서 찾기": page_find_last_year,
    "인수인계": page_handover,
    "설정 / 안전": page_settings,
}


def main() -> None:
    with st.sidebar:
        st.markdown('<div class="schoolops-sidebar-brand">📄 공문비서 1.0</div>',
                    unsafe_allow_html=True)
        st.markdown('<div style="opacity:.7;font-size:.8rem;margin-bottom:1rem">'
                    'SchoolOps Copilot MVP</div>', unsafe_allow_html=True)
        choice = st.radio("메뉴", list(PAGES.keys()), label_visibility="collapsed")
        st.markdown("---")
        st.markdown('<div style="font-size:.75rem;opacity:.7">로컬 우선 · 개인정보 보호 · '
                    '교사 최종 검토 원칙</div>', unsafe_allow_html=True)

    PAGES[choice]()


if __name__ == "__main__":
    main()
