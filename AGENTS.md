# Study Buddy 学习搭子 · 工程规则（唯一来源）

> 版本 0.6 ｜ 2027-01-02
> 任何任务开始前先读本文件。产品范围见 `PRD.md`，验收事实见 `CHECKLIST.md`。
> `.cursorrules` 是本文件的硬约束摘要，以本文件为准，不要另写一份。
> 旧云开发机的每轮自动注入钩子 `/workspace/.trae/hooks/inject-rules.sh` 不在仓库内、本机不可复现，
> 需要时按第 0 节人工对齐。

## 0 与用户协作的规则（最高优先级，先读这段）

这一节决定「怎么干活」，后面各节决定「按什么标准」。冲突时以用户当场指令为准，其次以本节为准。

1. **一步一步，不许一口气冲完。** 按 `PRD.md` 的落地顺序推进（选型与规则 → 契约 → 前端 → 后端 →
   一致性 → 测试 → 基础设施 → 修复 → 优化），前一步没验证通过不进入下一步。
   每完成一个环节必须停下汇报四件事：**做了什么、证据是什么（命令与输出）、还剩什么、需要用户决策什么**。
2. **随时调用对应插件与技能，不等提醒。** 部署用 deployment，推代码用 GitHub 插件，
   验收界面用浏览器技能，要评审用 code-review / HOTL。能用工具就不要手搓。
3. **「空间」是本产品的第一原则，任何改动不得削弱。** 每个空间与其 Agent、资料、考点、任务、画像、
   两套向量库一一绑定：相互独立、互不干扰，行为与状态保持一致，跨空间读写一律拒绝。
4. **甲方给的是模糊需求，必须落成具体技术实现。** 抓不准先用提问工具把关键分叉问清，
   不要自行假设后闷头做；确认过的口径写进 `PRD.md`，被否决的旧口径直接删除。
5. **务实优先，不要贪心。** 不追求「什么格式都能解析成功」，不追求功能大全。
   做不到或做不稳的当场说明并给替代方案，宁可少做，也不做假象。
6. **精简、不臃肿、轻便便携。** 能不加依赖就不加；不保留死代码与过期文档；
   被否决或合并的条目直接删掉，不许滚雪球式累积。
7. **文档只留三份**：本文件（规则）、`PRD.md`（需求全貌，按**智能体能力**写，不是现状快照）、
   `CHECKLIST.md`（可验证事实）。不额外产出报告类文件，要报告就给链接。
8. **未验证就说未验证。** 禁止用 Mock、假数据、口头描述冒充已实现能力；
   `CHECKLIST.md` 里没跑过的项保持未勾选并写清原因。
9. **禁止外星代码。** 复用现有封装（`api.ts`、`repositories`、`services`、`storage.py`），
   不引入项目里没有的依赖，不用 `any` 绕过类型，命名与目录跟现有代码保持一致。
10. **关键产出换隔离上下文复核。** 用子代理或独立测试复核，不让写它的上下文自我确认；
    结论靠事实与测试，不接受「我觉得可以」。
11. **本地绿 ≠ CI 绿。** 每轮改完跑 `python scripts/quality_gate.py`，推送后必须看远端 CI 结果。
12. **不要擅自扩大范围。** `PRD.md` 第 6 节标「未实现」的能力（11–13、多用户、公网部署）
    不得顺手开工，要做先与用户确认；第 14 项（助教检查）是线下人工服务，不进入本应用，不立项。

## 0.1 项目坐标

| 项 | 值 |
|---|---|
| 产品名 | Study Buddy 学习搭子 |
| 仓库名 | `study-buddy` |
| 根目录 | `study-buddy/` |
| 后端 | `backend/`，FastAPI + SQLAlchemy + SQLite |
| 前端 | `frontend/`，React 19 + TypeScript + Vite，原生 CSS 令牌 |
| 契约 | `contracts/openapi.json`（由后端导出，前端类型由它生成） |
| 依赖位置 | 后端 `.venv` 虚拟环境，前端 `frontend/node_modules` |
| 本地预览 | `python scripts/start_preview.py` → http://127.0.0.1:5173（FastAPI 同源托管 `frontend/dist`） |
| 测试 | `cd backend && python -m pytest -q` |
| 构建 | `cd frontend && npm run build` |
| 契约同步 | `python scripts/export_contract.py` → `npm run contract`（在 `frontend/` 下） |
| 质量门（提交前唯一入口） | `python scripts/quality_gate.py`（七步：lint → 类型 → 后端测试 → 前端组件测试 → 构建 → 安全扫描 → 产物与契约） |
| 容器化 | `docker compose -f deploy/compose.yml`（开发）；预发叠加 `-f deploy/compose.staging.yml`（`APP_ENV=staging APP_PORT=8081`）；生产用 `deploy/compose.prod.yml`，两色服务定义但**单色滚动重启**（同一时刻只跑一色） |
| 发布 / 回滚 | `bash scripts/release.sh <tag>` / `bash scripts/rollback.sh`（仅 Linux 服务器；单色滚动重启，有秒级停机） |

## 1 技术栈（已定稿，不得擅自替换）

前端 React 19 + TS + Vite + 原生 CSS + lucide-react；后端 FastAPI + Pydantic v2；
ORM SQLAlchemy 2.0 + SQLite（WAL、外键开启）；迁移自研 append-only（不用 Alembic）；
向量 Qdrant 本地模式 + FastEmbed `bge-small-zh-v1.5`（512 维）；
PDF 解析 PyMuPDF + 质量闸门，复杂版面走 `AdvancedParser`；
异步任务进程内单 Worker 线程池 + `documents.status` 状态机（不用 Celery/Redis）；
对象存储本地文件系统；当前单用户本地运行，无鉴权；部署单镜像 + `/api/health`。

不引入 LangChain / LangGraph：编排需求只有「一次请求 → 一个结构化对象」，
自研薄客户端 [client.py](backend/app/llm/client.py) 足够，且不锁死模型厂商。
本地大模型走 Ollama 的 OpenAI 兼容端点：文本与思考用 `qwen3.5:9b`，风险页识图用独立的
`qwen3-vl:8b-instruct`（非思考专用识图版本；Ollama 的 `qwen3-vl:8b` 实际与 thinking 版本同一 digest，
`reasoning_effort=none`/`think:false` 无法关闭其思考）；讲解与考点归纳默认开启思考（`LLM_REASONING_EFFORT` 留空），
视觉机械转录用非思考模型并设 `LLM_VISION_REASONING_EFFORT=none`，配置全部从环境变量读取。`start_preview.py` 在未配置
`LLM_BASE_URL` 时默认注入本地 Ollama 参数，远程 API 只需覆盖环境变量。
本地 Ollama 运行需设置 `OLLAMA_CONTEXT_LENGTH=32768`（否则默认 4096 会把 qwen3.5 的思考与 JSON 输出挤空）；
文本思考开启时不可强设 `temperature=0`（Qwen3.5 会反复思考不收敛），只有关闭思考时才设 0。
新增依赖前先问：标准库或已有封装能否满足？能则不加。

## 2 分层与目录

`routers → services → repositories → models`，依赖单向，禁止反向 import。

- `routers/`：只做参数接收、调用 service、返回 schema；不写业务分支、不碰 DB。
- `services/`：业务逻辑、事务边界、跨资源编排、外部失败补偿。
- `repositories/`：只做查询与持久化，不含业务判断。
- `models.py`：表定义；主键 UUID 字符串，唯一约束落在 DB。
- `schemas.py`：契约唯一来源。
- `migrations/versions/`：只增不改，已发布迁移被改动会启动失败。
- `frontend/src/contract.generated.ts`：生成物，禁止手改。
- `frontend/src/api.ts`：唯一 HTTP 封装，组件内禁止直接 `fetch`。

## 3 命名

Python 模块/函数/变量 `snake_case`、类 `PascalCase`、常量 `UPPER_SNAKE`；
TS 变量/函数 `camelCase`、类型 `PascalCase`、组件 `PascalCase.tsx`；
跨层字段一律 `snake_case`，前后端同名同义；布尔 `is_/has_/can_`，数量 `_count`，
时间 `_at` 且为 UTC ISO 8601。

## 4 接口约定

- 前缀 `/api`，资源复数，路径参数为 UUID 字符串。
- 成功：资源体按契约返回；列表统一 `{items, total, limit, offset}`；删除 `204` 无 body。
- 失败：`{"error": {"code": "SPACE_NOT_FOUND", "message": "可读中文", "details": null}}`，
  `code` 来自 `app/errors.py`，禁止抛裸 `HTTPException`。
- 写操作携带业务身份作幂等键（文档用 `document_id`）。
- 改契约的顺序固定：`schemas.py` → 导出 OpenAPI → 生成前端类型；三步缺一不可。

## 5 数据

主键 UUID；唯一性由 DB 约束拦截，服务层只翻译错误码；
必须同时成功的写入放进同一事务；文件写入失败要回滚记录并清理残留；
分页统一 `limit`（默认 20，上限 200）、`offset`（≥0）；
破坏性变更走 expand-contract，分多次发布：
1. expand：加新列/新表（可空或带默认值），代码同时兼容新旧结构；
2. migrate：回填数据，读写先切到新结构，旧结构继续保留；
3. contract：确认没有代码再读旧结构后，才在后续发布中删除。
SQLite 单写者 + 启动即迁移，所以「带结构变更的发布」不许滚动叠加：先停服发布 expand，
跑通后再走正常的单色滚动重启代码发布。
单色滚动重启（停旧色 → 起新色 → 健康门 → 切 nginx）是当前唯一发布路径；
**蓝绿双色并行已被实测证伪**：Qdrant 本地模式用 portalocker 独占 `QDRANT_PATH`，
SQLite 也是单写者，两色共用同一 `prod-data` 卷时后起的那色必然启动失败
（`Storage folder /data/qdrant is already accessed by another instance`），所以不要退回并行方案。
并行要成立的前提是先把 Qdrant 换服务端模式、SQLite 换多写者库，那是独立一轮的事。

## 6 配置与密钥

所有配置只从环境变量读取，集中在 `app/config.py` 并在启动时校验；
禁止硬编码密钥、Token、绝对路径；`.env*`、`storage/` 不进仓库、不进镜像、不进日志；
日志不得输出密钥、完整请求体、用户文件内容。

## 7 异常

禁止省略异常捕获；IO、解析、外部调用必须显式处理并映射为统一错误码；
捕获后要么补偿（重试/回滚/清理），要么带上下文抛出；禁止 `except: pass`；
外部调用先记 INTENT 再执行，结果未知走对账，不盲目重试。

## 8 前端

禁止 `any`；类型只从契约推导；
颜色只能用 `styles.css` 顶部 `:root` 的语义令牌（`--paper* / --ink* / --navy / --muted* / --line* / --accent* / --green* / --orange* / --danger*`），禁止裸色值与 `rgba()`；
深色模式只翻转 `:root` 语义令牌值（`@media (prefers-color-scheme: dark)` 跟随系统，`:root[data-theme="dark"]` / `:root[data-theme="light"]` 显式覆盖），组件内不写条件样式；
外观与动效设置（主题 `system/light/dark`、动效 `system/reduced`）存当前浏览器 `localStorage`，不写入空间数据；
`prefers-reduced-motion` 与 `:root[data-motion="reduced"]` 下关闭非必要动效；`(pointer: coarse)` 下交互目标不小于 40×40；
交互元素必须有可见焦点态；状态区分客户端态与服务端态，服务端态走 `api.ts`。
当前空间以 URL 查询参数 `?space=<id>` 为唯一来源（`useSpaceRoute.ts`，组件不直接碰 `history`）；
用查询参数是因为后端没有 SPA fallback，深路径刷新拿不到 `index.html`，不要改成路径路由。

## 9 质量门（提交前必须全绿）

唯一入口：`python scripts/quality_gate.py`，任一步失败立即阻断，不许跳步、不许只看最后一步。
顺序（七步）：`ruff check app tests` → `tsc --noEmit` → `pytest` → `npm run test`（前端组件测试） → `vite build` → `scripts/security_scan.py` → 产物与契约校验。
CI（`.github/workflows/ci.yml`）调用的就是这份脚本，禁止另立一套更宽松的标准。
资金与权限逻辑必须有集成或契约测试；只断言「非空」的测试不接受；
禁止 Mock 冒充生产实现（测试可用注入边界，生产代码不得有假数据分支）；
不引入未使用依赖，不保留死代码，不复用旧命名。

## 10 当前产品边界

已实现：空间管理、1:1 Agent（默认与空间同名，可单独改名）、PDF 资料管理与解析闸门、双向量库、
资料问答（`POST /api/spaces/{space_id}/agent/ask`，单轮检索当前空间片段、模型结构化回答并逐条校验页码引用）、
考点归纳、每日复习清单、空间画像、练习→错误→掌握度数据链（迁移 `0004_practice_chain`）与能力 05–10：
讲透考点、1v1 讲题私教、高数验算、错题本、自制模拟卷、互动抽背卡（当前为本地确定性通道，05 可选接大模型）、
界面设置（深色模式与减少动效，仅存当前浏览器）。
旧六标签（资料/考点/计划/练习/抽背卡/画像）已确认只从界面移除、后端保留；新 UI 信息架构与布局待用户确认，
确认前不得新增面板、入口或小功能，重设计以智能体对话为中心入口。
未实现（候选，不得擅自开工）：11–13（课程报告/PPT、四六级与考证专项、配置打包迁移）、
多用户登录、公网部署。

## 11 工作流（每次任务照此执行）

1. 先读本文件；改动前用 `Grep`/`Read` 确认真实代码，不凭记忆断言。
2. 契约先行：改 `schemas.py` → 导出 OpenAPI → 生成前端类型，再动实现。
3. 实现时优先复用现有封装（`api.ts`、`repositories`、`services`、`storage.py`），不新建平行实现。
4. 每次改完立即验证：`pytest` + `tsc --noEmit` + `vite build`；未跑通不得声称完成。
5. 每完成一个环节停下汇报：做了什么、证据是什么、还剩什么、需要用户决策什么。
6. 关键产出换隔离上下文复核（子代理或独立测试），不让写它的上下文自我确认。
7. 文档只留三份：本文件（规则）、`PRD.md`（需求）、`CHECKLIST.md`（事实）。
   被否决或合并的条目直接删除或合并，不保留过期口径。

## 12 交接（新会话从这里接手）

### 12.1 全新克隆第一步（本机没有 `.venv` 与 `node_modules`）

```bash
git clone https://github.com/Undefined-TSK/study-buddy.git && cd study-buddy
python -m venv .venv && .venv\Scripts\activate            # Windows；macOS/Linux 用 source .venv/bin/activate
pip install -e "backend[dev]" -i https://mirrors.aliyun.com/pypi/simple/   # 依赖已锁 ==，dev 含 pytest/httpx/ruff
npm ci --prefix frontend
python scripts/quality_gate.py                            # 七步全绿即地基完好
python scripts/start_preview.py                           # http://127.0.0.1:5173
```

脚本一律是 Python，Windows 与 Linux 同源，不依赖 bash（`release.sh`/`rollback.sh` 除外，那两个只在服务器跑）。
本机（Windows 11 + Python 3.12.10 + Node 24.18.1）就是按上面五条跑的，两条网络限制必须照做：

- **PyPI**：直连 PyPI 下 60 MB 级 wheel 会超时，装依赖统一加 `-i https://mirrors.aliyun.com/pypi/simple/`。
- **HuggingFace**：直连报 `CERTIFICATE_VERIFY_FAILED`，嵌入模型必须走 `HF_ENDPOINT=https://hf-mirror.com`
  （`start_preview.py` 已默认设置；手动起 uvicorn 要自己设）。

已实测两次：Python 3.12 干净克隆下质量门全绿；Windows 11 本机
跑通「解析 3 页 → 3 条向量 → 9 条考点 → 21 条任务」，当前测试后端 90 项、前端 33 项、E2E 7 条（2027-01-02 质量门；E2E 为 2027-01-01 记录，本轮未复跑）。
仓库不含 `.venv`、`storage/`、`frontend/dist`，也不含任何样本文档与数据库——
新环境是空库，首次启动自动建表；首次上传 PDF 才会下载嵌入模型（走 `HF_ENDPOINT` 镜像）。

> 动代码前先看 `CHECKLIST.md` 第 4、7、9、10 节：2027-01-02 新增资料问答 `POST /api/spaces/{space_id}/agent/ask`（经工具注册表检索当前空间片段、模型结构化回答、逐条校验引用），`tests/test_agent.py` 6 项与真实入库 PDF 端到端验证通过；品牌统一为 Study Buddy 学习搭子；修复解析中删除空间/文档的 Worker 取消与残留清理（Windows 不再 500，回归测试覆盖）；质量门 7/7 全绿，后端 90 项、前端 33 项（9 文件）、安全扫描 90 文件 0 命中、契约 33 路径 / 65 类型无漂移；工具注册表已由资料问答调用 `search_material`。本地大模型已切到 `qwen3.5:9b`（文本/思考）+ `qwen3-vl:8b-instruct`（识图），并用真实 Ollama 实测考点归纳、05 讲解、资料问答（非思考）与风险页视觉解析；214 页全量、远程 API 与本地思考模式问答超时策略未定；旧六标签只从界面移除、后端保留，新 UI 布局待确认。

测试素材走 GitHub Release，不入仓库；本机没有 `gh`，用直链下载（Windows 自带 `curl.exe`）：

```bash
curl.exe -L -o sample-materials.zip https://github.com/Undefined-TSK/study-buddy/releases/download/materials-v1/sample-materials.zip
unzip -q sample-materials.zip -d pdfs   # 28 份 PDF + 1 个听力 MP3；PDF 合计 23.4 MB，整包 35.3 MB
```

### 12.2 上下文恢复顺序

1. 读本文件 → `PRD.md` 第 5/6 节（课程 → 智能体能力映射，当前已实现 01–10）→ `CHECKLIST.md`（逐条事实）。
2. 跑质量门，绿了再动代码；红了先修，不加新功能。
3. 仓库：远端 `https://github.com/Undefined-TSK/study-buddy`（`main`），已推送并跑过 CI；
   本机没有 `gh` 也没有 `GH_TOKEN`，git 凭据可用，直接 `git push` 即可
   （旧云开发机那套「平台注入 `GH_TOKEN` + `gh auth setup-git`」在本机不可复现）。
4. **CI 固定 Python 3.12**，本机也是 3.12.10；注解求值、依赖解析的差异只有换环境才暴露过
   （旧机器 3.14 上踩过）。本地全绿 ≠ CI 绿，改完必须看远端 CI 结果（见 `CHECKLIST.md` 第 8 节）。
5. 依赖锁到 `==` 精确版本。升级依赖会改变 OpenAPI，必须同步
   `python scripts/export_contract.py` 与 `npm run contract`，否则契约测试红。

已知坑（真实踩过，别重复排查）：

- `frontend/node_modules` 会无故消失，构建报 `Cannot find module 'vite'` 时先 `npm install`。
- 测试素材不在仓库里，走 Release（本机无 `gh`，用直链 `curl.exe`，见第 12.1 节）
  （28 份 PDF + 1 个听力 MP3；PDF 合计 23.4 MB，整包 35.3 MB，下载地址 `https://github.com/Undefined-TSK/study-buddy/releases/download/materials-v1/sample-materials.zip`）。
  `/tmp` 会被清空，解压后别写死路径；新增素材另起 `materials-v2`，不要覆盖旧 tag。
- **Windows 上 `core.autocrlf=true` 曾让契约比对误报**：`.gitattributes` 已钉死 `eol=lf`，
  生成器 `--check` 也做了换行归一化，别再删这两处。
- **国内网络**：`pip` 直连 PyPI 下载 60 MB 级 wheel 会超时，用镜像
  （实测阿里云 `-i https://mirrors.aliyun.com/pypi/simple/` 可用）；
  HuggingFace 直连会 `CERTIFICATE_VERIFY_FAILED`，嵌入模型必须走 `HF_ENDPOINT=https://hf-mirror.com`
  （`start_preview.py` 已默认设置）。
- **Ollama 上下文**：默认 4096 会把 qwen3.5 的思考与 JSON 输出挤空；本机 Windows 用户环境变量设
  `OLLAMA_CONTEXT_LENGTH=32768` 并重启 Ollama 才够用（12k 字考点样例稳定输出需要；32k 下 qwen3.5
  约 6.6GB、100% GPU）。改完必须确认 `ollama ps` 的 CONTEXT 显示 32768。
- **思考模式采样**：qwen3.5 开启思考时不能强设 `temperature=0`（会反复思考不收敛直至超时），
  客户端只在 `reasoning_effort=="none"` 时设 0，开启思考时沿用模型默认采样；
  `qwen3.5` 对 `low/medium/high` 无分级效果，只有 `none` 关闭思考。
- **视觉模型标签**：Ollama 的 `qwen3-vl:8b` 实际与 `qwen3-vl:8b-thinking` 同 digest，
  `reasoning_effort=none` 与 `think:false` 都关不掉思考；机械识图必须用 `qwen3-vl:8b-instruct`。
- **Ollama 拉取慢**：本机走官方 registry 约 2–9 MB/s，5GB 级模型需十几分钟；卡住时停掉后台任务重跑 `ollama pull` 可续传。
- 迁移文件只增不改，改历史迁移会启动即报错（校验和不匹配）。
- **蓝绿并行不可行（实测证伪，别再试）**：两色共用 `prod-data` 卷，Qdrant 本地模式 portalocker 独占
  `QDRANT_PATH`、SQLite 单写者，后起那色直接 `RuntimeError: Storage folder /data/qdrant is already accessed
  by another instance` 退出。发布只能单色滚动：停旧色 → 起新色 → 健康门 → 切 nginx。
- **健康门要看响应体**：`/api/health` 在向量库没就绪时仍返回 200，但 `status` 是 `degraded`，
  只判 HTTP 200 会把半死实例切上线；脚本用 `status=="ok"` 判据（`release.sh` / `rollback.sh` 同源）。
- **健康门要按墙钟限时、`curl` 必须带超时**：容器崩溃重启时 docker 代理仍占着发布端口，
  连接会被接受但不回包，`curl` 不写 `--max-time` 单次就能无限挂住（实测第一版脚本卡在这里，
  固定次数的循环根本走不完）。现在 `curl --connect-timeout 2 --max-time 5` + `HEALTH_TIMEOUT=180` 秒到点即判失败。
- **发布失败必须回到发布前的样子**：停新色、按上一条成功记录把旧色起回来；若已经切过 nginx 上游，
  还要把上游切回旧色并 reload，否则 nginx 指着新色、记录停在旧色，下一次回滚会被一致性校验挡住只能人工改文件。
- **`deploy/active.conf` 是 bind mount 的单文件，必须原地覆盖**：`sed -i` 会换 inode，
  容器里读到的仍是旧内容（reload 后上游没变）；脚本用 `cat 临时文件 > active.conf` 保 inode。
- **`bash` 走哪一份要分清**：本机 PATH 上的 `bash` 是 WSL 的（`/mnt/c/...` 路径），
  WSL 未开 docker 集成时 `docker compose` 报 `could not be found in this WSL 2 distro`；
  跑这两个脚本用 Git Bash（`D:\软件\Git\bin\bash.exe`）。
- **预发必须叠加覆盖层**：`deploy/compose.yml` 只放开发默认值（`LOG_LEVEL=DEBUG`、CORS 只放行 5173），
  预发要走 `-f deploy/compose.yml -f deploy/compose.staging.yml`，否则起来是 DEBUG 且 8081 被 CORS 拦。
  compose 没有单文件内按 `APP_ENV` 分支取默认值的能力，别再尝试把两者塞回一个 `environment` 块。
- **数据卷名随项目名变化**：合并 compose 后开发卷为 `study-buddy-dev_app-data`、预发卷为
  `study-buddy-staging_app-data`（旧卷 `study-buddy-dev_dev-data`、`study-buddy-staging_staging-data` 仍在）。
  在旧环境直接 `up` 会挂新卷、表现为空库，迁移方法见 `README.md`「容器化与发布」。
- `start_preview.py` 默认只监听 `127.0.0.1`（曾是对外 `0.0.0.0`）：局域网访问要显式 `PREVIEW_HOST=0.0.0.0`，
  容器里则始终监听 `0.0.0.0`（`Dockerfile` 的 `CMD` 决定），两处不要混为一谈。
- **本机未激活 venv 时 PATH 的 `python` 是全局解释器**：缺 `fitz` 等项目依赖，
  `python scripts/start_preview.py` 会报 `ModuleNotFoundError: No module named 'fitz'`；
  跑质量门、预览、脚本统一用 `.venv/Scripts/python.exe`（或先激活 `.venv`）。

下一轮该做什么（按优先级）：

1. 配远程 `LLM_BASE_URL`/`LLM_API_KEY` 做远程 API 实测，并跑 214 页风险页全量视觉解析（本地 Ollama `qwen3.5:9b` 文本/思考、`qwen3-vl:8b-instruct` 视觉已用合成页与真实风险页 2/3 实测通过，见 `CHECKLIST.md` 第 5 节；全量与远程未做）；另待定本地思考模式下资料问答的 300 秒超时策略（解析中删除空间/文档的取消与残留清理已修复并有回归测试）。
2. 11–13（报告/PPT、四六级/考证、配置打包迁移）与多用户/公网部署均未开工，启动前先与用户确认范围；
   05–10 的模型增强（如多轮自由对话、更多工具接入）同样需先确认；旧六标签从界面移除与新布局须先与用户确认方案。
