# study-buddy · AI 学习空间

以「空间」为数据边界的本地 AI 学习助理：资料 → 考点 → 每日清单 → 空间画像，形成闭环。
后端 FastAPI + SQLAlchemy + SQLite，前端 React 19 + TS + Vite，单用户本地/局域网运行，无登录。

三份文档各司其职，改动前先读：

| 文件 | 作用 |
|---|---|
| [AGENTS.md](AGENTS.md) | 工程规则唯一来源：技术栈、分层、命名、契约、数据、异常、质量门、**交接说明（第 12 节）** |
| [PRD.md](PRD.md) | 需求：课程 → 智能体能力映射、智能体自身特点、已确认决策、红线 |
| [CHECKLIST.md](CHECKLIST.md) | 事实：逐条可验证的现状，未验证项保持未勾选 |

快速开始：

```bash
bash scripts/quality-gate.sh      # lint → 类型 → 测试 → 构建 → 安全扫描 → 契约，全绿再动代码
bash start-preview.sh             # http://127.0.0.1:5173（前端已构建，FastAPI 同源托管）
```

测试素材（29 份真实课程 PDF，35.3 MB，不入仓库）：

```bash
gh release download materials-v1 --pattern sample-materials.zip --dir ./materials
cd materials && unzip -q sample-materials.zip -d pdfs
```

素材说明见 [Release materials-v1](https://github.com/Undefined-TSK/study-buddy/releases/tag/materials-v1)：
329 页中 111 页可直接入库、214 页需视觉模型兜底、4 页需 OCR，这是真实数据分布，不是解析器故障。

容器化：`docker compose -f deploy/compose.dev.yml up -d --build`；
生产蓝绿发布 `bash scripts/release.sh <tag>`，回滚 `bash scripts/rollback.sh`。

当前边界：实现课程 01–04（资料入库、考点归纳、每日清单、空间画像）；05–14 属下一轮。
视觉模型通道已实现，但未配置 `LLM_BASE_URL`/`LLM_API_KEY`，风险页仍隔离。
