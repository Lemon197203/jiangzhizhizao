"""匠知智造 CNC 智能辅助编程 Demo —— 后端最小实现。

只实现文档要求的四个函数：parse_drawing / search_cases / generate_sheet / validate_sheet。
所有结果均来自真实函数返回；离线演示模式使用预置模拟特征，并由界面显著标注“模拟数据／非实时 AI 识图”。
本模块不生成可直接运行的 G 代码，也不给出具体切削参数。
"""

from __future__ import annotations

import base64
import csv
import io
import json
import re
from pathlib import Path
from typing import Any

BASE_DIR = Path(__file__).resolve().parent
CASES_PATH = BASE_DIR / "cases.json"

SHEET_COLUMNS = ["工序编号", "加工内容", "参考案例", "待核验事项"]
UNKNOWN = "未知"
SIM_SOURCE = "预置模拟特征（非实时 AI 识图）"

# 离线演示模式的预置图纸特征：仅用于验证流程，不代表真实识图结果
MOCK_FEATURES: dict[str, Any] = {
    "零件类型": "板类零件",
    "尺寸": "200 × 150 × 20 mm",
    "特征": [
        "外形轮廓 200×150 mm",
        "板面铣削（板厚 20 mm）",
        "4 × Ø12 通孔",
        "1 处 50×40 台阶（深 5 mm）",
    ],
    "缺失项": [
        "表面粗糙度要求",
        "关键尺寸公差",
        "材料热处理状态",
        "去毛刺/倒角要求",
    ],
}


# --------------------------------------------------------------------------- #
# 案例数据
# --------------------------------------------------------------------------- #
def load_cases(path: str | Path | None = None) -> list[dict[str, Any]]:
    """读取本地历史案例（cases.json）。"""
    p = Path(path) if path else CASES_PATH
    with p.open("r", encoding="utf-8") as f:
        data = json.load(f)
    cases = data.get("cases", data) if isinstance(data, dict) else data
    return [dict(c) for c in cases]


# --------------------------------------------------------------------------- #
# ① 图纸识别
# --------------------------------------------------------------------------- #
def parse_drawing(
    image_bytes: bytes | None,
    filename: str = "",
    *,
    offline: bool = True,
    config: dict[str, Any] | None = None,
    material: str | None = None,
    equipment: str | None = None,
) -> dict[str, Any]:
    """把上传图纸解析为结构化特征。

    离线模式直接返回预置模拟特征；在线模式调用视觉模型，无法确定的字段返回“未知”。
    """
    if offline:
        features = json.loads(json.dumps(MOCK_FEATURES, ensure_ascii=False))
        features["材料"] = material or UNKNOWN
        features["设备"] = equipment or UNKNOWN
        features["来源"] = SIM_SOURCE
        if not features["材料"] or features["材料"] == "未知/待确认":
            features["材料"] = UNKNOWN
            features["缺失项"] = _merge_unique(features["缺失项"], ["材料牌号"])
        return features

    return _parse_with_vision(image_bytes, filename, config or {}, material, equipment)


def _parse_with_vision(
    image_bytes: bytes | None,
    filename: str,
    config: dict[str, Any],
    material: str | None,
    equipment: str | None,
) -> dict[str, Any]:
    if not image_bytes:
        raise ValueError("未收到图纸文件，无法调用视觉模型。")
    api_key = str(config.get("api_key") or "").strip()
    model = str(config.get("model") or "").strip()
    if not api_key or not model:
        raise ValueError("未配置 API_KEY / MODEL_NAME，无法进行真实识图；请改用离线演示模式。")

    try:
        from openai import OpenAI
    except ImportError as exc:  # pragma: no cover
        raise RuntimeError("缺少 openai 依赖，请先安装 requirements.txt。") from exc

    mime = "image/png" if filename.lower().endswith(".png") else "image/jpeg"
    b64 = base64.b64encode(image_bytes).decode("ascii")
    prompt = (
        "你是 CNC 工艺工程师，请从这张零件图纸中提取信息，只输出 JSON，不要输出解释文字。\n"
        "JSON 结构：{\"零件类型\": \"\", \"尺寸\": \"长×宽×厚（含单位）\", "
        "\"特征\": [\"...\"], \"缺失项\": [\"...\"]}\n"
        "要求：看不清或图纸未标注的字段一律写“未知”，不要猜测；尺寸无法确认时写“未知”。"
        "特征用简短中文描述（如“4 × Ø12 通孔”“1 处台阶（深 5 mm）”）。"
        "缺失项列出图纸未标注但加工需要的信息（粗糙度、公差、热处理等）。"
    )
    if material and material != "未知/待确认":
        prompt += f"\n已知材料（人工确认）：{material}。"
    if equipment and equipment != "未知/待确认":
        prompt += f"\n已知设备（人工确认）：{equipment}。"

    client = OpenAI(
        api_key=api_key,
        base_url=str(config.get("base_url") or "").strip() or None,
        timeout=60.0,
    )
    try:
        resp = client.chat.completions.create(
            model=model,
            temperature=0.2,
            messages=[
                {
                    "role": "user",
                    "content": [
                        {"type": "text", "text": prompt},
                        {
                            "type": "image_url",
                            "image_url": {"url": f"data:{mime};base64,{b64}"},
                        },
                    ],
                }
            ],
        )
    except Exception as exc:  # 网络/鉴权/额度异常：清晰报错，不假装成功
        raise RuntimeError(f"视觉模型调用失败：{exc}") from exc

    text = (resp.choices[0].message.content or "").strip()
    data = _extract_json(text)
    if not isinstance(data, dict):
        raise RuntimeError("视觉模型返回内容不是有效的 JSON，请检查模型是否支持结构化输出。")

    features = _normalize_features(data)
    features["材料"] = _pick(features.get("材料"), material)
    features["设备"] = equipment or UNKNOWN
    features["来源"] = f"视觉模型 {model}"
    return features


def _extract_json(text: str) -> Any:
    text = re.sub(r"^```(?:json)?|```$", "", text.strip(), flags=re.MULTILINE).strip()
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        match = re.search(r"\{.*\}", text, flags=re.DOTALL)
        if match:
            try:
                return json.loads(match.group(0))
            except json.JSONDecodeError:
                return None
    return None


def _normalize_features(data: dict[str, Any]) -> dict[str, Any]:
    def as_list(value: Any) -> list[str]:
        if isinstance(value, list):
            return [str(v).strip() for v in value if str(v).strip()]
        if isinstance(value, str) and value.strip():
            return [v.strip() for v in re.split(r"[;；\n、]", value) if v.strip()]
        return []

    features = {
        "零件类型": str(data.get("零件类型") or UNKNOWN).strip() or UNKNOWN,
        "材料": str(data.get("材料") or UNKNOWN).strip() or UNKNOWN,
        "尺寸": str(data.get("尺寸") or UNKNOWN).strip() or UNKNOWN,
        "特征": as_list(data.get("特征")),
        "缺失项": as_list(data.get("缺失项")),
    }
    if not features["特征"]:
        features["特征"] = [UNKNOWN]
        features["缺失项"].append("加工特征未能识别")
    return features


def _pick(value: Any, fallback: str | None) -> str:
    text = str(value or "").strip()
    if text and text != UNKNOWN:
        return text
    return str(fallback or UNKNOWN).strip() or UNKNOWN


def _merge_unique(base: list[str], extra: list[str]) -> list[str]:
    out = list(base)
    for item in extra:
        if item not in out:
            out.append(item)
    return out


# --------------------------------------------------------------------------- #
# ② 相似案例检索
# --------------------------------------------------------------------------- #
DIAM_RE = re.compile(r"[ØøΦφ]\s*(\d+(?:\.\d+)?)")
FEATURE_WORDS = ("通孔", "沉头", "台阶", "槽", "外形轮廓", "板面", "倒角", "螺纹", "镗孔", "铣削")


def _feature_signature(text: str) -> set[str]:
    sig: set[str] = set()
    for m in DIAM_RE.finditer(text):
        sig.add(f"Ø{float(m.group(1)):g}")
    for word in FEATURE_WORDS:
        if word in text:
            sig.add(word)
    return sig


def search_cases(
    features: dict[str, Any],
    cases: list[dict[str, Any]] | None = None,
) -> tuple[list[dict[str, Any]], str]:
    """按材料、零件类型、加工特征重合度检索案例，返回前 2 条及匹配理由。"""
    cases = cases if cases is not None else load_cases()

    material = str(features.get("材料", "") or "")
    part_type = str(features.get("零件类型", "") or "")
    drawing_sig = _feature_signature(" ".join(str(f) for f in features.get("特征", []) or []))

    scored: list[tuple[float, list[str], dict[str, Any]]] = []
    for case in cases:
        score = 0.0
        reasons: list[str] = []

        case_material = str(case.get("材料", "") or "")
        if case_material and (case_material in material or material in case_material):
            score += 3.0
            reasons.append(f"材料一致（{case_material}）")

        case_type = str(case.get("零件类型", "") or "")
        if case_type and case_type == part_type:
            score += 2.0
            reasons.append(f"零件类型一致（{case_type}）")

        case_sig = _feature_signature(" ".join(str(f) for f in case.get("加工特征", []) or []))
        common = sorted(drawing_sig & case_sig)
        if common:
            score += min(5.0, float(len(common)))
            reasons.append("特征重合：" + "、".join(common))

        drawing_dims = set(re.findall(r"\d+(?:\.\d+)?", str(features.get("尺寸", "") or "")))
        case_dims = set(re.findall(r"\d+(?:\.\d+)?", str(case.get("尺寸", "") or "")))
        if drawing_dims and case_dims:
            overlap = drawing_dims & case_dims
            if overlap:
                score += 1.0
                reasons.append("尺寸有重合（" + "、".join(sorted(overlap)) + "）")

        if score > 0:
            scored.append((score, reasons, case))

    scored.sort(key=lambda item: item[0], reverse=True)
    matches = [
        {
            "编号": case.get("编号", "未编号"),
            "匹配分": round(score, 1),
            "匹配理由": "；".join(reasons) or "仅存在弱相关",
            "案例": case,
        }
        for score, reasons, case in scored[:2]
    ]

    if not matches or matches[0]["匹配分"] < 3.0:
        return [], "未找到足够相似的历史案例，请人工补充参考资料"
    return matches, ""


# --------------------------------------------------------------------------- #
# ③ 程序单草稿生成
# --------------------------------------------------------------------------- #
def generate_sheet(
    features: dict[str, Any],
    matches: list[dict[str, Any]],
    *,
    offline: bool = True,
    config: dict[str, Any] | None = None,
) -> tuple[list[dict[str, str]], str]:
    """把人工确认后的特征与真实检索结果组装成结构化工序单草稿。"""
    ref = matches[0]["编号"] if matches else "无匹配案例"

    if offline:
        return _rule_based_sheet(features, ref), "规则化草稿（离线模式，不含 G 代码与切削参数）"

    return _llm_sheet(features, matches, ref, config or {})


def _rule_based_sheet(features: dict[str, Any], ref: str) -> list[dict[str, str]]:
    dims = str(features.get("尺寸") or UNKNOWN)
    feature_list = [str(f) for f in features.get("特征", []) or []]
    text = "；".join(feature_list) or "无"

    rows: list[dict[str, str]] = []
    seq = 10

    def add(content: str, verify: str) -> None:
        nonlocal seq
        rows.append(
            {
                "工序编号": f"{seq:02d}",
                "加工内容": content,
                "参考案例": ref,
                "待核验事项": verify,
            }
        )
        seq += 10

    add(f"下料：按 {dims} 备料，留装夹与加工余量", "毛坯规格与余量未在图纸标注，需工艺员确认")
    if any(k in text for k in ("铣", "板面", "平面")):
        add("铣削基准面：加工底面与顶面作为定位基准", "装夹方式与切削参数未确定")
    if "外形轮廓" in text:
        add("铣外形轮廓：按图纸轮廓加工至名义尺寸", "外形尺寸公差与圆角未标注")
    for dia, count in _holes(text):
        add(
            f"钻 {count} × Ø{dia} 通孔（按精度要求确定钻—扩—铰）",
            "孔径公差、位置度与孔口倒角未取得",
        )
    if "沉头" in text:
        add("锪沉头孔：按图纸沉头角度与深度加工", "沉头角度/深度未标注")
    if "台阶" in text:
        add("铣台阶：按图纸台阶轮廓粗加工后精加工", "台阶深度公差与清角半径待确认")
    if "槽" in text:
        add("铣槽：按图纸槽宽与深度加工", "槽宽公差与槽底圆角待确认")
    add("去毛刺、倒角：全周去锐边", "倒角规格未标注")
    add("检验：按图纸标注尺寸与技术要求检验", "检验项目与抽样比例待质量部门确认")
    return rows


def _holes(text: str) -> list[tuple[str, int]]:
    """只识别带直径符号的孔标注（如 4 × Ø12 通孔），避免把 200×150 的板尺寸当成孔。"""
    found: list[tuple[str, int]] = []
    seen: set[tuple[str, int]] = set()
    for m in re.finditer(r"(\d+)\s*[×xX]\s*[ØøΦφ]\s*(\d+(?:\.\d+)?)", text):
        item = (f"{float(m.group(2)):g}", int(m.group(1)))
        if item not in seen:
            seen.add(item)
            found.append(item)
    return found


def _llm_sheet(
    features: dict[str, Any],
    matches: list[dict[str, Any]],
    ref: str,
    config: dict[str, Any],
) -> tuple[list[dict[str, str]], str]:
    api_key = str(config.get("api_key") or "").strip()
    model = str(config.get("model") or "").strip()
    if not api_key or not model:
        raise ValueError("未配置 API_KEY / MODEL_NAME，无法调用模型生成草稿；请改用离线模式。")

    from openai import OpenAI

    payload = {
        "零件类型": features.get("零件类型"),
        "材料": features.get("材料"),
        "尺寸": features.get("尺寸"),
        "特征": features.get("特征"),
        "缺失项": features.get("缺失项"),
        "检索到的真实案例": [
            {
                "编号": m["编号"],
                "匹配理由": m["匹配理由"],
                "历史工序": m["案例"].get("历史工序描述", ""),
            }
            for m in matches
        ],
    }
    prompt = (
        "你是 CNC 工艺工程师。请依据下列图纸特征与检索到的真实案例，编写工序单草稿。\n"
        f"{json.dumps(payload, ensure_ascii=False)}\n"
        "只输出 JSON：{\"rows\": [{\"工序编号\": \"10\", \"加工内容\": \"\", "
        "\"参考案例\": \"案例编号或“无匹配案例”\", \"待核验事项\": \"\"}]}\n"
        "要求：参考案例只能使用上面给出的编号，不得虚构；不要输出 G 代码或具体切削参数；"
        "不确定的信息写入待核验事项。"
    )

    client = OpenAI(
        api_key=api_key,
        base_url=str(config.get("base_url") or "").strip() or None,
        timeout=60.0,
    )
    try:
        resp = client.chat.completions.create(
            model=model,
            temperature=0.2,
            messages=[{"role": "user", "content": prompt}],
        )
    except Exception as exc:
        raise RuntimeError(f"程序单生成失败：{exc}") from exc

    data = _extract_json((resp.choices[0].message.content or "").strip())
    raw_rows = (data or {}).get("rows") if isinstance(data, dict) else None
    if not isinstance(raw_rows, list) or not raw_rows:
        raise RuntimeError("模型未返回有效的工序行（rows）。")

    rows: list[dict[str, str]] = []
    for idx, raw in enumerate(raw_rows, start=1):
        row = {col: str((raw or {}).get(col, "")).strip() for col in SHEET_COLUMNS}
        row["工序编号"] = row["工序编号"] or f"{idx * 10:02d}"
        row["参考案例"] = row["参考案例"] or ref
        rows.append(row)
    return rows, f"模型生成草稿（{model}，不含 G 代码与切削参数）"


# --------------------------------------------------------------------------- #
# ④ 规则校验
# --------------------------------------------------------------------------- #
def validate_sheet(
    rows: list[dict[str, str]],
    cases: list[dict[str, Any]] | None = None,
    features: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Python 规则检查：必填字段、案例编号有效性、未知项、图纸缺失信息。不宣称工艺正确。"""
    cases = cases if cases is not None else load_cases()
    case_ids = {str(c.get("编号", "")) for c in cases}
    warnings: list[str] = []

    if not rows:
        warnings.append("程序单为空：没有可校验的工序行。")

    missing = [str(item).strip() for item in (features or {}).get("缺失项", []) or [] if str(item).strip()]
    if missing:
        warnings.append("图纸缺失信息：" + "、".join(missing) + "（需人工确认，不得由模型补造）")

    material = str((features or {}).get("材料", "") or "")
    if material in ("", UNKNOWN):
        warnings.append("材料未确认，无法核对加工工艺，需工艺员确认。")

    for index, row in enumerate(rows, start=1):
        label = f"第 {index} 行"
        for col in SHEET_COLUMNS:
            if not str(row.get(col, "")).strip():
                warnings.append(f"{label}「{col}」为空，需补齐。")
        ref = str(row.get("参考案例", "")).strip()
        if ref and ref not in case_ids and ref != "无匹配案例":
            warnings.append(f"{label}引用的案例 {ref} 不在案例库中（疑似不存在的案例）。")
        if ref == "无匹配案例":
            warnings.append(f"{label}没有可追溯案例，建议人工补充参考资料。")
        for col in SHEET_COLUMNS:
            if UNKNOWN in str(row.get(col, "")):
                warnings.append(f"{label}「{col}」包含“{UNKNOWN}”，需人工确认。")

    return {
        "warnings": warnings,
        "blocking": [w for w in warnings if "不在案例库" in w or "为空" in w],
        "审核提示": [
            "待专业人员审核：本表为工序草稿，不含 G 代码与具体切削参数，不可直接上机。",
            "输出须经工艺员/编程员审核，缺失项不得由模型补造。",
            "离线演示模式的识别结果为模拟数据，仅验证流程，不证明识图或编程准确率。",
        ],
    }


# --------------------------------------------------------------------------- #
# CSV 输出
# --------------------------------------------------------------------------- #
def to_csv_bytes(rows: list[dict[str, str]]) -> bytes:
    """生成 UTF-8 BOM 的中文 CSV，便于 Excel 直接打开。"""
    buffer = io.StringIO()
    writer = csv.DictWriter(buffer, fieldnames=SHEET_COLUMNS, lineterminator="\r\n")
    writer.writeheader()
    for row in rows:
        writer.writerow({col: str(row.get(col, "")) for col in SHEET_COLUMNS})
    return buffer.getvalue().encode("utf-8-sig")
