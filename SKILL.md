# 鑫宇技术知识库 - Schema

> 一站式技术知识库，覆盖嵌入式、FPGA、AI/LLM、软件工程等领域。
> 基于 Karpathy LLM Wiki 模式，支持中文、中文 wikilink、Obsidian 兼容。

---

## 范围

本知识库用于管理**鑫宇的个人技术知识**：
- 嵌入式开发（STM32、Zynq、传感器、通信协议）
- FPGA 与信号处理（FIR、FFT、CORDIC、AD/DA）
- AI 与 LLM（本地部署、Agent 框架、向量检索）
- 软件工程（前端、后端、DevOps）
- 编程踩坑经验（每次修 bug 自动记录）
- 创业与产品方向（嵌入式工程师转型）

**不包含：** 项目代码（在 `agents/` 或 Git 仓库）。

**个人专属：** `raw/personal/` 是鑫宇的个人经历、财务、工作状况等敏感信息，只有诺诺（main）能读写，Ace 禁止访问。

---

## 目录结构

```
tech-wiki/
├── SKILL.md                    ← 本文件（Schema，定义范围和规范）
├── log/                        ← 操作日志（每次 ingest/compile 后追加）
├── audit/                      ← 人类反馈收件箱
│   └── resolved/
├── raw/                        ← 不可变源文档（只读，不修改）
│   ├── inbox/                  ← 鑫宇的入口（丢文件到这，我来分类）
│   ├── personal/               ← 鑫宇个人信息（仅诺诺可读，Ace 禁止访问）
│   ├── notes/                  ← 技术笔记、研究记录
│   ├── articles/               ← 网页文章
│   ├── papers/                 ← 学术论文
│   └── refs/                   ← 大文件指针（>10MB 不放入 repo）
├── wiki/                       ← LLM 编译后的知识（可读、可搜索）
│   ├── index.md                ← 主目录（所有页面，按分类列出）
│   ├── concepts/               ← 概念/主题页（按技术栈分类）
│   │   ├── 嵌入式开发.md
│   │   ├── FPGA_信号处理.md
│   │   ├── AI与Agent系统.md
│   │   ├── 创业与产品.md
│   │   └── 编程经验/           ← 按技术栈分类的踩坑记录
│   │       ├── index.md
│   │       ├── PowerShell踩坑.md
│   │       ├── Python踩坑.md
│   │       ├── HTML-JS踩坑.md
│   │       └── OpenClaw踩坑.md
│   ├── entities/               ← 实体页（工具、芯片、人物、项目）
│   │   ├── 工具与芯片.md
│   │   ├── 概念与术语.md
│   │   └── 人物与项目.md
│   ├── summaries/              ← 每篇 raw 笔记的摘要
│   └── graph.json / graph.html ← 知识图谱（自动生）
└── outputs/
    └── queries/                ← 查询答案（可升级为 wiki 页面）
```

---

## 命名规范

### 文件命名
- 使用**中文**优先（如 `嵌入式开发.md`、`FPGA_信号处理.md`）
- 英文术语保留英文（如 `STM32_UART_DMA`、`CORDIC`）
- 日期前缀的笔记保持 `YYYY-MM-DD_标题.md` 格式

### 路径规范
- 概念页：`wiki/concepts/主题名.md`
- 子概念：`wiki/concepts/分类/页面名.md`
- 实体页：`wiki/entities/实体名.md`
- 摘要页：`wiki/summaries/源文件名.md`
- 经验页：`wiki/concepts/编程经验/技术栈踩坑.md`

### wikilink 规范
- 使用 `[[页面名]]` 格式
- 链接名**不带 `.md` 后缀**（如 `[[嵌入式开发]]` 不是 `[[嵌入式开发.md]]`）
- 子目录链接用相对路径（如 `[[concepts/嵌入式开发]]`）

---

## 分类体系

### wiki/concepts/ — 概念与主题

| 页面 | 内容 |
|------|------|
| 嵌入式开发 | STM32、Zynq、传感器、PID、通信协议 |
| FPGA_信号处理 | AD/DA、FIR、FFT、CORDIC、信号链 |
| AI与Agent系统 | LLM、本地部署、Agent 框架、向量检索 |
| 创业与产品 | 嵌入式工程师转型、产品方向分析 |
| 编程经验/ | 按技术栈分类的踩坑记录（新增） |

### wiki/entities/ — 实体

| 页面 | 内容 |
|------|------|
| 工具与芯片 | STM32、Zynq、ADC/DAC、传感器型号 |
| 概念与术语 | 通信协议、算法、AI 术语 |
| 人物与项目 | 核心人物、开源项目、创业路径 |

### wiki/summaries/ — 摘要

每篇 raw/notes/ 下的源文档，自动生成一篇摘要，不手动编辑。

---

## 操作流程

### 0. 删除 → 移到回收站（铁律！）
- **禁止**使用 `Remove-Item`、`rm`、`trash` 直接删除文件
- 所有删除操作 → 移到 `.trash/` 目录
- 鑫宇定期整理回收站，决定哪些真删
- 回收站位置：`tech-wiki/.trash/`、`memory/.trash/`、workspace `.trash/`

### 0.5. 知识流水线分工

| Agent | 职责 | 写入权限 |
|-------|------|---------|
| **诺诺(main)** | 知识库整体管理、编译整理 | 全目录 |
| **Ace(ace)** | 编程经验产出（代码 bug 修复、踩坑记录） | `raw/inbox/` 只写 |

**Ace 产出格式（写入 `raw/inbox/`）：**
```
# [标题]
📅 日期
🐛 问题 → 🔍 原因 → ✅ 解决 → 💡 教训
```

**诺诺职责：** 定期扫描 `raw/inbox/` 的新文件，分类到对应目录（notes/articles/papers/refs），然后编译到 `wiki/` 并更新 index。

### 1. Ingest（导入新笔记）

**鑫宇的入口：** 把文件丢到 `raw/inbox/`，不用管分类。

**诺诺的工作：**
1. 扫描 `raw/inbox/` 中的新文件
2. 分类并移动到正确位置：
   - 技术笔记/研究记录 → `raw/notes/`
   - 网页文章/外部文章 → `raw/articles/`
   - 学术论文 → `raw/papers/`
   - 大文件（>10MB）→ `raw/refs/`（创建 pointer file）
3. 为每篇写摘要到 `wiki/summaries/`
4. 更新相关 `wiki/concepts/` 概念页
5. 更新实体页 `wiki/entities/`
6. 重建 `wiki/index.md`
7. 一条记录追加到 `log/YYYYMMDD.md`

**简单说：** 鑫宇只管丢 → 我分类 → 编译 → 知识库变丰富。

### 2. Compile（编译整理）
1. 检查超长页面（>1200 字），拆分成子页面
2. 合并近重复页面
3. 重建 `wiki/index.md`
4. 运行 `lint_wiki.py` 健康检查

### 3. Query（查询）
1. 读 `wiki/index.md` 定位相关页面
2. 读取相关概念页，综合回答
3. 回答引用 wikilink
4. 值得持久化的内容 → 升级为 wiki 页面

### 4. 编程经验（自动积累）
- 每次修完 bug → 写入 `wiki/concepts/编程经验/对应技术栈.md`
- 格式统一：
  ```
  ## [问题标题]
  🐛 问题 → 🔍 原因 → ✅ 解决 → 💡 教训
  ```

### 4.5. 个人信息（raw/personal/）
- **仅诺诺（main）能读写**，Ace 禁止访问
- **不编译到 wiki/** — personal/ 的文件不生成摘要、不更新 index
- **不导入 FAISS** — 03:00 索引导入时跳过此目录
- 鑫宇的个人经历、财务状况、工作状况等敏感信息放这里

### 5. 知识归档（03:00 自动执行）
1. Heartbeat 23:00 留下“归档标记”
2. 03:00 任务读标记 → 定位相关对话
3. 扫描 raw/notes/ 新文件 → 编译到 wiki/
4. 编译编程经验 → 更新 index
5. 运行 build_graph.py → 更新知识图谱
6. 更新 wiki/index.md
7. 导入 memory/ + wiki/ 到 FAISS

---

## 编译规则

- **单页面目标字数：** 400-1200 字
- **超过 1200 字** → 拆成子文件夹（`concepts/主题/index.md` + 子页面）
- **流程图/层次图** → 用 mermaid
- **公式** → 用 KaTeX（`$...$` 或 `$$...$$`）
- **交叉引用** → 用 wikilink 格式 `[[页面名]]`

---

## 与外部系统的协作

- **DreamWeave：** wiki/ 目录每天 03:00 自动扫描索引到 FAISS
- **知识图谱：** 运行 `build_graph.py` 生成 graph.json + graph.html
- **Git 同步：** 天钡 HX470（Ubuntu）与 Windows 主机通过 Git 同步

---

## 当前研究问题

- Q1: 如何将 memory/ 日记自动编译成 wiki 条目？
- Q2: DreamWeave 的 FAISS 索引如何与 wiki 联动？
- Q3: Zynq 7020 上能否跑 Tiny Transformer 做端侧 AI？
- Q4: 是否需要为鑫宇的职业规划建立独立 wiki 页面？

---

_📅 创建日期: 2026-04-16_
_📅 Schema 重写: 2026-04-18（加入编程经验分类、操作规范、命名规范）_
_由 LLM Wiki Skill 管理_
