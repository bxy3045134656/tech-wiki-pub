# Claw Code 项目分析

> ultraworkers/claw-code — 186k Stars，史上最快突破 100K 的仓库

**完整笔记：** `raw/notes/2026-04-20_claw-code项目分析.md`

## 核心要点
- Rust 实现的自主软件开发框架
- 三部分架构：OmX（工作流）+ clawhip（事件路由）+ OmO（多 Agent 协调）
- **可借鉴：** 自动上下文压缩（10K tokens 触发）、会话轮转（256KB 切割）、故障恢复食谱
- 完整 MCP 协议实现（104.9 KB）
- 核心哲学：代码产出不是瓶颈，稀缺的是架构清晰度和任务拆解能力
