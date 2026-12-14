# OpenClaw 自动化功能大全

> **创建日期：** 2026-05-06  
> **来源：** 基于 OpenClaw 官方文档整理，涵盖所有自动化机制的对比和使用指南

---

## 目录

1. [Agent 类型概览](#agent-类型概览)
2. [定时任务（Cron）— 精确调度](#一定时任务cron--精确调度)
3. [心跳（Heartbeat）— 定期巡检](#二心跳heartbeat--定期巡检)
4. [后台任务（Background Tasks）— 追踪记录](#三后台任务background-tasks--追踪记录)
5. [事件钩子（Hooks）— 事件驱动](#四事件钩子hooks--事件驱动)
6. [Webhook — 外部触发](#五webhook--外部触发)
7. [持久指令（Standing Orders）— 给 Agent 永久授权](#六持久指令standing-orders--给agent永久授权)
8. [任务流（Task Flow）— 多步流程编排](#七任务流task-flow--多步流程编排)
9. [推断承诺（Commitments）— 智能跟进记忆](#八推断承诺commitments--智能跟进记忆)
10. [快速选择指南](#-快速选择指南)

---

## Agent 类型概览

OpenClaw 中没有显式的 `type` 字段（如 `"type": "coding_agent"`），Agent 的能力由 **工具配置（Tool Profiles）** 和 **运行时类型（Runtimes）** 决定。

### 三种概念型 Agent

| 类型 | 实现方式 | 特点 |
|------|---------|------|
| **Assistant（助理）** | `tools.profile: "full"`（默认） | 通用对话助手，完整工具权限，适合日常使用 |
| **Code Agent（代码代理）** | `tools.profile: "coding"` | 专注编程和文件操作，可能启用沙箱保护 |
| **Team Bot（团队机器人）** | + `bindings[]` + `runtime.type: "acp"` | 多 Agent 协作、跨频道桥接、持久会话绑定 |

### 运行时类型（Runtime Type）

| 值 | 说明 |
|----|------|
| `embedded` / `route`（默认） | 标准路由，每次对话独立处理 |
| `acp` | 持久化 ACP 会话绑定，适合编码环境 |

### 工具配置（Tool Profile）

通过 `tools.profile` 控制 Agent 可用的工具集：
- `minimal` — 最少工具
- `coding` — 代码相关工具（文件读写、exec 等）
- `messaging` — 仅消息发送
- `full` — 全部工具（默认）

---

## 一、定时任务（Cron）— 精确调度

**什么时候用：** 需要精确时间执行的任务，比如"每天早上8点发日报"、"20分钟后提醒我开会"。

### 3种触发方式

| 类型 | CLI 参数 | 说明 | 例子 |
|------|---------|------|------|
| `at`（一次性） | `--at` | 单次执行，ISO 8601 时间或相对时间 | `"20m"`、`"2026-05-06T09:00:00+08:00"` |
| `every`（固定间隔） | `--every` | 固定间隔重复执行 | `"30m"`、`"1h"` |
| `cron`（标准表达式） | `--cron` | 5/6字段 cron 表达式 + `--tz` 时区 | `"0 8 * * *"` |

### 4种运行模式

| 模式 | `--session` 值 | 执行环境 | 适用场景 |
|------|---------------|---------|---------|
| Main session | `main` | 主页会话，心跳驱动 | 简单提醒、系统事件 |
| Isolated | `isolated` | 独立会话（`cron:<jobId>`） | 报告生成、后台任务 |
| Current | `current` | 绑定创建时的当前会话 | 需要上下文继承的任务 |
| Custom session | `session:xxx` | 持久化命名会话 | 有历史依赖的重复工作 |

### 输出方式

| 模式 | 说明 |
|------|------|
| `--announce` | 结果推送到聊天频道（支持 Telegram/Slack/Discord 等） |
| `--webhook` | POST 完成事件到指定 URL |
| `none` | 静默执行，不发送任何消息 |

### CLI 命令速查

```bash
# 添加任务 — 一次性提醒
openclaw cron add \
  --name "喝水提醒" \
  --at "20m" \
  --session main \
  --system-event "提醒：该喝水了" \
  --wake now

# 添加任务 — 每日定时报告
openclaw cron add \
  --name "日报" \
  --cron "0 8 * * *" \
  --tz Asia/Shanghai \
  --session isolated \
  --message "整理今日工作日志并发送" \
  --announce

# 管理任务
openclaw cron list              # 列出所有
openclaw cron show <id>         # 查看详情（含投递路由）
openclaw cron edit <id> -m "新提示词"   # 编辑
openclaw cron run <id>          # 立即执行
openclaw cron run <id> --due    # 仅在到期时执行
openclaw cron runs --id <id>    # 查看运行历史
openclaw cron remove <id>       # 删除

# 多 Agent 场景
openclaw cron add --name "运维巡检" --cron "0 6 * * *" \
  --session isolated --message "检查运维队列" --agent ops
```

### 配置项

```json5
{
  cron: {
    enabled: true,
    store: "~/.openclaw/cron/jobs.json",
    maxConcurrentRuns: 1,
    retry: {
      maxAttempts: 3,
      backoffMs: [60000, 120000, 300000],
      retryOn: ["rate_limit", "overloaded", "network", "server_error"],
    },
    webhookToken: "你的webhook密钥",
    sessionRetention: "24h",
    runLog: { maxBytes: "2mb", keepLines: 2000 },
  }
}
```

### 注意事项

- 任务持久化在 `~/.openclaw/cron/jobs.json`，运行状态在 `jobs-state.json`（建议 gitignore）
- 一次性任务默认成功后自动删除
- Cron 表达式中日和周使用 OR 逻辑，需要 AND 时用 Croner 的 `+` 修饰符
- 重复整点执行会自动错开最多5分钟以减少负载峰值

---

## 二、心跳（Heartbeat）— 定期巡检

**什么时候用：** 不需要精确时间，但要定期检查收件箱、日历等。默认每30分钟一次。

### 原理

在主页会话中定时唤醒 Agent，让它看看有没有需要关注的事。**不创建后台任务记录**。

### 配置示例

```json5
{
  agents: {
    defaults: {
      heartbeat: {
        every: "30m",              // 每30分钟（"0m" 禁用）
        target: "last",            // 结果推送到上次对话（"none" 不推送）
        lightContext: true,        // 只注入 HEARTBEAT.md，不用完整历史
        isolatedSession: true,     // 每次独立会话
        skipWhenBusy: true,        // Agent 忙时跳过
        activeHours: {             // 可选：仅在活跃时段运行
          start: "08:00",
          end: "24:00"
        },
      }
    }
  }
}
```

### 配合 HEARTBEAT.md 使用

在 Agent 工作目录放一个 `HEARTBEAT.md`：

```markdown
# HEARTBEAT.md
- 检查有没有未回复的消息
- 看看今天有什么日程
- 清理过期的临时文件
```

Agent 每次心跳都会按清单逐项执行。如果什么都不需要关注，回复 `HEARTBEAT_OK`。

### Heartbeat vs Cron 对比

| 维度 | Cron（定时任务） | Heartbeat（心跳） |
|------|-----------------|------------------|
| 时间精度 | 精确（cron表达式/一次性） | 近似（默认30分钟间隔） |
| 会话上下文 | 全新（isolated）或共享 | 完整的主会话上下文 |
| 任务记录 | 总是创建 | 不创建 |
| 输出方式 | 频道、Webhook 或静默 | 内联在主会话中 |
| 适合场景 | 报告、提醒、后台作业 | 收件箱检查、日历、通知监控 |

---

## 三、后台任务（Background Tasks）— 追踪记录

**不是调度器，是账本。** 所有脱离对话运行的工作都会被记录。

### 包括的任务类型

- ACP 运行
- 子 Agent 启动（subagent spawns）
- 隔离 Cron 执行
- CLI 操作

### 不包括

- Heartbeat 轮询
- 正常交互式聊天

### CLI 命令速查

```bash
openclaw tasks list                    # 查看所有任务（最新优先）
openclaw tasks list --status running   # 只看运行中的
openclaw tasks show <id>               # 查看详情
openclaw tasks cancel <id>             # 取消
openclaw tasks audit                   # 审计问题
```

### 状态流转

```
queued → running → terminal (succeeded / failed / timed_out / cancelled / lost)
```

终端记录保留7天后自动清理。

---

## 四、事件钩子（Hooks）— 事件驱动

**什么时候用：** 某个动作发生时自动执行脚本，比如"每次对话重置时清理缓存"。

### 支持的事件类型

| 事件 | 触发时机 |
|------|---------|
| `command:new` | `/new` 命令发出 |
| `command:reset` | `/reset` 命令发出 |
| `command:stop` | `/stop` 命令发出 |
| `command` | 任意命令事件（通用监听器） |
| `session:compact:before` | 对话压缩前 |
| `session:compact:after` | 对话压缩后 |
| `agent:bootstrap` | 注入工作区文件之前 |
| `gateway:startup` | 通道启动、钩子加载完成后 |
| `gateway:shutdown` | 网关关闭开始时 |
| `message:received` | 收到任何频道的消息 |
| `message:sent` | 发送消息后 |

### 钩子结构

每个钩子是一个目录，包含两个文件：

```
my-hook/
├── HOOK.md          # 元数据 + 文档
└── handler.ts       # 处理程序实现
```

### CLI 命令速查

```bash
openclaw hooks list           # 列出所有钩子（含插件内嵌的）
openclaw hooks enable <name>   # 启用
openclaw hooks disable <name>  # 禁用
openclaw hooks check           # 检查状态
openclaw hooks info <name>     # 查看详情
```

### Webhooks vs Internal Hooks

| 类型 | 方向 | 说明 |
|------|------|------|
| **Internal Hooks** | Gateway 内部事件驱动 | `/new`、`/reset`、消息收发等 |
| **Webhook 端点** | 外部系统 → OpenClaw | HTTP POST 触发任务执行 |

---

## 五、Webhook — 外部触发

**什么时候用：** 让外部系统（GitHub CI、Gmail、IoT设备）主动通知 OpenClaw。

### 配置

```json5
{
  hooks: {
    enabled: true,
    token: "你的密钥",      // 每个 webhook 使用独立密钥，不要复用网关认证令牌
    path: "/hooks",         // 必须是子路径，不能是 "/"
    allowedAgentIds: ["juice"],   // 限制可路由的 Agent
  }
}
```

### 三种端点

| 端点 | 用途 | 示例 |
|------|------|------|
| `POST /hooks/wake` | 唤醒主页会话（发系统事件） | GitHub CI 完成后通知 |
| `POST /hooks/agent` | 启动独立 Agent 执行任务 | IoT设备数据推送 |
| `POST /hooks/<name>` | 自定义映射钩子（需配置 mappings） | 第三方 webhook 适配 |

### Webhook 认证

每个请求必须包含：
- `Authorization: Bearer <token>`（推荐）
- 或 `x-openclaw-token: <token>`

查询字符串中的 token 会被拒绝。

### Gmail PubSub 集成

```bash
openclaw webhooks gmail setup --account your@example.com
```

支持自定义模型和 thinking 级别：

```json5
{
  hooks: {
    gmail: {
      model: "openrouter/meta-llama/llama-3.3-70b-instruct:free",
      thinking: "off",
    }
  }
}
```

---

## 六、持久指令（Standing Orders）— 给 Agent 永久授权

**什么时候用：** 告诉 Agent"你负责周报，周五自动发"，而不是每次手动说。

### 原理

写在 `AGENTS.md` 或专用文件中，每个会话通过工作区引导文件自动注入上下文。配合 Cron 做时间执行。

### 结构模板

```markdown
## Program: 周报发送

**权限:** 收集数据、生成报告、发送给指定人
**触发:** 每周五下午4点（通过 Cron 强制执行）
**审批门控:** 标准报告无需审批，异常需人工审核
**上报规则:** 数据源不可用或指标异常时停止并通知

### 执行步骤

1. 从配置的数据源拉取指标
2. 与上周数据和目标对比
3. 生成周报到 Reports/weekly/YYYY-MM-DD.md
4. 通过指定频道发送摘要
5. 将完成记录写入 Agent/Logs/

### 禁止事项

- 不要发送到外部人员
- 不要修改源数据
- 不要因为指标不好看就跳过报告 — 如实汇报
```

### Standing Orders + Cron = 自动化

```
持久指令："你负责每日收件箱处理"
    ↓
Cron任务（每天8:00）："按持久指令执行收件箱处理"
    ↓
Agent 自动完成，只有异常才通知你
```

---

## 七、任务流（Task Flow）— 多步流程编排

**什么时候用：** 需要按顺序执行多个步骤的复杂工作流。

### 适用场景对比

| 场景 | 推荐方案 |
|------|---------|
| 单个后台作业 | Plain Task |
| 多步流水线（A → B → C） | Task Flow (managed) |
| 观察外部创建的任务 | Task Flow (mirrored) |
| 一次性提醒 | Cron Job |

### 可靠调度工作流模式

```yaml
name: market-intel-brief
steps:
  - id: preflight       # 预检：检查 API、网络等
    command: check --json
  - id: collect         # 收集数据
    command: collect --json
    stdin: $preflight.json
  - id: summarize       # 生成摘要
    command: summarize --json
    stdin: $collect.json
  - id: approve         # 审批节点（需人工确认）
    command: deliver --preview
    approval: required
  - id: deliver         # 发送（仅审批通过后）
    command: deliver --execute
    condition: $approve.approved
```

### 与 Cron 配合使用

```bash
openclaw cron add \
  --name "市场情报简报" \
  --cron "0 7 * * 1-5" \
  --tz Asia/Shanghai \
  --session session:market-intel \
  --message "运行 market-intel 工作流，发送前验证数据新鲜度" \
  --announce \
  --channel telegram \
  --to "-100-1000000000000"
```

---

## 八、推断承诺（Commitments）— 智能跟进记忆

**什么时候用：** 聊天中提到"明天面试"，Agent 自动记住并在事后关心一下结果。

### 特点

- **不是精确提醒**，而是自然跟进
- 通过心跳投递，不会立即打扰
- 限制每天最多3条（可配置）
- 作用域限定在同一个 Agent + 频道

### 启用方式

```bash
openclaw config set commitments.enabled true
openclaw config set commitments.maxPerDay 3
```

### 示例

| 用户说 | Agent 自动跟进 |
|--------|--------------|
| "明天有面试" | 面试后问结果如何 |
| "我太累了，先去睡" | 几小时后关心睡眠情况 |
| "改天给你反馈" | 一段时间后询问是否有反馈 |

### 工作流程

```
对话中检测到承诺 → 后台提取 → 存入 Commitment Store
    ↓
心跳运行时检查到期窗口
    ↓
到达时间 → 投递到对应频道/会话
    ↓ Agent 发送自然跟进消息，或 HEARTBEAT_OK 忽略
```

---

## 📋 快速选择指南

### 决策树

```
需要什么？
├── 定时执行？
│   ├── 精确时间 → Cron（at/cron表达式）
│   └── 大概时间即可 → Heartbeat
├── 追踪后台任务状态？ → Background Tasks
├── 多步骤流程编排？ → Task Flow
├── 事件驱动（对话重置/消息收发）？ → Hooks
├── 外部系统触发 OpenClaw？ → Webhook / Gmail PubSub
├── 给 Agent 长期授权？ → Standing Orders + Cron
└── 聊天中提到的跟进事项？ → Commitments
```

### 速查表

| 需求 | 推荐方案 | 配置复杂度 |
|------|---------|-----------|
| 精确时间执行（8点、每周一等） | **Cron** | ⭐⭐ |
| 20分钟后提醒 | **Cron (at)** | ⭐ |
| 定期巡检收件箱/日历 | **Heartbeat** | ⭐ |
| 对话重置时清理东西 | **Hooks** | ⭐⭐ |
| GitHub通知OpenClaw | **Webhook** | ⭐⭐⭐ |
| "你负责周报，自动发" | **Standing Orders + Cron** | ⭐⭐⭐ |
| 复杂多步流程（收集→分析→审批→发送） | **Task Flow** | ⭐⭐⭐⭐ |
| 聊天中提到的跟进事项 | **Commitments** | ⭐ |
| 查看后台任务状态 | **Background Tasks** | ⭐ |

### 各方案协作关系

```
┌─────────────────────────────────────────────────────┐
│                  OpenClaw 自动化全景                   │
├──────────┬──────────┬──────────┬────────────────────┤
│ Cron     │ Heartbeat│ Hooks    │ Standing Orders    │
│ (何时执行) │(定期巡检) │(事件驱动) │(长期授权)           │
└────┬─────┴────┬─────┴────┬─────┴────────┬───────────┘
     │          │          │              │
     ▼          ▼          ▼              ▼
┌─────────────────────────────────────────────────────┐
│           Task Flow → Background Tasks             │
│         (流程编排 → 任务记录)                         │
└─────────────────────────────────────────────────────┘

Commitments 独立运行，通过 Heartbeat 投递跟进消息
Webhooks 从外部系统触发 Cron 或 Agent 执行
```

---

## 参考文档

- [自动化与任务概览](https://docs.openclaw.ai/automation)
- [定时任务 (Cron)](https://docs.openclaw.ai/automation/cron-jobs)
- [心跳 (Heartbeat)](https://docs.openclaw.ai/gateway/heartbeat)
- [后台任务](https://docs.openclaw.ai/automation/tasks)
- [事件钩子](https://docs.openclaw.ai/automation/hooks)
- [持久指令](https://docs.openclaw.ai/automation/standing-orders)
- [任务流 (Task Flow)](https://docs.openclaw.ai/automation/taskflow)
- [推断承诺](https://docs.openclaw.ai/concepts/commitments)
