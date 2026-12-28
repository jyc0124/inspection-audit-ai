"""시설물 점검 후속조치 누락 검증 AI — V1 Streamlit 앱.

실행: streamlit run app.py
"""
from __future__ import annotations

import datetime as dt
from pathlib import Path
from typing import Dict, List

import pandas as pd
import streamlit as st

from core.engine import (
    VERDICT_CONFIRMED,
    VERDICT_OK,
    VERDICT_SEARCH,
    analyze_rows,
    build_results,
    code_breakdown,
    owner_breakdown,
    summarize,
)
from core.loader import load_table, standardize
from core.report import (
    findings_dataframe,
    owner_requests,
    owner_requests_excel,
    results_to_excel,
)
from core.schema import REQUIRED_COLUMNS, is_blank

BASE = Path(__file__).parent
SAMPLE_PATH = BASE / "data" / "sample_inspection.xlsx"
GROUND_TRUTH_PATH = BASE / "data" / "ground_truth.csv"

st.set_page_config(page_title="시설물 점검 후속조치 누락 검증 AI", layout="wide")


@st.cache_data(show_spinner=False)
def _load_sample() -> pd.DataFrame:
    return load_table(SAMPLE_PATH)


@st.cache_data(show_spinner=False)
def _load_ground_truth() -> pd.DataFrame:
    return pd.read_csv(GROUND_TRUTH_PATH, dtype=str).fillna("")


def highlight_terms(text: str, terms: List[str]) -> str:
    """매칭된 신호어를 굵게 표시(마크다운용)."""
    if not terms or not text:
        return text
    out = text
    for t in sorted(set(terms), key=len, reverse=True):
        if t and t in out:
            out = out.replace(t, f"**{t}**")
    return out


def evaluate(found: List[dict], results: pd.DataFrame) -> dict:
    """정답 라벨과 대조해 탐지율(recall)·정밀도(precision) 계산."""
    if not GROUND_TRUTH_PATH.exists():
        return {}
    gt = _load_ground_truth()
    exp_by_id: Dict[str, set] = {}
    for _, r in gt.iterrows():
        codes = {c for c in str(r["expected_codes"]).split("|") if c}
        exp_by_id[str(r["점검ID"])] = codes

    det_by_id: Dict[str, set] = {}
    for f in found:
        det_by_id.setdefault(f["row_id"], set()).add(f["code"])

    tp = sum(len(exp_by_id.get(k, set()) & det_by_id.get(k, set())) for k in set(exp_by_id) | set(det_by_id))
    n_exp = sum(len(v) for v in exp_by_id.values())
    n_det = len(found)

    exp_verdict = dict(zip(gt["점검ID"], gt["expected_verdict"]))
    verdict_ok = sum(
        1 for rid, v in exp_verdict.items()
        if str(results.loc[results["점검ID"] == rid, "판정"].iloc[0]) == v
    ) if not results.empty else 0

    return {
        "tp": tp, "n_exp": n_exp, "n_det": n_det,
        "recall": tp / n_exp if n_exp else 1.0,
        "precision": tp / n_det if n_det else 1.0,
        "verdict_match": verdict_ok, "verdict_total": len(exp_verdict),
    }


# ---------------------------------------------------------------------------
# 사이드바: 입력
# ---------------------------------------------------------------------------
with st.sidebar:
    st.header("1. 입력")
    uploaded = st.file_uploader("점검 결과 엑셀 (.xlsx / .csv)", type=["xlsx", "csv"])
    today = st.date_input("기준일 (기한 초과 판정)", value=dt.date.today(), format="YYYY-MM-DD")
    st.caption("샘플 데이터가 기본으로 로드됩니다. 파일을 올리면 해당 파일을 검사합니다.")
    st.divider()
    st.header("2. 판별 방식")
    st.markdown(
        "- **규칙 엔진** — 기한·증빙·담당자·상태값 (로컬)\n"
        "- **의미 분석 T1** — 한국어 점검 용어 사전 기반 문장 모순 탐지 (로컬, 외부 API 불필요)\n"
        "- V2에서 로컬 임베딩/로컬 LLM(어댑터)으로 확장 예정"
    )

# ---------------------------------------------------------------------------
# 데이터 로드·분석
# ---------------------------------------------------------------------------
if uploaded is not None:
    try:
        raw_df = load_table(uploaded)
        data_name = uploaded.name
    except Exception as e:  # pragma: no cover
        st.error(f"파일을 읽지 못했습니다: {e}")
        st.stop()
else:
    if not SAMPLE_PATH.exists():
        st.error("샘플 데이터가 없습니다. `python scripts/make_sample_data.py`를 먼저 실행해 주세요.")
        st.stop()
    raw_df = _load_sample()
    data_name = "샘플 데이터 (sample_inspection.xlsx)"

df, mapping = standardize(raw_df)
findings = analyze_rows(df, today)
results = build_results(df, findings)
summary = summarize(results, findings)

st.title("시설물 점검 후속조치 누락 검증 AI")
st.caption(
    f"데이터: **{data_name}** · {len(df)}행 · 기준일 {today.isoformat()}  \n"
    "규칙(기한·증빙·공란)은 확정 누락으로, 문장 의미의 모순은 **검토 필요**로 표시합니다."
)

with st.expander("컬럼 자동 매핑 결과 보기"):
    map_rows = [{"원본 컬럼": k, "표준 컬럼": v} for k, v in mapping.items()]
    st.dataframe(pd.DataFrame(map_rows), hide_index=True, width="stretch")
    missing = [c for c in REQUIRED_COLUMNS if df[c].replace("", pd.NA).isna().all()]
    if missing:
        st.warning("다음 필수 컬럼을 찾지 못했습니다: " + ", ".join(missing))

tab_dash, tab_list, tab_export = st.tabs(["📊 대시보드", "📋 검토 필요 목록", "📤 내보내기"])

# ---------------------------------------------------------------------------
# 탭1: 대시보드
# ---------------------------------------------------------------------------
with tab_dash:
    c1, c2, c3, c4, c5 = st.columns(5)
    c1.metric("전체 점검", summary["total"])
    c2.metric("정상", summary["ok"])
    c3.metric("검토 필요 (AI 의미 분석)", summary["search"])
    c4.metric("확정 누락 (규칙 위반)", summary["confirmed"])
    c5.metric("기한 초과", summary["overdue"])
    st.caption(
        "행 단위 판정은 우선순위(검토 필요 > 확정 누락 > 정상)로 분류합니다. "
        "같은 행이 규칙 위반과 의미 모순을 함께 가질 수 있으며, 상세 내역은 목록 탭에서 확인할 수 있습니다."
    )

    left, right = st.columns(2)
    with left:
        st.subheader("유형별 건수")
        bd = code_breakdown(findings)
        if bd.empty:
            st.info("탐지된 항목이 없습니다.")
        else:
            st.bar_chart(bd.set_index("유형")["건수"])
            st.dataframe(bd, hide_index=True, width="stretch")
    with right:
        st.subheader("담당자별 보완 필요")
        ob = owner_breakdown(results)
        if ob.empty:
            st.info("보완 필요 항목이 없습니다.")
        else:
            st.bar_chart(ob.set_index("담당자")["보완 필요"])
            st.dataframe(ob, hide_index=True, width="stretch")

    # 정답 대조
    if GROUND_TRUTH_PATH.exists():
        st.divider()
        st.subheader("정답 라벨 대조 (샘플 기준)")
        ev = evaluate(findings, results)
        e1, e2, e3, e4 = st.columns(4)
        e1.metric("탐지율 (Recall)", f"{ev['recall']*100:.0f}%", f"{ev['tp']}/{ev['n_exp']}")
        e2.metric("정밀도 (Precision)", f"{ev['precision']*100:.0f}%", f"{ev['tp']}/{ev['n_det']}")
        e3.metric("행 판정 일치", f"{ev['verdict_match']}/{ev['verdict_total']}")
        e4.metric("탐지 건수", ev["n_det"])
        st.caption("샘플 데이터에 부여한 기대 판정(ground_truth.csv)과 실행 결과를 비교한 값입니다.")

# ---------------------------------------------------------------------------
# 탭2: 검토 필요 목록 + 상세 카드
# ---------------------------------------------------------------------------
with tab_list:
    f1, f2, f3 = st.columns([2, 2, 1])
    verdict_options = [VERDICT_SEARCH, VERDICT_CONFIRMED, VERDICT_OK]
    sel_verdict = f1.multiselect("판정 필터", verdict_options, default=[VERDICT_SEARCH, VERDICT_CONFIRMED])
    owners = [o for o in results["담당자"].unique() if str(o).strip()]
    sel_owner = f2.selectbox("담당자", ["전체"] + owners)
    only_issue = f3.checkbox("보완 필요만", value=True)

    view = results.copy()
    if only_issue:
        view = view[view["판정"] != VERDICT_OK]
    if sel_verdict:
        view = view[view["판정"].isin(sel_verdict)]
    if sel_owner != "전체":
        view = view[view["담당자"] == sel_owner]

    # 위험도 정렬(상→중→하)
    order = {"상": 0, "중": 1, "하": 2, "-": 3}
    view["_ord"] = view["위험도"].map(order).fillna(9)
    view = view.sort_values(["_ord", "점검ID"]).drop(columns=["_ord"])

    st.dataframe(
        view[["점검ID", "판정", "위험도", "유형", "시설구분", "점검대상", "점검내용", "조치상태", "조치내용", "담당자", "조치기한", "증빙사진"]],
        hide_index=True,
        width="stretch",
    )

    if view.empty:
        st.info("조건에 맞는 항목이 없습니다.")
    else:
        st.divider()
        st.subheader("항목 상세")
        options = [f"{r['점검ID']} · {r['점검대상']} · {r['판정']}" for _, r in view.iterrows()]
        selected_label = st.selectbox("상세로 볼 항목", options)
        sel_id = selected_label.split(" · ")[0]
        row = view[view["점검ID"] == sel_id].iloc[0]
        rfindings = [f for f in findings if f["row_id"] == sel_id]

        st.markdown(f"### {row['점검ID']} — {row['점검대상']}")
        st.markdown(
            f"**판정:** `{row['판정']}` · **위험도:** `{row['위험도']}` · "
            f"**담당자:** {row['담당자'] or '(미지정)'} · **시설:** {row['시설구분']}"
        )

        # 원문
        st.markdown(
            f"- **점검 내용:** {row['점검내용']}\n"
            f"- **조치 상태:** {row['조치상태']} \n"
            f"- **조치 내용:** {row['조치내용']} \n"
            f"- **조치 기한:** {row['조치기한'] or '(미입력)'} · **증빙 사진:** {row['증빙사진'] or '(미입력)'}"
        )

        # finding 카드
        for f in rfindings:
            badge = "검토 필요" if f["verdict"] == "검토" else "확정 누락"
            with st.container(border=True):
                st.markdown(f"**[{f['code']}] {f['title']}** — `{badge}` / 위험도 `{f['severity']}` / 신뢰도 `{f['confidence']:.2f}`")
                if f.get("matched_terms"):
                    st.markdown(f"- 원문 인용: {highlight_terms(row['조치내용'], f['matched_terms'])}")
                st.markdown(f"- 근거: {f['evidence']}")
                st.markdown(f"- 판단 이유: {f['reason']}")
                st.markdown(f"- **담당자 확인 질문:** {f['question']}")

# ---------------------------------------------------------------------------
# 탭3: 내보내기
# ---------------------------------------------------------------------------
with tab_export:
    st.subheader("결과 내보내기")
    e1, e2, e3 = st.columns(3)
    with e1:
        st.download_button(
            "⬇️ 행별 판정 + 근거 상세 (xlsx)",
            data=results_to_excel(results, findings),
            file_name="점검_누락검증_결과.xlsx",
            mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        )
    with e2:
        st.download_button(
            "⬇️ 판정 근거 상세 (csv)",
            data=findings_dataframe(findings).to_csv(index=False).encode("utf-8-sig"),
            file_name="점검_판정근거_상세.csv",
            mime="text/csv",
        )
    with e3:
        st.download_button(
            "⬇️ 담당자별 보완 요청서 (xlsx)",
            data=owner_requests_excel(results, findings),
            file_name="점검_보완요청서.xlsx",
            mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        )

    st.divider()
    st.subheader("담당자별 보완 요청 문구 (미리보기)")
    reqs = owner_requests(results, findings)
    if not reqs:
        st.info("보완 요청할 항목이 없습니다.")
    for owner, lines in reqs.items():
        with st.expander(f"담당자: {owner}", expanded=True):
            st.code("\n".join(lines), language=None)