---
topic: workplace-tooling
kind: topic
updated: 2026-12-04
sources: 3
---

# AI 编码工具与排障实录（2026-11）

> 不是"推荐哪个工具"，而是**实测踩过的坑**。

## 工具链

- **Qwen Code + Qoder（阿里巴巴系）**：2026-11 整合，Qoder 是以 Qwen Code 为底的分发/IDE 形态
- **ChatGPT 与 Codex 之间数据不同步**：两边会话是独立的，别指望自动同步
- **Codex 的 AGENTS.md**：支持全局 + 项目级指令，全局优先加载；Windows `C:\Users\<名>\.codex\AGENTS.md`，Linux `~/.codex/AGENTS.md`
- **B 站视频链接**：直接访问返回 HTTP 412，API 和移动端同样不行 → 用 BibiGPT / 谛听 AI 导出逐字稿再喂给 AI

## 硬件排障实录

- **笔记本 CPU 虚焊判断**（2026-11-13）：症状与判断路径——高负载必蓝屏/死机、固定温度点触发、烤机复现；结合机型已知通病判断。**结论：先烤机复现再报修，别凭感觉**

## 待验证

- Qoder 导出会话的 jsonl schema（九种 type，只取 user/assistant）——已在 2026-12-02 实测，见 knowledge-pipeline

## 来源

- raw/archive-refined-20261204/2026-11/2026-11-11_回顾昨天对话_6af47066.md（Qwen Code / Qoder）
- raw/archive-refined-20261204/2026-11/2026-11-13_回应心情不好_6af70b6a.md（数据同步 + 虚焊）
- raw/archive-refined-20261204/2026-11/2026-11-25_读取视频内容_6b067bdd.md（B 站 412）
