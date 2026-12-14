# 索引 — 鑫宇技术知识库
> 由 LLM 自动生成，最后更新: 2026-10-21

## 🔖 导航
- [[#个人体系]] · [[#概念]] · [[#实体]] · [[#摘要]] · [[#开放问题]]

## 个人体系

> 鑫宇本人的档案/诊断/计划/机制，权威存档在 `raw/personal/`。
> 入口：`raw/personal/README.md`

- [个人档案索引](raw/personal/README.md) — 目录说明 + 版本状态
- [00_体系总览](raw/personal/2026-10-17_个人体系v1.0/00_体系总览.md) — 三层结构 + 核心原则
- [01_个人档案](raw/personal/2026-10-17_个人体系v1.0/01_个人档案.md) — **最新底账**（2026-10-17）
- [02_核心诊断](raw/personal/2026-10-17_个人体系v1.0/02_核心诊断.md) — 五个循环 + 红色警报
- [03_第一阶段行动](raw/personal/2026-10-17_个人体系v1.0/03_第一阶段行动.md) — 30 天单线程计划
- [04_打卡与复盘机制](raw/personal/2026-10-17_个人体系v1.0/04_打卡与复盘机制.md) — 每日机制 + 崩溃预案
- [个人档案变更记录](raw/CHANGELOG-个人档案.md) — 新旧版本字段差异


## 微信项目知识（2026-12 整理）

> 来源：62,101 条微信工作聊天 → 225 个会话提炼 → 主题合并。覆盖 2024-03 至 2025-06 的全部项目脉络。

- [激光清障仪项目](concepts/projects/laser-cleaning.md) — 500W~1500W 全产品线、供应商链、送检型号 LSR-1000
- [油介损测试仪项目](concepts/projects/oil-dissipation.md) — FPGA+AD7606、Modbus 协议、校准算法与误差分析
- [听漏仪项目](concepts/projects/pipe-leak.md) — 采购清单、蓝牙方案、HMI 屏程序
- [隧道融冰项目](concepts/projects/ice-melting.md) — 甲方对接、河北工大合作、激光器选型
- [嵌入式技术积累](concepts/projects/embedded-tech.md) — ZYNQ/STM32/FPGA 实战经验
- [人物名录](entities/人物名录.md)
- [供应商与合作公司名录](entities/供应商与合作公司名录.md)

### 技术主题（来自 726 篇 AI 会话提炼，2026-12 编译）

- [ZYNQ 与 FPGA 开发实战](concepts/projects/zynq-fpga.md) — EMIO/MIO 引脚、AXI、中断、固化交付
- [STM32 与 GD32 单片机开发](concepts/projects/stm32-gd32.md) — 标准库/寄存器、外设、调试
- [IED 与避雷器监测装置](concepts/projects/ied-arrester.md) — RK3568、麒麟系统、PTP、61850
- [嘉立创与 PCB 设计](concepts/projects/launchpad-eda.md) — EasyEDA、封装、BOM
- [AI 工具链与 OpenClaw 实战](concepts/projects/ai-tooling.md) — 多 Agent 桥接、部署排错、上下文管理


## 概念

### 其他
- [[concepts\AI与Agent系统]] — AI 与 Agent 系统
- [[concepts\FPGA_信号处理]] — FPGA 信号处理
- [[concepts\创业与产品]] — 创业与产品
- [[concepts\嵌入式开发]] — 嵌入式开发
- [[concepts\Agent系统\Claw Code项目分析]] — Claw Code 186k Stars Rust 自主开发框架
- [[concepts\Agent系统\Heartbeat自动任务]] — Heartbeat 自动任务
- [[concepts\Agent系统\OpenClaw记忆与Agent架构]] — OpenClaw 记忆系统与 Agent 架构源码分析
- [[concepts\Agent系统\团队分工与配置]] — 团队分工与配置
- [[concepts\Agent系统\安全红线]] — 安全红线
- [[concepts\Agent系统\工具配置大全]] — 工具配置大全
- [[concepts\编程经验\HTML-JS踩坑]] — HTML/JS 踩坑经验
- [[concepts\编程经验\OpenClaw踩坑]] — OpenClaw 踩坑经验
- [[concepts\编程经验\PowerShell踩坑]] — PowerShell 踩坑经验
- [[concepts\编程经验\Python踩坑]] — Python 踩坑经验
- [[concepts\编程经验\QQ-Bot文件发送]] — QQ Bot 文件发送路径限制

## 实体

### 人物与工具
- [[entities/人物与项目]] — 实体：人物与项目
- [[entities/工具与芯片]] — 实体：工具与芯片
- [[entities/概念与术语]] — 实体：概念与术语

## 摘要

### 按时间
- [[summaries/2026-04-03_TideMemo项目开发]] — 摘要：TideMemo 项目开发
- [[summaries/2026-04-12_Ubuntu_配置经验]] — 摘要：天钡 HX470 Ubuntu 配置与模型部署
- [[summaries/2026-04-16_llm-wiki-design]] — 摘要：LLM Wiki 架构设计
- [[summaries/2026-04-16_llm-wiki-research]] — 摘要：LLM Wiki 研究记录
- [[summaries/2026-04-18_Ace编程经验x4]] — 2026-04-18_Ace 编程经验 x4
- [[summaries/2026-04-18_OpenClaw踩坑合集]] — 2026-04-18 OpenClaw 踩坑合集
- [[summaries/2026-04-18_知识库自我迭代与OpenClaw架构]] — 2026-04-18 知识库自我迭代与 OpenClaw 架构分析
- [[summaries/2026-04-20_项目分析与CAN笔记]] — 2026-04-20 项目分析(Claw Code/OpenClaw/PLFM/xiaozhi) + CAN 笔记
- [[summaries/cordic_相位跳变与归一化]] — 摘要：CORDIC 相位跳变与归一化
- [[summaries/pcm_audio_dac_fpga驱动]] — 摘要：PCM 音频芯片 FPGA 驱动
- [[summaries/stm32_uart_dma_开发笔记]] — 摘要：STM32 串口开发实战
- [[summaries/zynq7020_相位差测量系统]] — 摘要：Zynq7020 相位差测量系统
- [[summaries/zynq_温度采集与PID控制]] — 摘要：zynq_温度采集与PID控制
- [[summaries/嵌入式AI转型与多Agent协作]] — 摘要：嵌入式 AI 转型与多 Agent 协作
- [[summaries/嵌入式工程师创业方向分析]] — 摘要：嵌入式工程师创业方向分析
- [[summaries/激光清障仪光路系统设计]] — 摘要：激光清障仪光路系统设计
- [[summaries/绝缘油介损测量系统完整方案]] — 摘要：绝缘油介损测量系统完整方案

## 开放问题
（暂无内容，提问后自动生成）

---
_创建日期: 2026-04-20_
_最后更新: 2026-12-04_

### 2026-12-04 新增主题页（GPT 对话归并）

- [个人 AI 系统（Brain-C → OpenClaw）](concepts/projects/ai-personal-system.md) — 入口-分工-底座、数据分层、CEP、Agent 产品对比
- [职业方向与创业](concepts/projects/career-entrepreneurship.md) — AI 冲击嵌入式、调试台/VLA、假门测试
- [AI 编码工具与排障实录](concepts/projects/workplace-tooling.md) — Qoder、Codex AGENTS.md、B 站 412、虚焊判断
