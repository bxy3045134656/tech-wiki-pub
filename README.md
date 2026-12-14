# tech-wiki (公开版)

个人技术知识库的**引擎 + 技术内容**公开副本，配套 OpenClaw skill 使用。

## 里面有什么

- `SKILL.md` — 知识库 Schema：目录职责、L0/L1 摘要导航、写入规约、语义检索约定
- `scripts/` — 工具链
  - `kb_index.py` — 分块 + 向量索引 + 语义检索（bge-m3，Ollama/llama-embed 兼容）
  - `kb_abstract.py` — 生成目录级 `L0 .abstract.md` / `L1 .overview.md` 摘要
  - `build_graph_v3.py` / `build_graph_v2.py` — wikilink 图谱构建
  - `incremental_compile.py` — 增量编译
  - `extract_pdf.py` — PDF 文本抽取
- `web-lite/` — 零依赖只读前端：文件树 + Markdown 渲染 + 语义搜索 + 知识图谱
- `wiki/` — 86 篇技术笔记：嵌入式、FPGA/信号处理、PCB、AI/Agent、踩坑记录、复用的 guides

## 设计要点

**两级上下文导航**省 token：先读目录的 `.abstract.md`（一句话）判断相关性，再看 `.overview.md`（清单 + 每篇一行摘要），确认相关才读原文。

**检索**：`kb_index.py search "问题" --top 8`，分块余弦相似度，0.6 以上相关，`raw/inbox/` 原料自动降权。

## 隐私

本仓库为公开版：不含个人财务/健康/职业档案、原始聊天归档、客户与同事的真实姓名和联系方式；地址与电话已脱敏。
如需完整个人库，请在你自己的私有实例里维护。
