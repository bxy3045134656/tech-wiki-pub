# AI 与 Agent 系统

> LLM 本地部署、Agent 框架、多 Agent 协作。

## 本地模型部署

### llama.cpp
- **Vulkan 加速：** AMD 核显/GPU 通用，编译时 `-DGGML_VULKAN=ON`
- **核显陷阱：** 共用系统内存，35B 模型强行 offload 会崩溃
- **推荐配置：** 9B 模型全 GPU offload（-ngl 99），~17 t/s

相关：[[2026-04-12_Ubuntu_配置经验]]

### GGUF 量化
- **Q4_K_M：** 最均衡的 4bit 量化
- **IQ4_NL：** 较新量化方法，质量更好体积更小

## Agent 框架

### OpenClaw
- 多 Agent 协作开发平台
- Cron 定时任务 + Heartbeat 自检
- 诺诺（秘书）+ Ace（全栈）+ 阿铁（嵌入式）

### DreamWeave
- 语义记忆检索系统（FAISS + bge-large-zh-v1.5）
- 6 信号加权排名 + 自动遗忘
- 与 LLM Wiki 协作：wiki/ → FAISS 索引

相关：[[嵌入式AI转型与多Agent协作]] · [[2026-04-16_llm-wiki-design]]

## 知识库编译

### LLM Wiki 模式（Karpathy）
- 知识会复利，不是 RAG
- 三层架构：raw → wiki → schema
- 文件拆分规则：400-1200 字/页

相关：[[2026-04-16_llm-wiki-research]]

## Agent 配置与管理

Agent 团队的分工、工具配置、自动任务、安全规范见：
- [[Agent系统/index]] — 完整配置
- [[Agent系统/团队分工与配置]] — 团队架构
- [[Agent系统/工具配置大全]] — Cron/编码/API密钥
- [[Agent系统/Heartbeat自动任务]] — 自动任务流程
- [[Agent系统/安全红线]] — 禁止命令/回收站机制