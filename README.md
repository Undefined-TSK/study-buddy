# study-buddy · AI 学习空间

> 版本 0.6 ｜ 2027-01-01

以「空间」为数据边界的本地 AI 学习助理：资料 → 考点 → 每日清单 → 空间画像，形成闭环。
后端 FastAPI + SQLAlchemy + SQLite，前端 React 19 + TS + Vite，单用户本地/局域网运行，无登录。

三份文档各司其职，改动前先读：

| 文件 | 作用 |
|---|---|
| [AGENTS.md](AGENTS.md) | 工程规则唯一来源：技术栈、分层、命名、契约、数据、异常、质量门、**交接说明（第 12 节）** |
| [PRD.md](PRD.md) | 需求：课程 → 智能体能力映射、智能体自身特点、已确认决策、红线 |
| [CHECKLIST.md](CHECKLIST.md) | 事实：逐条可验证的现状，未验证项保持未勾选 |

## 本地启动（Windows / macOS / Linux 同一套命令）

需要 Python 3.12（CI 与本机实测版本；`backend/pyproject.toml` 声明 `>=3.11`）与 Node 20+
（CI 用 20，本机实测 24.18.1）。脚本统一是 Python，不依赖 bash。

```bash
python -m venv .venv
.venv\Scripts\activate            # Windows PowerShell；macOS/Linux 用 source .venv/bin/activate
pip install -e "backend[dev]" -i https://mirrors.aliyun.com/pypi/simple/   # 国内直连 PyPI 会超时
npm ci --prefix frontend          # 前端依赖
python scripts/quality_gate.py    # lint → 类型 → 测试 → 构建 → 安全扫描 → 契约，全绿再动代码
python scripts/start_preview.py   # http://127.0.0.1:5173（FastAPI 同源托管 frontend/dist）
```

两条国内网络限制，照做即可，别当成 bug 排查：

| 限制 | 表现 | 做法 |
|---|---|---|
| PyPI | 直连下 60 MB 级 wheel 超时 | 装依赖加 `-i https://mirrors.aliyun.com/pypi/simple/` |
| HuggingFace | 直连报 `CERTIFICATE_VERIFY_FAILED` | 嵌入模型走 `HF_ENDPOINT=https://hf-mirror.com`（`start_preview.py` 已默认设置，手动起 uvicorn 要自己设） |

- `start_preview.py` 后台拉起 uvicorn，日志写 `backend/storage/logs/preview.log`，PID 写
  `backend/storage/runtime/preview.pid`。**默认只监听 `127.0.0.1`**（不再对外监听 `0.0.0.0`）：
  同机访问用默认值即可，需要手机或局域网另一台机器访问时显式设 `PREVIEW_HOST=0.0.0.0`
  （如 `PREVIEW_HOST=0.0.0.0 PREVIEW_PORT=8088 python scripts/start_preview.py`）；
  端口始终用 `PREVIEW_PORT` 覆盖（默认 5173）。
- 首次上传 PDF 会下载嵌入模型 `bge-small-zh-v1.5`（约 24 MB），走上面的 `HF_ENDPOINT` 镜像。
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

28 份真实课程 PDF（合计 23.4 MB）+ 1 个听力 MP3 不入仓库，走 GitHub Release（下载到的整包 35.3 MB，差额是音频）。本机没有 `gh`，用直链下载
（Windows 自带 `curl.exe`；有 `gh` 的环境可用 `gh release download materials-v1 --pattern sample-materials.zip`）：

```bash
curl.exe -L -o sample-materials.zip https://github.com/Undefined-TSK/study-buddy/releases/download/materials-v1/sample-materials.zip
unzip -q sample-materials.zip -d pdfs
```

素材说明见 [Release materials-v1](https://github.com/Undefined-TSK/study-buddy/releases/tag/materials-v1)：
329 页中 111 页可直接入库、214 页需视觉模型兜底、4 页需 OCR，这是真实数据分布，不是解析器故障。

## 容器化与发布

```bash
# 开发（默认 5173、LOG_LEVEL=DEBUG、CORS 只放行 5173）
docker compose -f deploy/compose.yml up -d --build

# 预发（8081、LOG_LEVEL=INFO、CORS 放行 8081）：默认值在 compose.staging.yml 覆盖层里
APP_ENV=staging APP_PORT=8081 \
  docker compose -f deploy/compose.yml -f deploy/compose.staging.yml up -d --build
```

compose 不支持在单文件里按 `APP_ENV` 分支取默认值，所以预发的 `LOG_LEVEL` 与 `CORS_ORIGINS`
默认值单独放在 `deploy/compose.staging.yml`，其余配置仍继承 `deploy/compose.yml`。
三个组合都会被 CI 用 `docker compose config` 解析校验（dev / staging / prod），配置写错在 CI 就红。

**数据卷改名（老环境必读）**：dev/staging 两份 compose 合并成一份后，项目名与卷名都变了——
开发卷由 `study-buddy-dev_dev-data` 变为 `study-buddy-dev_app-data`，预发卷由
`study-buddy-staging_staging-data` 变为 `study-buddy-staging_app-data`。在旧环境上直接 `up`
会挂到一个新卷上，表现为**起来是空库、资料全不见**（旧卷没删，数据还在）。要接着用旧数据，
先把旧卷内容拷贝到新卷再 `up`：

```bash
docker volume ls | grep study-buddy              # 先看清旧卷名
docker run --rm -v study-buddy-dev_dev-data:/from -v study-buddy-dev_app-data:/to \
  alpine sh -c "cd /from && cp -a . /to"          # 预发同理，换成 staging 两个卷名
```

生产蓝绿：`bash scripts/release.sh <tag>`，回滚 `bash scripts/rollback.sh`（仅 Linux 服务器；本机无 docker，
镜像构建、起服务、蓝绿与回滚均未实测，CI 只验证镜像能构建与 compose 能解析）。

## 当前边界

实现课程 01–04（资料入库、考点归纳、每日清单、空间画像）；05–14 属下一轮。
视觉模型通道已实现，但未配置 `LLM_BASE_URL`/`LLM_API_KEY`，风险页仍隔离。

## 当前状态（截至 2027-01-01）

本轮（文档版本 0.6）两项改动均已实测并已提交推送：文档 `67c2940`、后端 `e8d0fb4`、前端 `5ed8db5`，
`origin/main` 已同步（HEAD `5ed8db5`）。

1. 空间深链接 `?space=<id>`（`frontend/src/useSpaceRoute.ts`，前端提交 `5ed8db5`）：带参数打开直达工作台、刷新不丢当前空间、
   后退回欢迎页再前进回到原空间、坏 id 显示「找不到这个学习空间」并只能返回列表——四种行为均在浏览器实测通过。
   用查询参数而不用路径，是因为后端没有 SPA fallback，深路径刷新拿不到 `index.html`。
2. 工具注册表 `backend/app/llm/tools.py` 恢复（PRD D-21 保留，后端提交 `e8d0fb4`）：`pytest` 53 项全部通过，
   但**仍无生产调用方**，尚未进入任何真实请求链路。

之前那组前端重构（`useAsyncResource` 抽取）已在前一轮修到 `tsc --noEmit` 与 `vite build` 通过并提交，
`python scripts/quality_gate.py` 六步全绿（6/6）；上一轮代码审查的 5 条（预发默认值按环境区分、
数据卷改名说明、CI 补 compose 配置校验、`app/llm/__init__.py` docstring、`start_preview.py` 监听收窄）
也已收口。下一步按 `CHECKLIST.md` 第 9 节继续。
