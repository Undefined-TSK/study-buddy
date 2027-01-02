# study-buddy · Study Buddy 学习搭子

> 版本 0.6 ｜ 2027-01-02

以「空间」为数据边界的本地 AI 学习助理：资料 → 考点 → 每日清单 → 空间画像，形成闭环。
后端 FastAPI + SQLAlchemy + SQLite，前端 React 19 + TS + Vite，单用户本地/局域网运行，无登录。

三份文档各司其职，改动前先读：

| 文件 | 作用 |
|---|---|
| [AGENTS.md](AGENTS.md) | 工程规则唯一来源：技术栈、分层、命名、契约、数据、异常、质量门、**交接说明（第 12 节）** |
| [PRD.md](PRD.md) | 需求：课程 → 智能体能力映射、智能体自身特点、已确认决策、红线 |
| [CHECKLIST.md](CHECKLIST.md) | 事实：逐条可验证的现状，未验证项保持未勾选 |

## 本地启动（Windows / macOS / Linux 同一套命令）

需要 Python 3.12（CI 与本机实测版本；`backend/pyproject.toml` 声明 `>=3.12,<3.13`）与 Node 20+
（CI 用 20，本机实测 24.18.1）。脚本统一是 Python，不依赖 bash。

```bash
python -m venv .venv
.venv\Scripts\activate            # Windows PowerShell；macOS/Linux 用 source .venv/bin/activate
pip install -e "backend[dev]" -i https://mirrors.aliyun.com/pypi/simple/   # 国内直连 PyPI 会超时
npm ci --prefix frontend          # 前端依赖
python scripts/quality_gate.py    # 七步：lint → 类型 → 后端测试 → 前端组件测试 → 构建 → 安全扫描 → 产物与契约，全绿再动代码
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
| 前端组件测试（vitest） | `cd frontend && npm run test` |
| 前端 E2E（Playwright，真实后端 + 真实解析） | `cd frontend && npm run test:e2e` |
| 前端类型 + 构建 | `cd frontend && npm run build` |
| 改契约 | `python scripts/export_contract.py` → `npm run contract`（在 `frontend/` 下） |
| 安全扫描 | `python scripts/security_scan.py` |

## 本地大模型（Ollama）

本机默认走 Ollama 的 OpenAI 兼容端点，不引入额外 SDK；远程 API 后续只需覆盖环境变量。

```bash
ollama pull qwen3.5:9b             # 文本与思考模型（6.55GB）
ollama pull qwen3-vl:8b-instruct   # 风险页识图模型（6.19GB，非思考版本）
python scripts/start_preview.py
```

- 本机需给 Ollama 设置 `OLLAMA_CONTEXT_LENGTH=32768` 并重启 Ollama（默认 4096 会把 Qwen3.5 的思考 + JSON 输出挤空）。
- 未设置 `LLM_BASE_URL` 时，`start_preview.py` 默认注入 `http://127.0.0.1:11434/v1`、`LLM_MODEL=qwen3.5:9b`、`LLM_VISION_MODEL=qwen3-vl:8b-instruct`，并给视觉转录加 `LLM_VISION_REASONING_EFFORT=none`；`LLM_API_KEY=ollama` 只是本地占位。
- 思考策略：讲解与考点归纳默认开启思考（`LLM_REASONING_EFFORT` 留空，Qwen3.5 默认思考，开启思考时不传 `temperature`，避免温度 0 导致思考不收敛）；视觉转录是机械识图，使用非思考的 `qwen3-vl:8b-instruct`（Ollama 的 `qwen3-vl:8b` 实际指向 thinking 版本，`none`/`think:false` 都关不掉）；远程 API 可用 `LLM_REASONING_EFFORT` / `LLM_VISION_REASONING_EFFORT` 覆盖或置 `none` 关闭。
- `LLM_TIMEOUT_SECONDS` 默认 300（本地思考单次实测 80–110 秒，不要低于 180 秒）；本地实测数据见 `CHECKLIST.md`。
- 不把真实密钥写进仓库 `.env`（安全扫描会拦）；配置只从环境变量读取，`.env.example` 只做字段说明。

## 前端测试

两层，分工明确：组件测试用 mock 接口验证渲染与状态分支，E2E 打真实后端验证主路径能跑通。

| 层 | 位置 | 规模 | 覆盖 |
|---|---|---|---|
| 组件测试 | `frontend/src/__tests__/` | 9 文件 / 33 用例 | 六个面板的渲染、空态、错误重试；`useAsyncResource` 状态机；新建空间空名称自定义校验；智能体默认同名与独立改名；设置切换主题/减少动效并持久化；待复核页查看器（草图骨架/翻页/键盘/失败重试/空态）；练习闭环（讲透/讲题/验算/错题重练/模拟卷）与抽背卡自评 |
| E2E | `frontend/e2e/` | 7 用例 | 建空间 → 上传 PDF → 解析到「已入库」（含 PDF 文档形/折角图标）；`?space=<id>` 直达 / 刷新 / 前进后退；坏 id 错误态；画像「基础自评」键盘焦点环；智能体默认同名与独立改名并刷新保持；设置切换深色/减少动效并刷新保持；练习面板（讲透/讲题/验算/错题重练/模拟卷）；抽背卡生成、翻面自评与刷新持久化 |

组件测试已接进 `scripts/quality_gate.py` 第 4 步（`npm run test`），CI 会跑。

E2E 单独跑，不进质量门——它要起真实 uvicorn 并对真 PDF 解析一遍，成本与质量门不是一个量级：

```bash
cd frontend
npx playwright install chromium   # 首次：装浏览器（本机已装可跳过）
npm run test:e2e                  # 先 npm run build 出 dist，再起服务跑七条用例
```

E2E 的环境隔离（写在 `frontend/playwright.config.ts`）：每次跑都新建临时 `STORAGE_DIR` + SQLite，
复用 `backend/storage/models` 里已缓存的嵌入模型，跑完即弃，不碰 `backend/storage/app.db` 里的真实数据；
`npm run test:e2e` 起的是前台 uvicorn（127.0.0.1:5199），不用 `start_preview.py`——后者起完子进程就退出，
Playwright 无法判断服务是否常驻。端口可用 `E2E_PORT` 覆盖。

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

生产用**单色滚动重启**：`bash scripts/release.sh <tag>`，回滚 `bash scripts/rollback.sh`（仅 Linux 服务器；
本机已用 Git Bash + Docker Desktop 实测）。同一时刻只跑一色——旧色停掉之后再起新色，健康门通过才切 nginx 上游，
停机窗口实测约 5 秒。蓝绿双色并行不可行：Qdrant 本地模式用 portalocker 独占数据目录、SQLite 单写者，
两色共用同一个 `prod-data` 卷时后起那色启动即失败（`Storage folder /data/qdrant is already accessed by another instance`）。
发布失败会自动把旧色起回来、nginx 上游保持不动；回滚按 `backend/storage/runtime/releases.log` 回到上一版。

## 当前边界

已实现课程 01–10：资料入库、考点归纳、每日清单、空间画像，以及练习 → 错误 → 掌握度闭环上的 05 讲透考点、06 1v1 讲题私教、07 高数验算、08 错题本、09 自制模拟卷、10 互动抽背卡（06–10 为本地确定性通道，05 可选接大模型）；资料问答 `POST /api/spaces/{space_id}/agent/ask` 已接入本地模型单轮链路（检索当前空间片段、结构化回答、逐条校验引用）。11–13 属下一轮候选区（口径见 `PRD.md` 6.2），14 助教检查是线下服务，不进入本应用。
本地大模型已接入 Ollama：文本/思考 `qwen3.5:9b`、风险页识图 `qwen3-vl:8b-instruct`；考点归纳、05 讲解、资料问答（非思考）与风险页视觉解析已做本地真实模型验证，远程 API 未实测。
旧六标签（资料/考点/计划/练习/抽背卡/画像）已确认只从界面移除、后端保留；新 UI 信息架构与布局待用户确认，确认前不得新增面板、入口或小功能，重设计以智能体对话为中心入口。

## 当前状态（截至 2027-01-02）

最新一轮（2027-01-02，未提交）：新增资料问答 `POST /api/spaces/{space_id}/agent/ask`（单轮检索当前空间片段、模型结构化回答、逐条校验引用），`tests/test_agent.py` 6 项；用真实入库 PDF 与本地 `qwen3.5:9b`（`LLM_REASONING_EFFORT=none`）端到端验证通过；品牌统一为 Study Buddy 学习搭子；修复解析进行中删除空间/文档的 Worker 取消与残留清理（Windows 不再 500）；质量门 7/7 全绿（后端 90 项、前端 33 项 / 9 文件、安全扫描 90 个文件 0 命中、契约 33 路径 / 65 类型无漂移）；本地默认思考模式下 `/agent/ask` 300 秒读超时，远程 API 与 214 页全量未做；品牌改动未做真实浏览器复核。工具注册表已由资料问答生产调用 `search_material`。

本地大模型接入（2027-01-02，提交 `0d22ccb`，已推送 `origin/main`）：文本/思考用 `qwen3.5:9b`、风险页识图用非思考的 `qwen3-vl:8b-instruct`；新增 `LLM_MODEL`/`LLM_REASONING_EFFORT`/`LLM_VISION_MODEL`/`LLM_VISION_REASONING_EFFORT`，讲解与考点归纳默认开启思考（不固定 `temperature=0`），视觉机械转录关闭思考；`LLM_TIMEOUT_SECONDS` 默认 300；`start_preview.py` 未配 `LLM_BASE_URL` 时默认注入本地 Ollama 参数。本地实测：考点归纳 83.27 秒（4 考点、`source=llm`）、05 讲解 89.53 秒（3 段、引用命中第 6 页）、12k 字样例 105.69 秒合法 JSON；视觉合成页 8.38 秒、真实风险页 2/3 为 12.47/14.89 秒均 `status=parsed`、confidence 0.98；214 页全量与远程 API 未实测。质量门 7/7 全绿（后端 80 项、前端 33 项、安全扫描 88 文件 0 命中、2 assets、契约无漂移）；远端 CI run [53249979852](https://github.com/Undefined-TSK/study-buddy/actions/runs/53249979852) 的 `quality-gate` 与 `image` 均 success；该提交当时 UI 信息架构未改，随后口径见上（旧六标签只从界面移除、后端保留，新布局待确认）。

前一轮动效性能修复（2027-01-01，提交 `4eaa0ba`，已推送 `origin/main`）：移除弹窗遮罩与移动端顶栏的 `backdrop-filter`，按钮与资料行悬停不再过渡 `box-shadow`（只动画 `transform` 与颜色，180ms 缓出曲线）；Playwright 帧采样弹窗开合、按钮悬停、移动端抽屉均无超过 20ms 的帧（修复前弹窗 180ms 入场动画掉 5–6 帧），质量门 7/7 全绿、E2E 7 条通过；远端 CI run [53157830327](https://github.com/Undefined-TSK/study-buddy/actions/runs/53157830327) 的 `quality-gate` 与 `image` 均 success。

前一轮前端验收修复（2027-01-01，提交 `5342889`，已推送 `origin/main`）：复核页改为固定画框 + 页面草图骨架（加载/翻页不跳高度、整页图完整可见）、智能体展示名默认与空间同名并支持独立改名（新增 `PATCH /api/spaces/{space_id}/agent`）、移除卡片「下一步」标签、新增侧栏设置入口（深浅色与减少动效，存浏览器 localStorage）、重做 PDF 圆角折角图标。远端 CI run [53156200264](https://github.com/Undefined-TSK/study-buddy/actions/runs/53156200264) 的 `quality-gate` 与 `image` 均 success。
`python scripts/quality_gate.py` 七步全绿：后端 74 项测试、前端 33 项（9 个文件）、安全扫描 88 个文件 0 命中、契约 32 条路径 / 62 个类型无漂移；E2E 7 条通过（真实后端 + 真实解析）。
更早一轮补齐练习与抽背卡面板 E2E（提交 `05e5cb4`，远端 CI run [53149040664](https://github.com/Undefined-TSK/study-buddy/actions/runs/53149040664) 的 `quality-gate` 与 `image` 均 success）；再前一轮落地 05–10（提交 `985eb81`，CI run [53136944277](https://github.com/Undefined-TSK/study-buddy/actions/runs/53136944277) success）与验收修复（提交 `73c9118`，CI run [53142328290](https://github.com/Undefined-TSK/study-buddy/actions/runs/53142328290) success）。

更早一轮（文档版本 0.6）两项改动均已实测并已提交推送：文档 `67c2940`、后端 `e8d0fb4`、前端 `5ed8db5`，
当时 `origin/main` 同步到 `79a26f3`。

1. 空间深链接 `?space=<id>`（`frontend/src/useSpaceRoute.ts`，前端提交 `5ed8db5`）：带参数打开直达工作台、刷新不丢当前空间、
   后退回欢迎页再前进回到原空间、坏 id 显示「找不到这个学习空间」并只能返回列表——四种行为均在浏览器实测通过。
   用查询参数而不用路径，是因为后端没有 SPA fallback，深路径刷新拿不到 `index.html`。
2. 工具注册表 `backend/app/llm/tools.py` 恢复（PRD D-21 保留，后端提交 `e8d0fb4`）：`pytest` 62 项全部通过，
   当时无生产调用方；2027-01-02 起已由资料问答 `AgentService.ask` 生产调用 `search_material`（见上）。
3. 前端测试收尾（提交 `0e8ac09` 起）：Playwright E2E 当时 4 条本机全部通过，2027-01-01 补齐练习/抽背卡面板后共 7 条通过；
   `python scripts/quality_gate.py` 七步全绿（7/7，新增第 4 步前端单测）。E2E 实测一份单页 PDF
   从上传到「已入库」约 6 秒，跑在独立临时库上，不碰本地真实数据。

之前那组前端重构（`useAsyncResource` 抽取）已在前一轮修到 `tsc --noEmit` 与 `vite build` 通过并提交，
`python scripts/quality_gate.py` 七步全绿（7/7）；上一轮代码审查的 5 条（预发默认值按环境区分、
数据卷改名说明、CI 补 compose 配置校验、`app/llm/__init__.py` docstring、`start_preview.py` 监听收窄）
也已收口。下一步按 `CHECKLIST.md` 第 9 节继续。
