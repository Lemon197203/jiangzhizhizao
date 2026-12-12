"""界面冒烟测试：用 Streamlit AppTest 跑通「识别 → 确认 → 检索 → 生成 → 校验」主流程。"""

from __future__ import annotations

import sys
from pathlib import Path

from streamlit.testing.v1 import AppTest

import backend

APP = Path(__file__).resolve().parent / "app.py"


def test_flow() -> None:
    at = AppTest.from_file(str(APP), default_timeout=60)
    at.run()
    assert not at.exception, f"首页渲染异常：{at.exception}"

    features = backend.parse_drawing(
        None, "", offline=True, material="6061铝合金", equipment="三轴加工中心"
    )
    at.session_state["parsed"] = features
    at.session_state["offline"] = True
    at.run()
    assert not at.exception, f"识别结果渲染异常：{at.exception}"

    submits = [b for b in at.button if "确认并生成程序单" in str(b.label)]
    assert submits, "未找到「确认并生成程序单」按钮"
    submits[0].click().run()
    assert not at.exception, f"确认后渲染异常：{at.exception}"

    result = at.session_state["result"]
    assert result, "确认后应生成结果"
    assert result["sheet"], "程序单不应为空"
    assert result["matches"] and result["matches"][0]["编号"] == "JZ-001"
    assert result["report"]["warnings"], "缺失项应产生校验提示"

    labels = [str(w.value) for w in at.warning]
    assert any("缺失" in text or "未知" in text or "为空" in text for text in labels), (
        f"界面应展示校验提示，实际：{labels}"
    )
    assert any("表面粗糙度" in text for text in labels), "图纸缺失项应出现在校验提示中"


def main() -> int:
    try:
        test_flow()
    except AssertionError as exc:
        print(f"FAIL test_flow: {exc}")
        return 1
    print("PASS test_flow")
    print("\n1/1 通过")
    return 0


if __name__ == "__main__":
    sys.exit(main())
