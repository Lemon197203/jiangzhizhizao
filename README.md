# 匠知智造 · CNC 智能辅助编程 Demo（一天版）

单页 Streamlit 工作台：上传一张板类零件图纸 → 识别关键特征 → 人工确认/补充 → 检索本地历史案例 → 生成程序单草稿 → 规则校验 → 下载 CSV。

## 运行

```bash
cd jiangzhi-demo
.venv\Scripts\activate            # macOS: source .venv/bin/activate
python -m streamlit run app.py    # 浏览器打开 http://localhost:8501
```

首次部署（已在本机完成）：

```bash
python -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
```

## 使用

1. 左栏上传图纸（演示可用 `samples/sample_board_part.png`），选择材料与设备。
2. 点「开始分析」→ 右栏 ① 显示识别结果。
3. 在 ① 中人工确认/补充材料、尺寸、特征、缺失项，点「确认并生成程序单」。
4. ② 相似案例、③ 程序单草稿、④ 校验提示依次出现，「下载 CSV 程序单」导出 UTF-8 BOM 的中文 CSV。

## 两种模式

| 模式 | 说明 |
| --- | --- |
| 离线演示模式（默认，无需密钥） | 使用 `backend.MOCK_FEATURES` 预置特征与规则化工序生成，界面标注「模拟数据／非实时 AI 识图」 |
| 在线识图模式 | 在 `.env` 中填 `API_KEY`、`MODEL_NAME`、可选 `BASE_URL`（OpenAI 兼容的视觉模型接口），关闭离线开关后由真实模型识图并按检索结果生成草稿 |

未配置密钥时开关被禁用，只有离线模式，不会假装调用过模型。

## 四个后端函数（backend.py）

| 函数 | 作用 |
| --- | --- |
| `parse_drawing()` | 图纸 → 结构化特征；不确定字段返回「未知」，离线模式返回预置模拟特征 |
| `search_cases()` | 读 `cases.json`，按材料、零件类型、加工特征重合度打分，返回前 2 条及匹配理由 |
| `generate_sheet()` | 用确认后的特征与真实检索结果生成工序草稿（离线为规则化生成） |
| `validate_sheet()` | 检查必填字段、案例编号有效性、未知项，返回提示；不宣称工艺正确 |

## 边界（与开发指南一致）

- 三条案例（JZ-001～JZ-003）均为**模拟数据**，不是企业真实资料；正式使用须替换为经授权脱敏的企业案例。
- 程序单只是工序草稿，**不包含 G 代码与具体切削参数，不可直接上机**，必须经工艺员/编程员审核。
- 离线模式的识别结果是预置模拟特征，只验证流程，不证明识图或编程准确率。
- 不做登录、数据库、独立 FastAPI 服务、向量库、模型训练、CAD/CAM 集成。

## 测试

```bash
.venv\Scripts\python.exe test_backend.py     # 后端 8 项
.venv\Scripts\python.exe test_app_smoke.py   # 界面主流程（Streamlit AppTest）
```

`test_backend.py` 覆盖：案例加载与模拟标注、离线识图字段、案例检索命中 JZ-001 且排序有区分度、孔标注不会被板尺寸误识别、工序行字段完整性、非法案例引用告警、CSV BOM 与表头。
`test_app_smoke.py` 用 AppTest 跑通「识别 → 确认 → 检索 → 生成 → 校验」，并检查校验提示是否渲染。

## 目录

```
jiangzhi-demo/
  app.py                    # 界面与任务入口
  backend.py                # 识图、检索、生成、校验
  cases.json                # 3 条模拟案例
  test_backend.py           # 后端测试
  test_app_smoke.py         # 界面主流程测试
  docs/                     # 界面截图（识别、结果两屏）
  samples/                  # 演示图纸、生成脚本、示例 CSV
  .env.example              # 配置模板（.env 不入库）
  requirements.txt
```

## 截图

- `docs/ui_step1_parse.png`：上传图纸后的识别结果与人工确认表单
- `docs/ui_step2_result.png`：相似案例、程序单草稿、校验提示与 CSV 下载

