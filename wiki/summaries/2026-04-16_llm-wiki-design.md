# 摘要：LLM Wiki 架构设计

**源文件：** [[raw/notes/2026-04-16_llm-wiki-design]]
**提取日期：** 2026-04-16

## 系统概述

基于 Karpathy LLM Wiki 模式的中文知识库系统，融合 DreamWeave 向量检索。核心思路：知识会复利——每次导入/查询都让 wiki 更丰富。

## 关键架构

1. **五大操作：** scaffold（创建）、ingest（导入）、query（查询）、compile（编译）、lint（检查）
2. **三层结构：** wiki/concepts（概念页）、wiki/entities（实体页）、wiki/summaries（摘要页）
3. **与 DreamWeave 协作：** wiki/ → FAISS 索引进底层，FAISS → raw 源给上层
4. **文件拆分规则：** 单页 400-1200 字，超过自动拆子文件夹

## 关联概念

[[LLM_Wiki]] · [[Karpathy]] · [[DreamWeave]] · [[知识库编译]] · [[wikilink]]
