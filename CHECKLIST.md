# 工程清单

> 版本 0.6 ｜ 2027-01-02
> 只记可验证的事实。`[x]` = 已运行/已实测通过，`[ ]` = 未做，`[~]` = 部分完成。
> 用于发布记录与交接，不写需求讨论。规则见 `AGENTS.md`，需求见 `PRD.md`。

## 0 环境与工程地基

- [x] 目录分离：`backend/`（FastAPI）与 `frontend/`（React）
- [x] 后端依赖装进 `.venv`（`pip install -e "backend[dev]"`）；旧云开发机的 `PYTHONPATH=vendor` + `backend/vendor` 方案已废弃，本机不可复现
- [x] 前端依赖 `frontend/node_modules` 可安装、可构建
- [x] `scripts/start_preview.py` 后台拉起 uvicorn 并轮询 `/api/health`，实测返回 200
- [x] `start_preview.py` 默认监听收窄为 `127.0.0.1`（原先对外 `0.0.0.0`）；局域网访问需显式 `PREVIEW_HOST=0.0.0.0`，端口仍用 `PREVIEW_PORT`（默认 5173）覆盖；容器内由 `Dockerfile` 的 `CMD` 监听 `0.0.0.0`，不受此默认值影响
- [x] 页面与 API 同端口 5173，FastAPI 同源托管 `frontend/dist`
- [x] 日志写 `backend/storage/logs/`，PID 写 `backend/storage/runtime/`
- [x] `.gitignore` 排除 `.venv/ node_modules/ dist/ storage/ .env`
- [x] 清理过期产物：删除旧探针向量库 2 个、孤儿 parsed/spaces 目录 9 个
- [x] 清理死代码：`document_service.utc_now`、`errors.IngestionFailed`、4 处未使用 import
- [x] 干净克隆可独立跑通：`git clone` → `pip install -e "backend[dev]"` → `npm ci` → 质量门退出码 0（Python 3.12 实测）
- [x] 仓库不含 `.venv/ storage/ dist/` 与任何样本数据；新环境是空库，首启自动建表

## 1 规则与注入（每轮任务前置）

- [x] `AGENTS.md` 为规则唯一来源（技术栈、分层、命名、契约、数据、配置、异常、前端、质量门、产品边界）
- [x] `.cursorrules` 只保留 7 条硬约束并指向 `AGENTS.md`，不重复正文
- [x] 规则逐条对齐原始要求：目录结构、命名、统一响应、禁硬编码密钥、禁省异常、分层边界、契约先行、测试金字塔、三环境、发布可回滚、幂等与对账（原「零停机」口径已于 2027-01-01 调整为单色滚动重启，秒级停机，原因见第 8 节）
- [ ] 旧云开发机的 `/workspace/.trae/hooks/inject-rules.sh` 每轮自动注入：**不在仓库内、本机不可复现**，规则改由 `AGENTS.md` 与 `.cursorrules` 承载（需要时人工对齐第 0 节）

## 2 接口契约

- [x] `backend/app/schemas.py` 为契约唯一来源，共 33 条路径 / 40 个操作（含 05–10 的 mastery / errors / explain / tutoring / verify / mock-exams / flashcards 等 16 条、Agent 独立改名 `PATCH /api/spaces/{space_id}/agent`，以及资料问答 `POST /api/spaces/{space_id}/agent/ask`）
- [x] `scripts/export_contract.py` 导出 `contracts/openapi.json`
- [x] `frontend/scripts/generate-contract.mjs` 生成 65 个 TS 类型
- [x] `frontend/src/types.ts` 只做再导出，手写接口类型已删净
- [x] 前端路由用 `buildPath("/api/...")` + `ApiRoute` 字面量约束，幻影接口编译期报错
- [x] 契约测试：快照一致、路由存在、生成类型不漂移（3 项）

## 3 后端

- [x] 分层 `routers → services → repositories → models`，无反向依赖
- [x] 统一错误信封 `{"error":{"code","message","details"}}`，禁裸 `HTTPException`
- [x] 全局 500 兜底处理器补 `logger.exception`（带 `exc_info`），`tests/test_api.py` 断言 500 响应的同时日志里有堆栈；响应体 `details` 固定 `null`，不回传异常类名（`tests/test_api.py` 同时断言正文里没有异常类名）
- [x] 错误码共 24 个（`AppError` 基类自带 `INTERNAL_ERROR`，另有 23 个子类声明各自 code；`ROUTE_NOT_FOUND`、`HTTP_<status>` 由 404/兜底分支生成，不在声明式错误码内）：`INTERNAL_ERROR`/`VALIDATION_ERROR`/`SPACE_NOT_FOUND`/`SPACE_NAME_TAKEN`/`SPACE_NAME_MISMATCH`/`DOCUMENT_NOT_FOUND`/`DOCUMENT_NAME_TAKEN`/`DOCUMENT_FILE_MISSING`/`UNSUPPORTED_MEDIA_TYPE`/`FILE_TOO_LARGE`/`INVALID_PDF`/`REVIEW_PAGE_NOT_FOUND`/`STUDY_TASK_NOT_FOUND`/`INGESTION_CONFLICT`/`CROSS_SPACE_ACCESS`/`LLM_NOT_CONFIGURED`/`RETRIEVAL_NOT_CONFIGURED`/`LLM_REQUEST_FAILED`/`TOPIC_NOT_FOUND`/`PRACTICE_SESSION_NOT_FOUND`/`PRACTICE_SESSION_CLOSED`/`ERROR_RECORD_NOT_FOUND`/`REVIEW_CARD_NOT_FOUND`/`UNSUPPORTED_EXPRESSION`（2027-01-02 重新统计：声明式子类 23 个 + 基类 1 个）
- [x] 配置集中在 `app/config.py`，`APP_ENV`/`STORAGE_DIR`/`DATABASE_URL`/`VECTOR_DIMENSIONS` 等启动即校验，非法直接失败；`APP_VERSION` 已对齐文档版本 `0.6.0`，`backend/pyproject.toml` 的 `version` 同为 `0.6.0`（`frontend/package.json` 的 `version` 已由 `b5a89a7` 从 `0.1.0` 对齐到 `0.6.0`，依赖未动）
- [x] SQLite 连接事件逐个连接设 `PRAGMA foreign_keys=ON`、`journal_mode=WAL`、`busy_timeout=5000`；`tests/test_database.py` 断言新连接 `journal_mode == "wal"`、`busy_timeout == 5000`、`foreign_keys == 1`，并断言 `dispose` 后重连仍生效
- [x] 迁移 append-only：`0001`/`0002`/`0003`/`0004_practice_chain`（业务表 11 张），篡改已发布迁移启动即报错，老库可原地升级（`test_migrations.py` 断言 `0004` 与 5 张新表）
- [x] 唯一约束落 DB：`spaces.name`、`documents(space_id,name)`、`topics(space_id,title)`、`study_tasks(space_id,scheduled_on,title)`
- [x] 上传事务：先落盘再提交，失败回滚并删除残留文件
- [x] 分页统一 `limit`（默认 20，上限 200）/`offset`
- [x] 上传校验：扩展名 + MIME + `%PDF` 头 + 25MB 上限
- [x] 后台解析队列：进程内单 Worker，状态机 `stored → parsing → ready/partial_ready/needs_review/failed`
- [x] `POST /api/documents/{id}/reparse` 幂等重解析（`document_id` 为幂等键）
- [x] 工具注册表 `backend/app/llm/tools.py` 提供 `ToolSpec`/`ToolRegistry`/`build_space_tools`，只注册空间内只读工具 `search_material`、`list_topics`（按 PRD D-21 保留）；**空间改为服务端按请求上下文注入**（`build_space_tools(space_id=...)` 必填），`space_id` 不再出现在模型可见参数表里，模型自带 `space_id` 一律 403 `CROSS_SPACE_ACCESS`，注入的空间不存在则 404 `SPACE_NOT_FOUND`，注入的嵌入服务/向量库缺失则 503 `RETRIEVAL_NOT_CONFIGURED`（`tests/test_llm.py` 两种降级形态各断言一次）；检索向量走 `FastEmbedVectorService.embed_query`（真实 `TextEmbedding.embed`，非虚构的 `embed()`）；**已在生产链路启用**：资料问答 `AgentService.ask` 经 `build_space_tools` 调用 `search_material` 检索当前空间片段（2027-01-02 单元测试与真实本地模型请求均通过，见第 6、7 节）；`list_topics` 尚无生产调用方

## 4 前端

- [x] 六面板：资料 / 考点 / 计划 / 练习 / 抽背卡 / 画像，`role="tablist"` + `aria-selected`
- [x] 练习面板（`PracticePanel.tsx`）：考点选择、掌握度概览、05 讲透、06 1v1 讲题、07 分步验算、08 错题本（状态筛选 + 重练答对/答错）、09 生成/提交模拟卷
- [x] 抽背卡面板（`FlashcardsPanel.tsx`）：生成抽背卡、正面/显示答案、记得/忘记自评、待复习与总数统计、空态与错误重试
- [x] 资料列表统一显示「待复核」状态、页数、入库段数、未纳入检索页数与失败原因（`partial_ready` 与 `needs_review` 同一状态口径）
- [x] 解析中自动轮询刷新（2.5s），完成后停止
- [x] 上传、重命名、删除、重解析、查看原文、查看待复核页
- [x] 待复核页查看器（`ReviewPagesDialog.tsx`）：按 `GET /api/documents/{id}/ingestion` 的真实风险页逐页翻页，显示文档页码、页状态与隔离原因，支持上一页/下一页与键盘左右键；不修改解析结果；固定高度 `.review-image-frame`，加载/翻页时显示页面草图骨架占位（纸张轮廓 + 文本行 + 进度提示），图片绝对定位铺满画框并 `object-fit: contain`，外层高度不跳变；2027-01-01 真实浏览器实测三份资料（19/23/25 张）全部加载成功、无 404、无控制台报错；1400×900 视口下加载/加载完成/翻页时画框高度均为 504px，1200×900 的整页图完整显示不裁切
- [x] 智能体展示名：创建空间时默认等于空间名；卡片标题显示真实 `agent.display_name`，旁有铅笔图标按钮可单独改名（`PATCH /api/spaces/{space_id}/agent`），改空间名只在智能体未单独改名时跟随；已移除卡片上方的「下一步：分析考点」标签
- [x] 设置入口：侧栏「设置」打开 `SettingsDialog`；外观主题（跟随系统/浅色/深色）与界面动效（跟随系统/减少动效）写入 `localStorage` 的 `study-buddy:appearance`，通过 `data-theme` / `data-motion` 驱动样式，刷新后保持；不写空间数据库（D-23）
- [x] PDF 文件图标：列表行使用独立 SVG 文档形（圆角页面轮廓 + 右上独立折角 + PDF 字样），不再依赖伪元素折角
- [x] 一致性审计（2027-01-01）：OpenAPI 32 条路径 / 39 个操作与 `api.ts` 逐条对照；仅 `/api/health`（基础设施）与 `/api/spaces/{space_id}/practice/sessions`、`/submit`（后端保留契约能力，仅测试调用，前端未封装）未在 `api.ts` 封装，其余全部覆盖；SQLite 已应用迁移 `0001–0004`，11 张业务表与 `models.py` 对齐；本地真实空间 Agent 展示名与空间名一致
- [x] 考点列表：权重条、页码出处、原文摘录、来源标记（本地/模型）
- [x] 计划面板：天数 + 开始日期生成、按日分组、点击勾选完成
- [x] 画像表单：考试日期、每日分钟、基础自评、薄弱考点多选、备注
- [x] 统一请求封装 `api.ts`：错误信封解析、网络异常兜底、`limit/offset` 查询
- [x] `tsc --noEmit` + `vite build` 通过（本机复跑：`useAsyncResource` 重构已入库，类型 0 报错，产物 3 文件）
- [x] 浏览器实测：六标签切换正常，控制台零报错
- [x] 品牌统一（2027-01-02）：页面标题与 description 改为 Study Buddy · 学习搭子、favicon 改为墨绿圆角方块上的浅色书本 + 浅绿对话气泡、侧栏显示 Study Buddy / 你的学习搭子、欢迎页文案对齐资料上传与提问、`frontend/package.json` 包名改为 `study-buddy-frontend`；`tsc --noEmit`、`vite build` 与质量门通过
- [ ] 品牌改动未做真实浏览器复核（本轮避免重型浏览器/E2E，按内存吃紧要求暂缓）
- [x] 空间深链接 `?space=<id>`（`frontend/src/useSpaceRoute.ts`）实测四种行为：带参数打开直达工作台、刷新后仍是同一空间不丢状态、后退回欢迎页/前进回工作台、不存在的 id 显示「找不到这个学习空间」且只能返回列表（用 `replaceState` 换掉坏记录，后退不会再打开）；用查询参数而非路径，因为后端没有 SPA fallback，深路径刷新拿不到 `index.html`
- [x] 色值收敛：`styles.css` 现有 27 个语义令牌（`:root` 27 条含 `--serif` 与两个 `*-rgb` 通道，深色覆盖 26 条），令牌定义行之外无裸十六进制与 `rgba()`（本轮 grep 复核，组件内 0 处；收敛前的「113 个裸十六进制 + 16 处 `rgba()`」为当时统计）
- [x] 深色模式跟随系统并支持显式切换：`@media (prefers-color-scheme: dark)` 只翻转令牌值，`:root[data-theme="dark"]` / `:root[data-theme="light"]` 覆盖设置页选择，`theme-color` 与 `color-scheme` 同步
- [x] 对比度实测：代码里实际出现的 19 组「文字/底色」令牌组合，浅色与深色两套下全部 ≥ 4.5:1（WCAG AA）；本轮新增样式只用语义令牌，无裸色值与 `rgba()`
- [x] 焦点态保留 `outline: 3px solid` + `offset 3px`，描边色改为令牌，深色下同样可见
- [x] `prefers-reduced-motion` 与 `:root[data-motion="reduced"]` 关闭动画与过渡；`(pointer: coarse)` 下交互目标抬到 40×40
- [x] 界面动效性能（2027-01-01）：弹窗遮罩 `.dialog-backdrop` 与移动端顶栏 `.mobile-header` 移除 `backdrop-filter`，按钮与资料行悬停去掉 `box-shadow` 过渡（只保留 `transform` 与颜色过渡）；Playwright 采样弹窗开合、按钮悬停、移动端抽屉全部 0 帧超过 20ms（修复前弹窗 180ms 入场掉 5–6 帧），稳定 60fps
- [~] 间距未统一刻度：实际取值 1–50px 手调，未收敛到 4px 体系；改动会牵动全部布局，留给独立设计轮次

## 5 解析与向量

- [x] PyMuPDF 逐页探针：可见字符、坏字符、PUA、图片、表格、公式候选
- [x] 风险页渲染 PNG 到 `parsed/<doc>/review/`，`GET /api/documents/{id}/review/{page}` 返回 200
- [x] 真实课件实测：《5.1 定积分的概念》20 页 → 3 段文本入库、17 页风险页、状态 `partial_ready`
- [x] 视觉解析适配器：渲染 → 多模态请求 → JSON Schema 校验 → 单页失败隔离
- [x] 视觉解析接入 ingestion：成功页追加 chunk，标签 `llm-vision-structured`
- [x] Qdrant 双集合 + FastEmbed 512 维，payload 带 `space_id`/`document_id`/页码/哈希/解析器
- [x] 本地 Ollama 视觉模型实测（2027-01-02）：合成页 8.38 秒 `status=parsed`（5 块、confidence 0.99）；真实《5.1 定积分的概念》风险页第 2 页 12.47 秒（340 字、9 块、confidence 0.98）、第 3 页 14.89 秒（494 字、9 块、confidence 0.98），公式块结构化；`qwen3-vl:8b-instruct` 在 `LLM_VISION_REASONING_EFFORT=none` 下无 reasoning 输出（probe 8.76 秒，默认采样 2.08 秒），32768 上下文下占 10GB（10%/90% CPU/GPU）；未跑 214 页全量，远程 API 未实测
- [x] 包内 28 份 PDF 批量探针真跑（本轮实测，28 份 0 失败）：329 页 / 11,767 段落 / 217 表格块 → 226 个切片段，全程 20.25 秒；页状态 `ready_text` 111（33.7%）、`needs_advanced_parse` 214、`needs_ocr` 4、`blank` 0
- [x] 素材来源固定为 Release `materials-v1`（`sample-materials.zip`，35,305,117 字节，下载实测 200），不入仓库；包内是 28 份 PDF + 1 个听力 MP3，PDF 合计 23.4 MB，35.3 MB 是含音频的整包
- [x] 切片段产出分布（口径：按「该文档是否产出 ≥1 个切片段」计，不等于「整份可用」）：28 份中 9 份有切片段、19 份为 0，其中 17 份是试卷/答案的全页坏字符超阈或扫描件；有产出的也多为零散页，只有《1元四六级资料包》88/97 页、《四级模拟1试题》8/8 页接近整份可用
- [x] 风险主因定量（本轮实测页数）：`bad_character_ratio_exceeded` 202 页、`private_use_area` 198 页、`unreliable_table_structure` 32 页，另有 `replacement_character` 15 页、`insufficient_visible_text` 4 页（答题卡）；同页可命中多条原因，故合计大于 329 页
- [x] 结论：单靠本地解析覆盖不了真实素材，视觉模型通道是必需项；未配置模型时这些页保持隔离、不入检索；本机未配置 `LLM_BASE_URL` 时 `start_preview.py` 默认注入本地 Ollama 文本与视觉模型参数
- [x] 资料问答链路（2027-01-02）：`POST /api/spaces/{space_id}/agent/ask` + `AgentService.ask`；`build_space_tools` 调用 `search_material` 检索当前空间片段（limit=6、片段截断 400 字），模型结构化输出 `{answer, citations:[{page, excerpt}]}`；服务端归一化空白后逐条校验 page 对应且 excerpt 包含于检索片段，丢弃无效引用并给 warning，最多保留 4 条，answer 截断 4000、excerpt 截断 300；无检索命中返回引导文案且不调用模型；未配置模型抛 `LLM_NOT_CONFIGURED`；空间不存在 404
- [x] 资料问答真实链路验证（2027-01-02，本地 `qwen3.5:9b` + `LLM_REASONING_EFFORT=none`）：已有空间「高等数学 A」请求 11.82 秒返回正确回答，1 条 page 10 引用通过校验、1 条被过滤并 warning；临时空间上传 `math-review.pdf` 入库 `stored → parsing → ready`（5 页 `ready_text`、`chunk_count=5`、`vector_count=5`），问答 39.05 秒返回正确回答，4 条引用通过校验（页 1/2/3/5）、1 条被过滤并 warning；删除临时空间 204 无残留；默认思考模式下同一请求 300 秒读超时（`ReadTimeout`），远程 API 未实测
- [x] 解析中删除空间/文档（2027-01-02 修复）：删除 DB 提交成功后、外部清理前经 `IngestionQueue.cancel` 通知 Worker 协作取消（`submit` 对同一文档去重）；`ingest_document` 在解析/高级解析/嵌入前后检查取消回调，`VisionAdvancedParser.parse_pages` 逐页检查；Worker 取消或发现文档已删除后清理向量、`storage/parsed` 目录、PDF 与空空间目录；文件被占用时 `remove_tree`/`remove_file` 记录告警不再返回 500。回归：`test_delete_while_parsing_cancels_worker_without_residue`（space/document 两组，覆盖正常返回到取消检查与 `IngestionCancelled` 两种路径）、`test_ingest_document_aborts_before_parse_when_cancelled`、`test_vision_parser_stops_between_pages_when_cancelled`，Windows 实测删除返回 204 且最终无目录/向量残留
- [ ] 旧六标签从界面移除与新空间页布局：已确认只从界面移除、后端保留，具体方案待用户确认，尚未动手

## 6 考点 / 计划 / 画像

- [x] 本地启发式归纳：真实课件产出 8 条考点，页码与摘录齐全；该条数是**无密钥下的启发式候选**（章节号、编号标题、定理/定义行命中），有噪声，不等于人工标注的正确考点数
- [x] 重复分析幂等：第二次 `created=0`
- [x] 大模型归纳通道：结构化输出 + 失败自动回退本地并记录原因
- [x] 本地大模型归纳实测（2027-01-02）：`qwen3.5:9b` 默认思考 + `OLLAMA_CONTEXT_LENGTH=32768`，6 段分页样例考点分析 83.27 秒（`source=llm`、4 个考点、`warnings=[]`），12k 字长样例 105.69 秒输出合法 JSON 5 个考点；默认思考 probe 20.84 秒（2934 字推理）、`reasoning_effort=none` probe 0.98 秒；临时库运行，不污染真实数据
- [x] 计划生成：7 天 21 条任务，考点不足时明确提示重复策略
- [x] 计划幂等：同参数二次生成 `created=0`
- [x] 跨空间任务访问被 404 `STUDY_TASK_NOT_FOUND` 拦截

### 练习 → 错误 → 掌握度（05–10，2027-01-01 落地）

- [x] 迁移 `0004_practice_chain` 新增 5 张表：`practice_sessions` / `practice_items` / `error_records` / `topic_mastery` / `review_cards`，全部带 `space_id` 外键级联；迁移测试 3 项通过
- [x] 05 讲透考点（本地摘录式通道）：无出处 / 未配模型时明确 `warnings`，资料不足不编造；`test_explain_citations_hit_pages_and_flag_missing_source` 断言引用页码命中与无出处提示
- [x] 05 大模型讲解实测（2027-01-02）：本地 `qwen3.5:9b` 返回 3 段（是什么 / 为什么 / 怎么用），citation 命中第 6 页原文，`warnings=[]`，耗时 89.53 秒；`_llm_sections` 仍缺单元测试与远程 API 验证
- [x] 06 讲题私教：确定性状态机，前两轮不暴露答案（`hide_answer`），连续两次卡住才揭示完整解答并存 `concept` 错题，答对后结束写 `finished` 并重算掌握度；2 项测试覆盖
- [x] 07 高数验算：安全 AST 数值求值器（四则、`//`、`%`、`^`/`**`、常用函数与 `pi/e`，带范围上限）；固定 10 题样本（5 错算 + 5 正确）定位准确率 **10/10**（一致率 100%）；符号/方程/证明/复数中间结果返回 422 `UNSUPPORTED_EXPRESSION` 且不写错题；结果不符的 200 响应才记 `calculation` 错题
- [x] 08 错题本：判错自动进 `error_records`，同源同类型合并 `occurrence_count`，重练答对转 `resolved`，失败整笔回滚；`test_error_book_records_merges_resolves_and_rolls_back` 覆盖
- [x] 09 自制模拟卷：从本空间考点原文挖空出题（题量可配、按考点轮转），提交自动批改给出总分与逐题对错，判错进错题本；`test_mock_exam_generates_from_space_materials_and_grades` 覆盖
- [x] 10 互动抽背卡：从考点生成正反面卡片，`(space_id, front)` 去重；自评记得/忘记只更新 `due_on`/`interval_days`/`lapses`，`topic_mastery` 不变（D-15 断言通过）；`test_flashcards_schedule_reviews_without_touching_mastery` 覆盖
- [x] 前端练习/抽背卡面板接线：`api.ts` 新增 14 个方法（练习会话创建/提交两个后端路由保留在契约中，前端未用故不封装）、`types.ts` 增补类型别名，组件测试 `PracticePanel.test.tsx`（6 项）与 `FlashcardsPanel.test.tsx`（2 项）
- [x] 独立复核修订（2027-01-01）：修掉提交接口 `resolved_errors` 恒为 0、验算复数中间结果 500/误判、空讲题会话结束写 0/0 掌握度、练习提交未限制会话类型、验算写入未包在事务 try 内、显式空 `topic_ids` 误报无考点、抽背卡待复习数最多显示 100、切换考点未结束讲题会话 8 处；前端删除未使用的两个 `api.ts` 方法；补 4 项回归测试（后端 2、前端 1 新增 + 断言加强 1）
- [ ] 06–10 的模型增强（多轮自由对话、更多工具接入生产请求）、05 的 `_llm_sections` 单元测试与远程 API 实测：**未做**，06–10 仍为本地确定性通道；05 的模型讲解分支已用本地 `qwen3.5:9b` 实测通过（见上条）；资料问答 `/agent/ask` 已接入 `search_material` 生产链路（单轮，真实本地非思考模型验证通过，见第 5 节）

## 7 测试

- [x] `pytest` 90 项全部通过（2027-01-02 Windows 11 + Python 3.12 复跑；含 `test_practice.py` 10 项覆盖 05–10、空间隔离与复核回归、风险页详情接口回归、Agent 独立改名回归，以及本轮新增的模型/思考策略/视觉模型配置回归、`test_agent.py` 6 项资料问答与引用校验/跨空间隔离回归、解析中删除空间/文档的取消与残留清理回归）
- [x] 导入健康检查 2 项：模块导入、类体注解不得被同名方法遮蔽（正反向验证，移除修复后能抓到 5 处）
- [x] 契约测试 3 项（快照、路由、类型漂移）
- [x] 迁移测试 3 项（顺序幂等、篡改拦截、老库升级）
- [x] SQLite 连接测试 2 项（WAL/busy_timeout/外键生效、重连仍生效）
- [x] 全局 500 处理器 1 项（错误信封 + 堆栈落日志）
- [x] 集成测试：唯一冲突、分页、级联删除、空间隔离、状态流转
- [x] LLM 客户端 10 项（结构化输出、schema 降级、非法 JSON、服务端 5xx、未配置、文本模型与 `reasoning_effort=none` 采样、按调用覆盖、思考开启时沿用模型默认温度、未配置时不传 `reasoning_effort`/`temperature`、环境变量模型配置）
- [x] 资料问答测试 `test_agent.py`（6 项，2027-01-02）：真实 SQLite + 迁移 + `VectorStore` + 注入嵌入，LLM 边界用 `httpx.MockTransport`；覆盖检索与引用校验、跨空间隔离且 prompt 不含他空间片段、编造引用被过滤并 warning、无命中不调模型、未配置模型报错、空间不存在；路由 422/404 另断言
- [x] 工具注册表 6 项，全部行为断言（重复注册与未知工具被拒、检索真跑一次命中限定在当前空间、考点只返回当前空间、模型自带 `space_id` 被 403 拒绝、注入空间不存在被 404 拒绝、缺嵌入/向量库报 503）；嵌入侧 2 项（`embed_query` 走 `TextEmbedding.embed`、维度不符报错）
- [x] 视觉解析 10 项（无适配器时风险页隔离、风险页解锁、失败页留在待复核、公式块结构化、单页失败记录、越界页忽略、未配置报错、独立视觉模型配置与关闭、解析前取消中止且不建产物、视觉解析逐页检查取消）
- [x] lint 基线钉在 `backend/pyproject.toml`：`ruff check app tests` 全绿（E/F/I/UP/B/SIM/RUF，豁免 B008 与迁移文件 E501）
- [x] 质量门脚本 `scripts/quality_gate.py` 七步顺序：lint → 类型 → 后端测试 → 前端组件测试 → 构建 → 安全扫描 → 产物与契约；2027-01-02 最新复跑 7/7 全绿（退出码 0，后端 90 项、前端 33 项 / 9 文件、扫描 90 个文件 0 命中、2 个 assets、契约 33 路径 / 65 类型无漂移）
- [x] 安全扫描 8 条规则（SEC001–SEC008）反向自测全部命中，2027-01-02 最新复跑扫描 90 个文件 0 命中
- [x] 前端组件测试 33 例 / 9 文件（`vitest` + jsdom + `@testing-library/react`）：六面板渲染、空态、错误重试、`useAsyncResource`、建空间空名称校验、待复核页查看器（草图骨架/翻页/键盘/失败重试/空态）、智能体默认同名与独立改名、设置切换主题/减少动效并持久化、练习闭环（讲透/讲题/验算/错题重练/模拟卷/切换考点收口会话）与抽背卡自评；重复文案用 `within` 按行收窄（2027-01-01 本机 `npm run test` 全绿）
- [x] Playwright E2E 7 条打真实后端（提交 `0e8ac09` 起，实测记录见 `7fba994`；2027-01-01 补齐练习/抽背卡与新验收修复后复跑 7 passed）：建空间 → 上传 PDF → 已入库（单页 PDF 约 6 秒，校验 PDF 文档形与折角 SVG）、`?space=<id>` 直达与刷新前进后退不丢空间、坏 id 显示错误态、画像「基础自评」键盘焦点环、智能体默认同名与独立改名且刷新保持、设置切换深色/减少动效且刷新保持、练习面板闭环（讲透/讲题/验算/错题重练/模拟卷）、抽背卡生成/翻面自评/刷新持久化；用临时 `STORAGE_DIR` + SQLite 隔离，不碰本地真实数据
- [x] 练习与抽背卡面板的 Playwright E2E 已补齐（2027-01-01，`frontend/e2e/practice-panels.spec.ts`）：真实后端建空间/上传/解析/归纳后，从界面走通讲透、1v1 讲题（答对并结束）、高数验算错题进错题本并重练攻克、模拟卷生成作答批改；抽背卡生成、显示答案、记得自评后刷新仍生效；`npm run test:e2e` 7 passed

## 8 部署

- [~] 云开发机时代发过一个静态站 `https://37t8in0q355qadzuyhn.traesite.cn`（仅界面，无 API）：环境已不存在、**本机不可复现**，不再算交付物；可用入口只有本地预览
- [x] 确认平台只支持静态与 Node.js 20，Python 后端无法直接发布
- [x] 本地全功能预览 `http://127.0.0.1:5173` 可访问
- [x] `Dockerfile` 多阶段：`node:20-slim` 构建前端 + `python:3.12-slim` 运行，依赖只读 `backend/pyproject.toml`（可编辑安装保证 `frontend/dist` 与 `storage` 路径正确），非 root 用户、内置 `/api/health` 健康检查
- [x] `.dockerignore` 排除 `.env*`、`backend/storage`、`frontend/node_modules`、`frontend/dist`（由安全扫描 SEC008 守卫）；其中 `backend/vendor` 是云开发机残留排除项，本机没有该目录，保留无害
- [x] 两套配置：`deploy/compose.yml`（开发默认值：`LOG_LEVEL=DEBUG`、CORS 只放行 5173）、`deploy/compose.staging.yml`（预发覆盖层：`LOG_LEVEL=INFO`、CORS 放行 8081）、`deploy/compose.prod.yml`（`app-blue`/`app-green` 两色定义 + nginx 网关 8080；同一时刻只跑一色）
- [x] 发布口径定为**单色滚动重启**：停旧色 → 起新色 → 健康门 → 切 nginx 上游；不再追求零停机
- [x] 蓝绿双色并行**已证伪**（2027-01-01 实测）：两色共用 `prod-data` 卷，green 启动即退出，日志为 `RuntimeError: Storage folder /data/qdrant is already accessed by another instance of Qdrant client`（Qdrant 本地模式 portalocker 单写者）；SQLite 同样是单写者。并行前提是换 Qdrant 服务端模式与多写者库，不在本轮
- [x] `scripts/release.sh` 单色滚动重启：镜像存在校验 → 停旧色（开始计停机）→ 起新色 → 健康门（HTTP 200 **且响应体 `status=="ok"`**，`degraded` 不放行，墙钟上限 `HEALTH_TIMEOUT=180s`，`curl --connect-timeout 2 --max-time 5`）→ 切 nginx 上游并 reload → 写 `releases.log`（含 `downtime=Ns`）；失败则停新色、按上一条成功记录的 tag 把旧色起回来、nginx 上游切回旧色（未切过则不动）、记 `failed` 并退出 1
- [x] `scripts/rollback.sh`：从 `releases.log` 取最后两条成功记录（当前版 / 上一版，`failed` 行不参与选版），停当前 → 起上一版 → 健康门 → 切 nginx 上游 → 记 `rollback`；每步打印累计耗时，失败则把当前版起回来并把上游切回当前版；记录与 nginx 上游不一致时拒绝执行
- [x] 服务器端不直接暴露容器：蓝色/绿色仅绑定 `127.0.0.1:8081|8082` 供健康检查，对外只有网关
- [x] 反代上游切换改为「模板重生成 + `cat` 原地覆盖」：`deploy/active.conf` 是 bind mount 的单文件，`sed -i` 会换 inode 导致容器里读到的还是旧内容（reload 后上游不生效），脚本已避开
- [x] CI 模板 `.github/workflows/ci.yml`：调用同一份 `scripts/quality_gate.py`，另有镜像可构建校验
- [x] `image` 作业新增 compose 配置校验：`APP_ENV=dev docker compose -f deploy/compose.yml config`、`APP_ENV=staging docker compose -f deploy/compose.yml -f deploy/compose.staging.yml config`、`docker compose -f deploy/compose.prod.yml config` 各解析一次（CI 实测）
- [x] 仓库推送到 https://github.com/Undefined-TSK/study-buddy（`main`）
- [x] 远端 CI 真实跑通：`quality-gate` 与 `image`（`docker build`）两个作业均 success
- [x] CI 首跑抓到两个只有 3.12 才暴露的缺陷并已修复：类体注解被同名方法遮蔽、依赖未锁导致契约快照漂移
- [x] 依赖锁到已验证版本后，独立 Python 3.12 虚拟环境重装复跑全过
- [x] 容器起服务演练（本机 Docker Desktop 29.10.2 + Compose v5.8.1，镜像 `study-buddy:rel-*` 669MB）：`app-blue` 冷启动到 `/api/health` 返回 `status=ok` 约 4 秒
- [x] 单色滚动重启 + 回滚端到端演练（2027-01-01 11:10–11:34 复跑，Git Bash + Docker Desktop 29.10.2 / Compose v5.8.1，同一套 prod compose 与 nginx 网关；耗时取自脚本 `[+Ns]` 打印与 `releases.log`）：

  | 动作 | 命令 | 结果 | 停机 | 每步耗时（累计） |
  |---|---|---|---|---|
  | 基线 | — | `app-green` + `rel-2` 在服务，nginx → `app-green` | — | — |
  | 发布 1 | `bash scripts/release.sh rel-4` | `app-blue` + `rel-4` 在服务，nginx → `app-blue` | 5s | 校验 0s / 网关 1s / 停旧 2s / 起新 4s / 健康门 4→7s / 切流 7s / 完成 7s |
  | 发布 2 | `bash scripts/release.sh rel-5` | `app-green` + `rel-5` 在服务，nginx → `app-green` | 5s | 校验 0s / 网关 0s / 停旧 1s / 起新 2s / 健康门 2→5s / 切流 5s / 完成 6s |
  | 回滚 1 | `bash scripts/rollback.sh` | 回到 `app-blue` + `rel-4`，nginx → `app-blue` | 4s | 一致校验 1s / 停当前 1s / 起上一版 2s / 健康门 2→4s / 切流 4s / 完成 5s |
  | 失败：健康门超时 | `bash scripts/release.sh broken`（`study-buddy:broken` 启动即 `exit 1`） | 180s 内无 `status=ok` → 停新色 → 起回 `app-blue`+`rel-4`（191s 直连恢复 ok）→ nginx 上游保持 `app-blue` 未动 → 记 `failed` → 退出码 1 | 189s（失败窗口对外 502，属预期） | 停旧 1s / 起新 2s / 健康门 2→184s（到点判失败）/ 停新色 184s / 起回旧色 185→191s |
  | 发布 3 | `bash scripts/release.sh rel-5`（验证 `failed` 行不污染选版） | `app-green` + `rel-5` 在服务，nginx → `app-green`；回退目标仍是 `rel-4` | 4s | 停旧 1s / 起新 2s / 健康门 2→5s / 切流 5s / 完成 6s |
  | 回滚 2 | `bash scripts/rollback.sh` | 回到 `app-blue` + `rel-4`，nginx → `app-blue` | 5s | 停当前 0s / 起上一版 2s / 健康门 2→4s / 切流 4s / 完成 5s |
  | 失败：镜像不存在 | `bash scripts/release.sh no-such-tag` | 校验即退出，旧色 `app-blue` 与 nginx 上游均未动，退出码 1 | 0s | 校验 0s 即退出 |

  每次切换后经网关 `http://127.0.0.1:8080/api/health` 均返回 `{"status":"ok","env":"prod","version":"0.6.0",...}`；
  `releases.log` 演练尾段：`rel-4 app-blue released downtime=5s`、`rel-5 app-green released downtime=5s`、
  `rel-4 app-blue rollback downtime=4s`、`broken app-green failed`、`rel-5 app-green released downtime=4s`、
  `rel-4 app-blue rollback downtime=5s`。收尾状态：`app-blue` + `rel-4` 在服务，nginx → `app-blue`，`app-green` 已停。
  镜像说明：`rel-4` 实际构建 23.7s、`rel-5` 命中构建缓存 0.8s（两次构建内容相同），本轮验的是发布机制与失败保护，不是版本差异
- [x] 预发默认值按环境区分：compose 无单文件按 `APP_ENV` 分支能力，改用覆盖层 `-f deploy/compose.yml -f deploy/compose.staging.yml`，宿主环境变量仍可覆盖
- [x] 数据卷改名已在 `README.md`/`AGENTS.md` 说明：合并后为 `study-buddy-dev_app-data`、`study-buddy-staging_app-data`，旧卷 `study-buddy-dev_dev-data`、`study-buddy-staging_staging-data` 未删；旧环境直接 `up` 会起空库，迁移命令见 README
- [x] 密钥只走 `${VAR:-}` 注入，不落 compose 文件、不进镜像、不进日志
- [x] CI 模板 `.github/workflows/ci.yml`：调用同一份 `scripts/quality_gate.py`，另有镜像可构建校验
- [x] `image` 作业新增 compose 配置校验：`APP_ENV=dev docker compose -f deploy/compose.yml config`、`APP_ENV=staging docker compose -f deploy/compose.yml -f deploy/compose.staging.yml config`、`docker compose -f deploy/compose.prod.yml config` 各解析一次（本机无 docker，由 CI 实测）
- [x] 仓库推送到 https://github.com/Undefined-TSK/study-buddy（`main`）
- [x] 远端 CI 真实跑通：`quality-gate` 与 `image`（`docker build`）两个作业均 success
- [x] CI 首跑抓到两个只有 3.12 才暴露的缺陷并已修复：类体注解被同名方法遮蔽、依赖未锁导致契约快照漂移
- [x] 依赖锁到已验证版本后，独立 Python 3.12 虚拟环境重装复跑全过
- [x] 单色滚动重启与回滚的端到端演练已完成，数据见本节上方表格（不再有待验证项）

## 9 剩余工作

- [x] 前置已完成：工作区未提交的前端重构（`useAsyncResource` 抽取）已修到质量门全绿（当时六步，现为七步）并分三个提交入库
- [x] 步骤 6：质量门、CI 模板、Dockerfile、compose、单色滚动重启与回滚脚本
- [x] 推仓库并在远端真跑一次 CI
- [x] 步骤 7 前半：包内 28 份 PDF 批量探针（本轮真跑，结论见第 5 节）
- [x] 步骤 7 后半：视觉模型实测（2027-01-02，本地 `qwen3-vl:8b-instruct` 合成页 + 真实风险页 2/3 均解析成功，见第 5 节；214 页全量与远程 API 仍未做）
- [~] 步骤 8：深浅色模式与减少动效已提供设置入口并可持久化（见第 4 节）；间距刻度统一仍留待独立设计轮次
- [x] 文档版本统一到 0.6 并补日期（2027-01-01）：`AGENTS.md` / `PRD.md` / `CHECKLIST.md` / `README.md`
- [x] 本轮两项改动已完成、实测并提交推送：文档 `67c2940`、后端 `e8d0fb4`、前端 `5ed8db5`，当时 `origin/main` 同步到 `a874f0f`；对应空间深链接（第 4 节）与工具注册表恢复（第 3、7 节）
- [x] 后端技术债 6 项（WAL/busy_timeout、500 堆栈日志、`requires-python` 收窄到 3.12、工具空间隔离与真实嵌入接口、删死代码 `create_schema`、`APP_VERSION=0.6.0`）已推送 `7b373d1`；远端 CI run [53124544559](https://github.com/Undefined-TSK/study-buddy/actions/runs/53124544559) 的 `quality-gate` 与 `image` 两个 job 均 success
- [x] 审查与后端快检遗留 4 项已处理：500 响应 `details` 去掉异常类名（只留通用文案 + 日志）、`tools.py` 缺嵌入/向量库由 500 改 503 `RETRIEVAL_NOT_CONFIGURED`（含错误码表与测试）、`backend/pyproject.toml` 版本 `0.1.0 → 0.6.0`、清理过期预览产物 `backend/storage/runtime/preview.pid` 与 `backend/storage/logs/preview.log`（删除前确认 PID 38492/31724/40228 均已退出、5173/8000/8010 无监听）已推送 `c5e6cf2`；本机质量门七步全绿（后端 62 项、前端 18 项测试通过），远端 CI run [53126837703](https://github.com/Undefined-TSK/study-buddy/actions/runs/53126837703) 的 `quality-gate` 与 `image` 两个 job 均 success
- [x] 发布口径改为单色滚动重启并实测（2027-01-01）：`scripts/release.sh` 重写为「停旧 → 起新 → 响应体健康门 → 切流 → 记录」，`scripts/rollback.sh` 重写为按发布记录取上一版并逐步记时；`AGENTS.md` / `PRD.md` / `README.md` 同步去掉「蓝绿并行/零停机」，写清 Qdrant 本地模式文件锁与 SQLite 单写者为什么不能并行
- [x] 本轮实测踩到并修掉两个脚本缺陷：①`compose_for()` 忘了 `"$@"` 转发，停旧色/起新色两条命令被吞掉、静默不执行；②`sed -i` 改 bind mount 的 `deploy/active.conf` 会换 inode，容器里读不到新上游
- [x] 复跑演练又修掉三个缺陷（2027-01-01，`rel-4`/`rel-5`/`broken` 三次实跑发现）：①健康门 `curl` 没写超时，容器崩溃重启时 docker 代理接受连接却不回包，单次 curl 无限挂住、循环走不完（首跑的失败测试卡了 5 分钟没退出），改为 `--connect-timeout 2 --max-time 5` + 墙钟 `HEALTH_TIMEOUT=180` 秒到点即判失败；②失败收口原先只在直连健康门失败时回补旧色，切流后网关侧不 ok 时把 nginx 留在新色上（对外对不上记录、下次回滚被一致性校验挡住），改为 `abort_release` / `abort_rollback` 统一收口，切过流就切回旧色再 reload；③`deploy/nginx.conf` 注释里也写了 `__UPSTREAM__`，整篇 sed 把注释一起替换掉，生成的 `active.conf` 注释读起来是错的，注释已改写。修完用启动即退出的坏镜像把「健康门超时 → 停新色 → 起回旧色 → nginx 不动 → 记 `failed`」完整走通（数据见第 8 节）
- [x] 前端遗留 3 项已处理并推送 `b5a89a7`：①Toast 同屏可见由 4 条降到 3 条、多余折叠成「还有 N 条通知」，不再压住右下角「保存画像」按钮（待读队列上限 12，动效仍为 180ms 入场）；②`frontend/package.json` `version` `0.1.0 → 0.6.0` 与后端对齐（依赖未动）；③`frontend/e2e/__manual-smoke.spec.ts` 在本机工作区不存在（`git status` 与全盘搜索均无命中），既未收编也未删除，仓库无悬空文件。本机 `tsc --noEmit` / `npm run build` / `npm test`（前端 20 项）/ `npm run test:e2e`（3 项）四项全绿
- [x] 05–10 练习闭环落地（2027-01-01）：后端新增迁移 `0004_practice_chain`、6 个服务（practice/explain/tutoring/verify/exam/flashcard）+ `material_context.py`（错题本逻辑在 `practice_service.py`）、`routers/practice.py` 16 条路由与 10 项测试；前端新增 `PracticePanel.tsx` / `FlashcardsPanel.tsx`、2 个标签页与 8 项组件测试；质量门 7/7 全绿（后端 72、前端 28、扫描 85 个文件 0 命中、契约 31 路径 / 60 类型无漂移）；已推送 `origin/main` 提交 `985eb81`，远端 CI run [53136944277](https://github.com/Undefined-TSK/study-buddy/actions/runs/53136944277) 的 `quality-gate` 与 `image` 两个 job 均 success
- [ ] 11–13（课程报告/PPT、四六级与考证专项、配置打包迁移）：**未开工**，启动前需用户确认范围
- [x] 练习/抽背卡的 E2E 与真实浏览器实测：已补齐（见第 7 节，`frontend/e2e/practice-panels.spec.ts`，E2E 7 条通过）
- [x] 本轮前端验收修复（2027-01-01）：复核页固定画框 + 页面草图骨架（翻页/加载不跳高度、整页图完整可见）、智能体默认同名与独立改名（后端 `PATCH /api/spaces/{space_id}/agent` + 契约 32 路径/62 类型）、移除智能体卡片「下一步」标签、新增设置入口（深色/浅色/跟随系统、减少动效，localStorage 持久化）、重做 PDF 圆角折角图标；已提交推送 `5342889`，质量门 7/7 全绿（后端 74、前端 33、E2E 7、安全扫描 88 个文件 0 命中、2 个 assets、契约 32 路径/62 类型无漂移），远端 CI run [53156200264](https://github.com/Undefined-TSK/study-buddy/actions/runs/53156200264) 的 `quality-gate` 与 `image` 均 success
- [x] 本轮本地大模型接入与思考策略（2027-01-02）：文本/思考 `qwen3.5:9b`、视觉 `qwen3-vl:8b-instruct`；`LLM_REASONING_EFFORT` 留空=模型默认（思考开启）、`none`=关闭并 `temperature=0`，`LLM_VISION_REASONING_EFFORT=none`；超时默认 300 秒；`start_preview.py` 默认注入本地 Ollama 参数，compose 与 `.env.example` 同步；文本与视觉本地实测见第 5、6 节；已提交推送 `0d22ccb`，质量门 7/7 全绿（后端 80 项、前端 33 项、安全扫描 88 文件 0 命中、2 assets、契约 32 路径/62 类型无漂移），远端 CI run [53249979852](https://github.com/Undefined-TSK/study-buddy/actions/runs/53249979852) 的 `quality-gate` 与 `image` 均 success；UI 六标签冻结未改；214 页全量与远程 API 未做
- [x] 本轮动效性能修复（2027-01-01）：去掉弹窗遮罩与移动端顶栏的 `backdrop-filter`、去掉按钮/资料行悬停的 `box-shadow` 过渡，只动画合成属性；已提交推送 `4eaa0ba`，质量门 7/7 全绿（后端 74、前端 33、E2E 7、安全扫描 88 个文件 0 命中、2 个 assets、契约 32 路径/62 类型无漂移），远端 CI run [53157830327](https://github.com/Undefined-TSK/study-buddy/actions/runs/53157830327) 的 `quality-gate` 与 `image` 均 success

## 10 本机交接（2027-01-01，Windows 11）

- [x] 仓库克隆到 `D:\study-buddy`（`main`，克隆时提交 `79a26f3`；验收修复提交 `73c9118`，练习/抽背卡 E2E 提交 `05e5cb4`，本地与 `origin/main` 同步；旧文里记的 `4537d17` 在库中不存在，已纠正）
- [x] 交接时本机无 bash / gh / docker，`quality-gate.sh` 与 `start-preview.sh` 已改写为跨平台 Python 脚本；2027-01-01 起本机补上了 Git Bash 与 Docker Desktop（仍无 `gh`），发布链路因此可以本机实跑
- [x] `python -m venv .venv` + `pip install -e "backend[dev]"` + `npm ci` 在本机装通（PyPI 直连超时，改用阿里云镜像）
- [x] `python scripts/quality_gate.py` 在本机最近一次复跑（2027-01-01，本轮动效性能修复后）七步全绿：`ruff` / `tsc --noEmit` / 后端 74 项 / 前端 33 项（9 个测试文件）/ `vite build` / 安全扫描 88 个文件命中 0 项 / 产物与契约校验通过（2 个 assets，契约 32 路径 / 62 类型无漂移）；浏览器实测复核页画框高度 504px 不跳变、整页图完整显示、设置深色/减少动效持久化、智能体改名刷新保持、无控制台报错；动效帧采样稳定 60fps、无超过 20ms 的帧
- [x] 本轮动效性能修复已提交推送 `4eaa0ba`，E2E 7 条通过；质量门 7/7 全绿，远端 CI run [53157830327](https://github.com/Undefined-TSK/study-buddy/actions/runs/53157830327) 的 `quality-gate` 与 `image` 均 success；本地 `main` 与 `origin/main` 同步
- [x] 前一轮前端验收修复已提交推送 `5342889`，E2E 7 条通过；远端 CI run [53156200264](https://github.com/Undefined-TSK/study-buddy/actions/runs/53156200264) 的 `quality-gate` 与 `image` 均 success；本地 `main` 与 `origin/main` 同步
- [x] 验收修复已提交推送 `73c9118`，Playwright E2E 4 条通过；远端 CI run [53142328290](https://github.com/Undefined-TSK/study-buddy/actions/runs/53142328290) 的 `quality-gate` 与 `image` 均 success
- [x] 练习/抽背卡 E2E 补测已提交推送 `05e5cb4`，E2E 6 条通过；远端 CI run [53149040664](https://github.com/Undefined-TSK/study-buddy/actions/runs/53149040664) 的 `quality-gate` 与 `image` 均 success
- [x] `python scripts/quality_gate.py` 在提交 `c5e6cf2` 上七步全绿：后端 62 项、前端 20 项测试通过，安全扫描 72 个文件命中 0 项，契约无漂移
- [x] `python scripts/quality_gate.py` 在发布链路复跑这一轮（2027-01-01，`1b31bd3` + 本轮脚本收口）七步全绿：`ruff` / `tsc --noEmit` / 后端 62 项 / 前端 20 项（7 个测试文件）/ `vite build`（282.24 kB js，gzip 85.56 kB）/ 安全扫描 72 个文件命中 0 项 / 产物与契约校验通过（2 个 assets，契约无漂移）
- [x] `python scripts/quality_gate.py` 在提交 `e383b8e` 上六步全绿（当时质量门为六步，现为七步），当时 49 项测试通过；本轮复跑 `pytest` 为 62 项通过
- [x] 交接时未提交的前端重构已收尾：`frontend/src/useAsyncResource.ts` 已纳入 git，`api.ts` 与四个面板改动随前端提交入库，`tsc --noEmit` 0 报错
- [x] `python scripts/start_preview.py` 起服务，`/api/health` 与 `/` 均返回 200
- [x] 浏览器实测：空间列表、六面板切换正常，控制台无报错
- [x] 接口冒烟实测：建空间 201、重名 409、缺空间 404、上传 PDF → 解析 3 页 → 3 条向量 → `ready`、考点归纳 9 条、画像 200、计划生成 21 条任务
- [x] 嵌入模型走 `HF_ENDPOINT=https://hf-mirror.com` 下载成功（11.7 秒，512 维）；直连 HuggingFace 会 SSL 失败
- [x] `.gitattributes` 钉死 `eol=lf` 并给契约生成器加换行归一化，修掉 Windows 上 `core.autocrlf` 导致的契约测试误报
- [x] 本机已有 Docker Desktop 29.10.2（Linux 容器）+ Compose v5.8.1：镜像构建、容器起服务、单色滚动重启、回滚均于 2027-01-01 实测通过（数据见第 8 节）；跑 `release.sh`/`rollback.sh` 要用 Git Bash（`D:\软件\Git\bin\bash.exe`），PATH 上的 `bash` 是 WSL 的、未开 docker 集成会报 `could not be found in this WSL 2 distro`
- [x] 本机无 `gh` 但 git 凭据可用：`b14a355`、`e383b8e` 已推送 `main`，CI 两个作业按提交记录均为 success（本轮未联网复查远端）
- [x] 本地 Ollama 文本/思考与视觉模型均已配通并实测：未设 `LLM_BASE_URL` 时 `start_preview.py` 默认注入本地 Ollama 与 `qwen3.5:9b`/`qwen3-vl:8b-instruct`；远程 API 与 214 页全量视觉解析仍未实测
- [x] 本地大模型接入已提交推送 `0d22ccb`，远端 CI run [53249979852](https://github.com/Undefined-TSK/study-buddy/actions/runs/53249979852) 的 `quality-gate` 与 `image` 均 success；预览已重启，`/api/health` 返回 `status=ok` 且两套向量库 `ready`（本机未激活 venv 时 PATH 的 `python` 是全局解释器，启动预览需用 `.venv/Scripts/python.exe scripts/start_preview.py`）
