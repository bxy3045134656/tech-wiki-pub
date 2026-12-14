# 摘要：LLM Wiki 研究记录

**源文件：** [[raw/notes/2026-04-16_llm-wiki-research]]
**提取日期：** 2026-04-16

## 系统概述

研究 Karpathy LLM Wiki 模式和 lewislulu/llm-wiki-skill（292 stars），设计中文友好的融合方案。

## 关键发现

1. **Karpathy 核心理念：** wiki 是持久、复利的产物，不是 RAG
2. **三层架构：** raw（只读）→ wiki（LLM 写）→ schema（指导规则）
3. **好设计：** 文件拆分规则、mermaid 强制、大文件指针、审计系统、每日日志
4. **我们的优势：** FAISS 向量检索 + 6 信号加权 + 自动遗忘 + 中文友好

## 关联概念

[[Karpathy]] · [[LLM_Wiki]] · [[知识复利]] · [[审计系统]] · [[DreamWeave]]
