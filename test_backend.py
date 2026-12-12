"""基础测试：不依赖网络与 API 密钥，验证四个后端函数与 CSV 输出。"""

from __future__ import annotations

import sys

import backend


def test_load_cases() -> None:
    cases = backend.load_cases()
    assert len(cases) >= 3, "cases.json 至少需要 3 条案例"
    ids = [c["编号"] for c in cases]
    assert len(ids) == len(set(ids)), "案例编号不得重复"
    for case in cases:
        assert "模拟" in case.get("来源", ""), "演示案例必须明确标注模拟来源"


def test_offline_parse() -> None:
    features = backend.parse_drawing(None, "", offline=True, material="6061铝合金", equipment="三轴加工中心")
    for key in ("零件类型", "材料", "尺寸", "特征", "缺失项"):
        assert key in features, f"缺少字段 {key}"
    assert features["材料"] == "6061铝合金"
    assert "模拟" in features["来源"], "离线结果必须标注模拟来源"


def test_search_hits() -> None:
    features = backend.parse_drawing(None, "", offline=True, material="6061铝合金", equipment="三轴加工中心")
    matches, msg = backend.search_cases(features)
    assert matches, f"应命中案例，实际：{msg}"
    assert matches[0]["编号"] == "JZ-001", f"最相似案例应为 JZ-001，实际 {matches[0]['编号']}"
    assert len(matches) <= 2, "最多返回 2 条匹配"
    assert matches[0]["匹配理由"], "必须给出匹配理由"


def test_generate_and_validate() -> None:
    features = backend.parse_drawing(None, "", offline=True, material="6061铝合金", equipment="三轴加工中心")
    matches, _ = backend.search_cases(features)
    rows, note = backend.generate_sheet(features, matches, offline=True)
    assert rows, "程序单不应为空"
    for row in rows:
        assert set(row) == set(backend.SHEET_COLUMNS), "工序行字段必须与 CSV 列一致"
        assert row["工序编号"] and row["加工内容"] and row["待核验事项"]
    assert "G 代码" in note or "切削参数" in note

    report = backend.validate_sheet(rows, backend.load_cases())
    assert "warnings" in report and "审核提示" in report
    assert report["审核提示"], "必须提示待专业人员审核"


def test_invalid_case_reference() -> None:
    rows = [
        {
            "工序编号": "10",
            "加工内容": "下料",
            "参考案例": "JZ-999",
            "待核验事项": "毛坯余量待确认",
        }
    ]
    report = backend.validate_sheet(rows, backend.load_cases())
    joined = " ".join(report["warnings"])
    assert "JZ-999" in joined and "不在案例库" in joined, "必须报出引用了不存在的案例"


def test_holes_not_from_dimensions() -> None:
    features = backend.parse_drawing(None, "", offline=True, material="6061铝合金", equipment="三轴加工中心")
    matches, _ = backend.search_cases(features)
    rows, _ = backend.generate_sheet(features, matches, offline=True)
    text = " ".join(row["加工内容"] for row in rows)
    assert "4 × Ø12" in text, f"应识别出 4 × Ø12 通孔，实际：{text}"
    assert "Ø150" not in text and "Ø40" not in text, "不得把板尺寸/台阶尺寸误识别为孔径"


def test_search_ranks_same_material_board_first() -> None:
    features = backend.parse_drawing(None, "", offline=True, material="6061铝合金", equipment="三轴加工中心")
    matches, _ = backend.search_cases(features)
    assert [m["编号"] for m in matches] == ["JZ-001", "JZ-003"], (
        f"最相似应为 JZ-001（同材料同尺寸同孔），实际 {[m['编号'] for m in matches]}"
    )
    assert matches[0]["匹配分"] > matches[1]["匹配分"], "同材料案例的排序应有区分度"


def test_csv_bytes() -> None:
    features = backend.parse_drawing(None, "", offline=True, material="6061铝合金", equipment="三轴加工中心")
    matches, _ = backend.search_cases(features)
    rows, _ = backend.generate_sheet(features, matches, offline=True)
    data = backend.to_csv_bytes(rows)
    assert data.startswith(b"\xef\xbb\xbf"), "CSV 必须带 UTF-8 BOM，便于 Excel 打开"
    text = data.decode("utf-8-sig")
    assert text.splitlines()[0] == "工序编号,加工内容,参考案例,待核验事项"


def main() -> int:
    tests = [v for k, v in sorted(globals().items()) if k.startswith("test_") and callable(v)]
    failed = 0
    for test in tests:
        try:
            test()
        except AssertionError as exc:
            failed += 1
            print(f"FAIL {test.__name__}: {exc}")
        else:
            print(f"PASS {test.__name__}")
    print(f"\n{len(tests) - failed}/{len(tests)} 通过")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
