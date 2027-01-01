# study-buddy · AI 学习空间

以「空间」为数据边界的本地 AI 学习助理：资料 → 考点 → 每日清单 → 空间画像，形成闭环。
后端 FastAPI + SQLAlchemy + SQLite，前端 React 19 + TS + Vite，单用户本地/局域网运行，无登录。

三份文档各司其职，改动前先读：

| 文件 | 作用 |
|---|---|
| [AGENTS.md](AGENTS.md) | 工程规则唯一来源：技术栈、分层、命名、契约、数据、异常、质量门、**交接说明（第 12 节）** |
| [PRD.md](PRD.md) | 需求：课程 → 智能体能力映射、智能体自身特点、已确认决策、红线 |
| [CHECKLIST.md](CHECKLIST.md) | 事实：逐条可验证的现状，未验证项保持未勾选 |

## 本地启动（Windows / macOS / Linux 同一套命令）

需要 Python 3.12 与 Node 20+。脚本统一是 Python，不依赖 bash。

```bash
python -m venv .venv
.venv\Scripts\activate            # Windows PowerShell；macOS/Linux 用 source .venv/bin/activate
pip install -e "backend[dev]"     # 后端依赖 + lint/测试工具
npm ci --prefix frontend          # 前端依赖
python scripts/quality_gate.py    # lint → 类型 → 测试 → 构建 → 安全扫描 → 契约，全绿再动代码
python scripts/start_preview.py   # http://127.0.0.1:5173（FastAPI 同源托管 frontend/dist）
```

- `start_preview.py` 后台拉起 uvicorn，日志写 `backend/storage/logs/preview.log`，PID 写
  `backend/storage/runtime/preview.pid`；端口用 `PREVIEW_PORT` 覆盖，需要局域网访问设 `PREVIEW_HOST=0.0.0.0`。
- 首次上传 PDF 会下载嵌入模型 `bge-small-zh-v1.5`（约 24 MB），脚本默认
  `HF_ENDPOINT=https://hf-mirror.com`；网络直连 HuggingFace 不通时不设这个变量会走 SSL 失败。
- `frontend/dist` 不存在时先 `npm run build`，否则 `start_preview.py` 直接报错退出。

常用命令：

| 目的 | 命令 |
|---|---|
| 质量门（提交前唯一入口） | `python scripts/quality_gate.py` |
| 后端测试 | `cd backend && python -m pytest -q` |
| 前端类型 + 构建 | `cd frontend && npm run build` |
| 改契约 | `python scripts/export_contract.py` → `npm run contract`（在 `frontend/` 下） |
| 安全扫描 | `python scripts/security_scan.py` |

## 测试素材

29 份真实课程 PDF（35.3 MB）不入仓库，走 GitHub Release：

```bash
gh release download materials-v1 --pattern sample-materials.zip --dir ./materials
cd materials && unzip -q sample-materials.zip -d pdfs
```

素材说明见 [Release materials-v1](https://github.com/Undefined-TSK/study-buddy/releases/tag/materials-v1)：
329 页中 111 页可直接入库、214 页需视觉模型兜底、4 页需 OCR，这是真实数据分布，不是解析器故障。

## 容器化与发布

```bash
docker compose -f deploy/compose.yml up -d --build                        # 开发（默认 5173）
APP_ENV=staging APP_PORT=8081 docker compose -f deploy/compose.yml up -d --build   # 预发
```

生产蓝绿：`bash scripts/release.sh <tag>`，回滚 `bash scripts/rollback.sh`（仅 Linux 服务器，本机无 docker 未实测）。

## 当前边界

实现课程 01–04（资料入库、考点归纳、每日清单、空间画像）；05–14 属下一轮。
视觉模型通道已实现，但未配置 `LLM_BASE_URL`/`LLM_API_KEY`，风险页仍隔离。
