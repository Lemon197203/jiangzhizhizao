"""匠知智造 · CNC 智能辅助编程 Demo —— Streamlit 单页应用。

流程：上传图纸 → 识图 → 人工确认/补充 → 本地案例检索 → 程序单草稿 → 规则校验 → CSV 下载。
所有结果来自 backend.py 的真实函数返回；离线模式使用预置模拟特征，并在界面显著标注。
"""

from __future__ import annotations

import os
from pathlib import Path

import streamlit as st
from dotenv import load_dotenv

import backend

BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env", override=False)

st.set_page_config(
    page_title="匠知智造 · CNC 辅助编程 Demo",
    page_icon="🛠️",
    layout="wide",
)

st.markdown(
    """
    <style>
    .stApp { background: #ffffff; }
    .jz-header { border-bottom: 2px solid #1f2937; padding-bottom: .55rem; margin-bottom: .9rem; }
    .jz-title { font-size: 1.55rem; font-weight: 700; color: #111827; letter-spacing: .02em; }
    .jz-sub { color: #4b5563; font-size: .84rem; margin-top: .25rem; }
    .jz-badge { display: inline-block; padding: .12rem .5rem; border: 1px solid #b45309; color: #b45309;
                border-radius: .3rem; font-size: .74rem; }
    .jz-step { color: #374151; font-size: .86rem; }
    #MainMenu, [data-testid="stToolbar"], [data-testid="stDecoration"], footer { display: none !important; }
    </style>
    """,
    unsafe_allow_html=True,
)

MATERIALS = ["6061铝合金", "Q235钢", "304不锈钢", "未知/待确认"]
EQUIPMENTS = ["三轴加工中心", "四轴加工中心", "未知/待确认"]

API_KEY = os.getenv("API_KEY", "").strip()
MODEL_NAME = os.getenv("MODEL_NAME", "").strip()
BASE_URL = os.getenv("BASE_URL", "").strip()
HAS_API = bool(API_KEY and MODEL_NAME)
CONFIG = {"api_key": API_KEY, "model": MODEL_NAME, "base_url": BASE_URL}

st.session_state.setdefault("parsed", None)
st.session_state.setdefault("result", None)
st.session_state.setdefault("log", [])
st.session_state.setdefault("offline", not HAS_API)
st.session_state.setdefault("material", MATERIALS[0])
st.session_state.setdefault("file_name", "")


def run_pipeline(features: dict, offline: bool) -> None:
    """识图确认后执行：案例检索 → 草稿生成 → 规则校验。"""
    cases = backend.load_cases()
    log = st.session_state["log"]

    matches, match_msg = backend.search_cases(features, cases)
    log.append(f"② 案例检索：命中 {len(matches)} 条" + (f"（{match_msg}）" if match_msg else ""))

    rows, gen_note = backend.generate_sheet(features, matches, offline=offline, config=CONFIG)
    log.append(f"③ 程序单草稿：{len(rows)} 道工序 · {gen_note}")

    report = backend.validate_sheet(rows, cases, features)
    log.append(f"④ 规则校验：{len(report['warnings'])} 条提示")

    st.session_state["result"] = {
        "features": features,
        "matches": matches,
        "match_msg": match_msg,
        "sheet": rows,
        "gen_note": gen_note,
        "report": report,
    }


st.markdown(
    '<div class="jz-header">'
    '<div class="jz-title">匠知智造 · CNC 智能辅助编程</div>'
    '<div class="jz-sub">上传图纸 → 识别特征 → 人工确认 → 检索历史案例 → 程序单草稿 → 下载 CSV</div>'
    "</div>",
    unsafe_allow_html=True,
)

left, right = st.columns([1, 2], gap="large")

# --------------------------------------------------------------------------- #
# 左栏：任务输入
# --------------------------------------------------------------------------- #
with left:
    st.markdown("#### 任务输入")

    uploaded = st.file_uploader(
        "上传图纸（PNG / JPG）",
        type=["png", "jpg", "jpeg"],
        help="演示可用 samples/sample_board_part.png",
    )
    if uploaded is not None:
        st.image(uploaded, caption=f"图纸预览 · {uploaded.name}", width="stretch")

    material_sel = st.selectbox("材料（人工确认）", MATERIALS, index=0)
    equipment_sel = st.selectbox("设备（人工确认）", EQUIPMENTS, index=0)

    if HAS_API:
        offline = st.toggle("离线演示模式（不调用模型）", value=st.session_state["offline"])
    else:
        offline = st.toggle(
            "离线演示模式（不调用模型）",
            value=True,
            disabled=True,
            help="未配置 API_KEY，仅可使用离线模拟模式。",
        )
        st.caption("未配置 API_KEY：仅可离线演示，界面会标注“模拟数据／非实时 AI 识图”。")

    analyze = st.button("开始分析", type="primary", width="stretch")

    if analyze:
        if uploaded is None:
            st.warning("请先上传图纸（PNG/JPG）。演示可用 samples/sample_board_part.png。")
        else:
            st.session_state["log"] = []
            st.session_state["result"] = None
            st.session_state["offline"] = offline
            st.session_state["material"] = material_sel
            st.session_state["file_name"] = uploaded.name
            with st.spinner("正在解析图纸…"):
                try:
                    features = backend.parse_drawing(
                        uploaded.getvalue(),
                        uploaded.name,
                        offline=offline,
                        config=CONFIG,
                        material=material_sel,
                        equipment=equipment_sel,
                    )
                except Exception as exc:  # 清晰报错，不假装成功
                    st.session_state["parsed"] = None
                    st.error(f"识图失败：{exc}")
                else:
                    st.session_state["parsed"] = features
                    mode_text = "离线预置模拟特征" if offline else f"视觉模型（{features.get('来源', '')}）"
                    st.session_state["log"].append(f"① 图纸识别完成 · {mode_text}")

# --------------------------------------------------------------------------- #
# 右栏：任务结果
# --------------------------------------------------------------------------- #
with right:
    parsed = st.session_state.get("parsed")
    result = st.session_state.get("result")
    offline_mode = st.session_state.get("offline", True)

    if parsed is None:
        st.markdown("#### 任务结果")
        st.info("上传图纸并点击「开始分析」，识别结果会显示在这里。")
        st.markdown(
            '<div class="jz-step">① 图纸识别：材料、尺寸、特征、缺失项<br>'
            "② 相似案例：案例编号、匹配理由<br>"
            "③ 程序单草稿：工序、内容、参考依据<br>"
            "④ 校验提示：缺失项、待专业人员审核</div>",
            unsafe_allow_html=True,
        )
    else:
        st.markdown("#### ① 图纸识别")
        if offline_mode:
            st.markdown(
                '<span class="jz-badge">模拟数据／非实时 AI 识图</span>',
                unsafe_allow_html=True,
            )
        st.caption(f"来源：{parsed.get('来源', '未知')} · 设备（人工确认）：{parsed.get('设备', '未知')}")

        with st.form("confirm_form", clear_on_submit=False):
            col_a, col_b = st.columns(2)
            part_type = col_a.text_input("零件类型", value=str(parsed.get("零件类型", "未知")))
            material = col_b.text_input("材料", value=str(parsed.get("材料", "未知")))
            dims = st.text_input("尺寸", value=str(parsed.get("尺寸", "未知")))
            feats_text = st.text_area(
                "加工特征（每行一条，可人工补充）",
                value="\n".join(parsed.get("特征", [])),
                height=130,
            )
            miss_text = st.text_area(
                "缺失项（每行一条）",
                value="\n".join(parsed.get("缺失项", [])),
                height=120,
            )
            confirmed = st.form_submit_button("确认并生成程序单", type="primary", width="stretch")

        if confirmed:
            updated = dict(parsed)
            updated["零件类型"] = part_type.strip() or "未知"
            updated["材料"] = material.strip() or "未知"
            updated["尺寸"] = dims.strip() or "未知"
            updated["特征"] = [line.strip() for line in feats_text.splitlines() if line.strip()]
            updated["缺失项"] = [line.strip() for line in miss_text.splitlines() if line.strip()]
            st.session_state["parsed"] = updated
            st.session_state["log"].append("① 人工确认/补充特征")
            try:
                with st.spinner("检索案例并生成程序单…"):
                    run_pipeline(updated, offline_mode)
            except Exception as exc:
                st.error(f"生成失败：{exc}")
            else:
                st.rerun()

        if result:
            features = result["features"]

            st.markdown("#### ② 相似案例")
            if result["matches"]:
                for match in result["matches"]:
                    case = match["案例"]
                    st.markdown(f"**{match['编号']}** · 匹配分 {match['匹配分']}")
                    st.caption(
                        f"匹配理由：{match['匹配理由']} ｜ 材料：{case.get('材料', '未知')} ｜ "
                        f"{case.get('历史工序描述', '')}"
                    )
            else:
                st.info(result["match_msg"] or "未找到相似案例")

            st.markdown("#### ③ 程序单草稿")
            st.dataframe(
                [dict(row) for row in result["sheet"]],
                width="stretch",
                hide_index=True,
            )
            st.caption(
                f"共 {len(result['sheet'])} 道工序 · {result['gen_note']} · 参考案例："
                f"{result['matches'][0]['编号'] if result['matches'] else '无匹配案例'}"
            )
            st.download_button(
                "下载 CSV 程序单",
                data=backend.to_csv_bytes(result["sheet"]),
                file_name="匠知_程序单_草稿.csv",
                mime="text/csv",
                width="stretch",
            )

            st.markdown("#### ④ 校验提示")
            report = result["report"]
            if report["warnings"]:
                for warning in report["warnings"]:
                    st.warning(warning)
            else:
                st.success("必填字段、案例引用与未知项检查均通过（仍需人工审核）。")
            for note in report["审核提示"]:
                st.caption(f"· {note}")

    if st.session_state["log"]:
        with st.expander("执行日志（实际运行记录）", expanded=False):
            for line in st.session_state["log"]:
                st.text(line)
