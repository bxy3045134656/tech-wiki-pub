# OpenClaw 记忆与 Agent 架构

> OpenClaw 源码深度分析（2026.4.15 版本）

**完整笔记：** `raw/notes/2026-04-20_OpenClaw记忆与Agent架构分析.md`

## 核心要点
- **三层记忆：** L0 短期候选 → L1 梦境整理 → L2 深度提升
- **三阶段睡眠：** Light（快速整理）→ REM（叙事日记）→ Deep（深度提升）
- **核心扩展：** active-memory（50.3KB）、memory-wiki（40.1KB）、memory-core（28.8KB）
- **短期记忆提升机制：** 对话片段评分 → 排名 → 自动提升
- **借鉴方向：** 记忆评分系统、Agent 间通信、自动遗忘机制
