# 工程清单

> 只记可验证的事实。`[x]` = 已运行/已实测通过，`[ ]` = 未做，`[~]` = 部分完成。
> 用于发布记录与交接，不写需求讨论。规则见 `AGENTS.md`，需求见 `PRD.md`。

## 0 环境与工程地基

- [x] 目录分离：`backend/`（FastAPI）与 `frontend/`（React）
- [x] 后端依赖装 `backend/vendor`，`PYTHONPATH=backend/vendor` 可运行
- [x] 前端依赖 `frontend/node_modules` 可安装、可构建
- [x] `start-preview.sh` 用 `setsid` 启动，PPID=1，实测返回 200
- [x] 页面与 API 同端口 5173，FastAPI 同源托管 `frontend/dist`
- [x] 日志写 `storage/logs/`，PID 写 `storage/runtime/`
- [x] `.gitignore` 排除 `vendor/ node_modules/ dist/ storage/ .env`
- [x] 清理过期产物：删除旧探针向量库 2 个、孤儿 parsed/spaces 目录 9 个
- [x] 清理死代码：`document_service.utc_now`、`errors.IngestionFailed`、4 处未使用 import
- [x] 干净克隆可独立跑通：`git clone` → `pip install -e "backend[dev]"` → `npm ci` → 质量门退出码 0、51 项测试通过（Python 3.12 实测）
- [x] 仓库不含 `vendor/ storage/ dist/` 与任何样本数据；新环境是空库，首启自动建表并下载嵌入模型

## 1 规则与注入（每轮任务前置）

- [x] `AGENTS.md` 为规则唯一来源（技术栈、分层、命名、契约、数据、配置、异常、前端、质量门、产品边界）
- [x] `.cursorrules` 只保留 7 条硬约束并指向 `AGENTS.md`，不重复正文
- [x] `/workspace/AGENTS.md` 工作区级通行规则
- [x] `/workspace/.trae/hooks.json` 注册 `UserPromptSubmit` 注入
- [x] `/workspace/.trae/hooks/inject-rules.sh` 实测输出 6642 字节，超长自动截断
- [x] 规则逐条对齐原始要求：目录结构、命名、统一响应、禁硬编码密钥、禁省异常、分层边界、契约先行、测试金字塔、三环境、零停机、幂等与对账

## 2 接口契约

- [x] `backend/app/schemas.py` 为契约唯一来源，共 15 条路径
- [x] `scripts/export_contract.py` 导出 `contracts/openapi.json`
- [x] `frontend/scripts/generate-contract.mjs` 生成 24 个 TS 类型
- [x] `frontend/src/types.ts` 只做再导出，手写接口类型已删净
- [x] 前端路由用 `buildPath("/api/...")` + `ApiRoute` 字面量约束，幻影接口编译期报错
- [x] 契约测试：快照一致、路由存在、生成类型不漂移（3 项）

## 3 后端

- [x] 分层 `routers → services → repositories → models`，无反向依赖
- [x] 统一错误信封 `{"error":{"code","message","details"}}`，禁裸 `HTTPException`
- [x] 错误码：`SPACE_NOT_FOUND`/`SPACE_NAME_TAKEN`/`SPACE_NAME_MISMATCH`/`DOCUMENT_NOT_FOUND`/`DOCUMENT_NAME_TAKEN`/`VALIDATION_ERROR`/`UNSUPPORTED_MEDIA_TYPE`/`FILE_TOO_LARGE`/`INVALID_PDF`/`REVIEW_PAGE_NOT_FOUND`/`STUDY_TASK_NOT_FOUND`/`INGESTION_CONFLICT`/`LLM_NOT_CONFIGURED`/`LLM_REQUEST_FAILED`
- [x] 配置集中在 `app/config.py`，`APP_ENV`/`STORAGE_DIR`/`DATABASE_URL`/`VECTOR_DIMENSIONS` 等启动即校验，非法直接失败
- [x] 迁移 append-only：`0001`/`0002`/`0003`，篡改已发布迁移启动即报错，老库可原地升级
- [x] 唯一约束落 DB：`spaces.name`、`documents(space_id,name)`、`topics(space_id,title)`、`study_tasks(space_id,scheduled_on,title)`
- [x] 上传事务：先落盘再提交，失败回滚并删除残留文件
- [x] 分页统一 `limit`（默认 20，上限 200）/`offset`
- [x] 上传校验：扩展名 + MIME + `%PDF` 头 + 25MB 上限
- [x] 后台解析队列：进程内单 Worker，状态机 `stored → parsing → ready/partial_ready/needs_review/failed`
- [x] `POST /api/documents/{id}/reparse` 幂等重解析（`document_id` 为幂等键）

## 4 前端

- [x] 四面板：资料 / 考点 / 计划 / 画像，`role="tablist"` + `aria-selected`
- [x] 资料列表显示解析状态徽标、页数、切片段数、待复核页数、失败原因
- [x] 解析中自动轮询刷新（2.5s），完成后停止
- [x] 上传、重命名、删除、重解析、查看原文、查看审阅图
- [x] 考点列表：权重条、页码出处、原文摘录、来源标记（本地/模型）
- [x] 计划面板：天数 + 开始日期生成、按日分组、点击勾选完成
- [x] 画像表单：考试日期、每日分钟、基础自评、薄弱考点多选、备注
- [x] 统一请求封装 `api.ts`：错误信封解析、网络异常兜底、`limit/offset` 查询
- [x] `tsc --noEmit` + `vite build` 通过（产物 3 文件 301KB）
- [x] 浏览器实测：四标签切换正常，控制台零报错
- [x] 色值全部收敛为令牌：113 个裸十六进制 + 16 处 `rgba()` → 25 个语义令牌，构建后残留裸色值 0
- [x] 深色模式跟随系统：`@media (prefers-color-scheme: dark)` 只翻转令牌值，`theme-color` 与 `color-scheme` 同步
- [x] 对比度实测：代码里实际出现的 19 组「文字/底色」令牌组合，浅色与深色两套下全部 ≥ 4.5:1（WCAG AA）
- [x] 焦点态保留 `outline: 3px solid` + `offset 3px`，描边色改为令牌，深色下同样可见
- [x] `prefers-reduced-motion` 关闭动画与过渡；`(pointer: coarse)` 下交互目标抬到 40×40
- [~] 间距未统一刻度：实际取值 1–50px 手调，未收敛到 4px 体系；改动会牵动全部布局，留给独立设计轮次

## 5 解析与向量

- [x] PyMuPDF 逐页探针：可见字符、坏字符、PUA、图片、表格、公式候选
- [x] 风险页渲染 PNG 到 `parsed/<doc>/review/`，`GET /api/documents/{id}/review/{page}` 返回 200
- [x] 真实课件实测：《5.1 定积分的概念》20 页 → 3 段文本入库、17 页风险页、状态 `partial_ready`
- [x] 视觉解析适配器：渲染 → 多模态请求 → JSON Schema 校验 → 单页失败隔离
- [x] 视觉解析接入 ingestion：成功页追加 chunk，标签 `llm-vision-structured`
- [x] Qdrant 双集合 + FastEmbed 512 维，payload 带 `space_id`/`document_id`/页码/哈希/解析器
- [ ] 配置真实 `LLM_BASE_URL` / `LLM_API_KEY` 后跑通风险页实测（当前无密钥）
- [x] 其余 28 份素材批量探针：329 页 → 111 页可直接入库（33.7%）、214 页需高级解析、4 页需 OCR
- [x] 素材来源固定为 Release `materials-v1`（`sample-materials.zip`，35,305,117 字节，下载实测 200），不入仓库
- [x] 只有 3 份文件能产出可用文本：《1元四六级资料包》88/97 页、《四级模拟1试题》8/8 页、积分系列零散页；其余 22 份为扫描件或公式字体缺 ToUnicode
- [x] 风险主因定量：`bad_character_ratio_exceeded`+`private_use_area` 214 页、`unreliable_table_structure` 9 页、`low_visible_text_with_page_image` 4 页（答题卡）
- [x] 结论：单靠本地解析覆盖不了真实素材，视觉模型通道是必需项；未配密钥前这些页保持隔离，不入检索

## 6 考点 / 计划 / 画像

- [x] 本地启发式归纳：真实课件产出 8 条考点，页码与摘录齐全
- [x] 重复分析幂等：第二次 `created=0`
- [x] 大模型归纳通道：结构化输出 + 失败自动回退本地并记录原因
- [x] 计划生成：7 天 21 条任务，考点不足时明确提示重复策略
- [x] 计划幂等：同参数二次生成 `created=0`
- [x] 跨空间任务访问被 404 `STUDY_TASK_NOT_FOUND` 拦截

## 7 测试

- [x] `pytest` 51 项全部通过（本地 3.14 与独立 3.12 环境各跑一遍）
- [x] 导入健康检查 2 项：模块导入、类体注解不得被同名方法遮蔽（正反向验证，移除修复后能抓到 5 处）
- [x] 契约测试 3 项（快照、路由、类型漂移）
- [x] 迁移测试 3 项（顺序幂等、篡改拦截、老库升级）
- [x] 集成测试：唯一冲突、分页、级联删除、空间隔离、状态流转
- [x] LLM 客户端 6 项（结构化输出、schema 降级、非法 JSON、未配置、工具注册、工具隔离）
- [x] 视觉解析 6 项（风险页解锁、失败隔离、公式块、越界页、未配置）
- [x] lint 基线钉在 `backend/pyproject.toml`：`ruff check app tests` 全绿（E/F/I/UP/B/SIM/RUF，豁免 B008 与迁移文件 E501）
- [x] 质量门脚本 `scripts/quality-gate.sh` 实测退出码 0：lint → 类型 → 测试 → 构建 → 安全扫描 → 产物与契约
- [x] 安全扫描 6 条规则反向自测全部命中（SEC001–SEC006），当日扫描 58 个文件 0 命中
- [ ] 前端组件测试（当前以浏览器实测替代）
- [ ] E2E 自动化（当前手工浏览器验证）

## 8 部署

- [x] 静态站点已发布：https://37t8in0q355qadzuyhn.traesite.cn（仅自己可见，301.27 KB）
- [x] 确认平台只支持静态与 Node.js 20，Python 后端无法直接发布
- [x] 本地全功能预览 `http://127.0.0.1:5173` 可访问
- [x] `Dockerfile` 多阶段：`node:20-slim` 构建前端 + `python:3.12-slim` 运行，依赖只读 `backend/pyproject.toml`（可编辑安装保证 `frontend/dist` 与 `storage` 路径正确），非 root 用户、内置 `/api/health` 健康检查
- [x] `.dockerignore` 排除 `.env*`、`backend/storage`、`vendor`、`node_modules`、`dist`（由安全扫描 SEC008 守卫）
- [x] 三套配置同码不同值：`deploy/compose.dev.yml`（DEBUG、5173、独立卷）、`compose.staging.yml`（INFO、8081）、`compose.prod.yml`（蓝绿 `app-blue`/`app-green` + nginx 网关 8080）
- [x] 密钥只走 `${VAR:-}` 注入，不落 compose 文件、不进镜像、不进日志
- [x] 零停机脚本 `scripts/release.sh`：起目标色 → 60 次健康轮询 → 切 nginx 上游 → 停旧色 → 写发布记录
- [x] 一键回滚脚本 `scripts/rollback.sh`：读 `backend/storage/runtime/releases.log` 回到上一版镜像与颜色
- [x] 服务器端不直接暴露容器：蓝色/绿色仅绑定 `127.0.0.1:8081|8082` 供健康检查，对外只有网关
- [x] 反代模板生成与上游切换的 sed 逻辑实测通过（`__UPSTREAM__` → `app-blue` → `app-green`）
- [x] CI 模板 `.github/workflows/ci.yml`：调用同一份 `quality-gate.sh`，另有镜像可构建校验
- [x] 仓库推送到 https://github.com/Undefined-TSK/study-buddy（`main`，85 文件，敏感目录 0 命中）
- [x] 远端 CI 真实跑通：`quality-gate` 与 `image`（`docker build`）两个作业均 success
- [x] CI 首跑抓到两个只有 3.12 才暴露的缺陷并已修复：类体注解被同名方法遮蔽、依赖未锁导致契约快照漂移
- [x] 依赖锁到已验证版本后，独立 Python 3.12 虚拟环境重装复跑 51 项全过
- [ ] 容器起服务与蓝绿切换演练：CI 只验证了镜像能构建，运行态仍需 docker 环境
- [ ] 蓝绿切换与回滚的端到端演练：同上，未执行

## 9 剩余工作

- [x] 步骤 6：质量门、CI 模板、Dockerfile、三套 compose、蓝绿与回滚脚本
- [ ] 步骤 7：视觉模型实测（无端点，标记未验证）、其余 28 份素材批量探针
- [ ] 步骤 8：深浅色模式、间距刻度统一、动效与无障碍打磨
- [ ] 推仓库并在远端真跑一次 CI（等用户指令）
- [ ] 文档定稿：本文件与 `PRD.md` 的版本记录
