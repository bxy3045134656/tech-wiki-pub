# AI 工具链与 OpenClaw 实战

> 从多 Agent 桥接、OpenClaw 部署排错到 Codex/Qoder/Claude Code 接入的实战知识汇总，含具体配置路径、命令、报错原文与踩坑结论。

## 概述

本篇汇总围绕三条主线：一是**多 Agent 协作与桥接**（Codex、Qoder、Claude Code、OpenClaw 之间的互调、群聊、委派）；二是 **OpenClaw 的部署、配置与排错**（网关、Token、多机器人绑定、心跳、记忆、版本升级）；三是**各家 CLI/IDE 工具接入外部模型与上下文管理**（Codex 的 config.toml/AGENTS.md、Claude Code 的 CLAUDE.md、CodeBuddy 的 models.json、Hermes Agent 的 config.yaml）。

核心判断：现有工具普遍是**回合制 CLI**，跨工具"叫醒"是最大难点；OpenClaw 定位是"控制平面自研 + 执行平面复用"的胶水层/路由器，智能来自后端大模型，执行来自 Skill；多 Agent 落地应从 2–3 个 Agent 的最小闭环起步，先定契约再并行。

## 关键技术点

### 多 Agent 桥接与互调方案

- **MCP Agent Mail**：MCP 服务器，Claude Code、Codex、Cursor、Gemini CLI 均可接入，每个 agent 有独立身份、收件箱、发件箱、可搜索消息历史，并带**文件租约机制**防互相覆盖。注意 Python 版已标记弃用，正在用 Rust 重写，使用前查最新 README。
- **codex-claude-bridge**：不装服务，两个 agent 共写一个 `talkto.md`，轮流 append 并用 watch 等对方回合，核心仅几十行。
- **claude-skill-codex**：把 Codex CLI 包装成 Claude Code 的 skill，Claude 干完活直接调 `codex exec` 拿审查结果。
- **zen-mcp-server**：Claude Code 通过 MCP 调 Gemini/OpenAI 做 review、consensus。
- **larkcoder**：飞书群里 @ 机器人驱动 Claude Code/Codex 干活；腾讯 Octop 属看板式工作台，不是给现有会话搭桥。
- **Qoder 内部**已有 Team 任务和会话间消息能力，Qoder↔Qoder 不需要桥，缺口在跨工具。

**跨工具群聊的核心难点是"叫醒"**：CLI agent 回合制，干完就停，不监听消息，交互会话普遍没有标准的外部塞消息 API。唤醒只能靠：
1. 轮询（烧 token、依赖提示词自觉）
2. hooks（Claude Code 有，别家未必）
3. headless 模式（`claude -p`、`codex exec`、ACP 协议）由编排器驱动，但会放弃交互界面

### OpenClaw 架构与运行机制

- 架构为"**网关(Gateway) → 主 Agent → 子 Agent**"，支持任务分解、并行执行、微服务化隔离；通信层封装 Baileys(WhatsApp)、grammY(Telegram) 等接入 20+ 平台；技术栈 TypeScript + Node.js + Express + WebSocket。
- 本质是**胶水层/路由器**：接收输入 → 发大模型 → 模型决定调哪个 Skill 并返回参数 → OpenClaw 执行工具函数 → 结果回传模型 → 模型组织回复。模型有 Function Calling 决策力，但没有执行力。
- **Skills 机制**：通过 SKILL.md 文档注入知识，按需加载，比硬编码灵活、比全量加载省 Token。
- **双源记忆**：运行时用 JSONL 记流水账，长期用 Markdown(MEMORY.md) + 向量检索；三层记忆为 SOUL(人格) + MEMORY(长期) + Session(短期)。
- **Lane Queue**：每个会话绑定专属串行执行通道，保证状态一致性。
- **心跳机制**：本质是外部定时触发器，到点向模型发带任务的 Prompt，模型处理完继续休眠；用特殊 token（如 `HEARTBEAT_OK`）做静默过滤，网关直接丢弃。配置位于 `config.json` 的 `agents.defaults.heartbeat`，`every` 支持 m/h，`target: last` 发到最近渠道，`activeHours` 可设活跃时段。**周期性巡检用 Heartbeat，精确时间点任务才用 Cron**。
- 沙箱执行底层支持 Docker、OpenShell、SSH 等多种后端；Provider 插件机制整合 OpenAI、Anthropic、MiniMax 等。

### OpenClaw 多机器人/多 Agent 绑定

- `channels.qqbot` 顶层 `appId/clientSecret` 为默认账户，`accountId` 为 `"default"`；`channels.qqbot.accounts` 下每个键（如 bot2、bot3）即该机器人的 accountId，可独立配置 `enabled`、`name`、`allowFrom`、`systemPrompt`。
- **官方文档未提供 accounts 下的 agent 字段**，在 accounts 里加 agent 无效，所有机器人仍用主 agent 回复；仅用 systemPrompt 区分会导致记忆、会话历史、工作区共享。
- **正确做法**：在 `agents.list` 定义多个 Agent，再用 `bindings` 路由规则把每个账号绑定到对应 Agent（match 条件为 channel + accountId）。验证命令：`openclaw agents list --bindings`。
- 飞书同理：`channels.feishu.accounts` 下为每个机器人配 appId/appSecret，account 的 key 需与绑定的 Agent ID 对应。
- 每个机器人有独立用户 OpenID，用不匹配的 accountId 发送会报 **500 错误**；启动时所有 `enabled:true` 账户各自建 WebSocket，日志前缀 `[qqbot:accountId]`，令牌缓存按 appId 隔离。
- 消息发送：`openclaw message send --account <id>`，目标格式 `qqbot:c2c:OPENID`、`qqbot:group:GROUP_OPENID`、`qqbot:channel:CHANNEL_ID`；纯 openid 会报 `Unknown target`。

### 工具配置与接入要点

**Codex**
- 配置目录 `%USERPROFILE%\.codex`，含 `auth.json` 与 `config.toml`；全局指令文件 `C:\Users\<用户>\.codex\AGENTS.md`（支持 `CODEX_HOME` 环境变量与 `AGENTS.override.md` 覆盖）。
- 供应商配置在 `[model_providers.custom]` 段，关键字段 `wire_api`、`base_url`、`experimental_bearer_token`。
- `wire_api = "responses"` 会强制以 Responses API 格式请求上游；Codex 会在 base_url 后自动拼接路径（填 `.../v1/responses` 会变成 `.../v1/responses/responses` 报 404）。
- 插件是可安装能力包，MCP 是调用工具的协议；插件可只含 Skill、只提供 MCP 工具或两者兼有。CLI 安装命令 `codex plugin add`，插件目录 `~/.codex/plugins/cache`。
- 微软商店 apps.microsoft.com 为正版渠道；`auth.json` 仅保留 `OPENAI_API_KEY` 字段可规避地区限制，`config.toml` 中 `requires_openai_auth = false` 是绕过官方认证的关键项。

**Claude Code**
- 基于 Node.js ≥18，`npm install -g @anthropic-ai/claude-code`；配置 `~/.claude/settings.json` 的 env 字段可设 `ANTHROPIC_AUTH_TOKEN`、`ANTHROPIC_BASE_URL`、`API_TIMEOUT_MS`。
- `.claude.json` 中加 `hasCompletedOnboarding: true` 可跳过新手引导。
- 蜂群模式（Agent Teams）为实验性功能，需在 settings.json 的 env 加 `CLAUDE_CODE_EXPERIMENTAL_AGENT_TEAMS=1`；Leader-Worker 架构，Token 消耗通常为单次对话的 4–15 倍。

**CodeBuddy / Qoder / Hermes**
- CodeBuddy IDE 和 CLI 支持 `models.json` 接入任意 OpenAI 兼容接口（用户级 `~/.codebuddy/models.json`、项目级 `<workspace>/.codebuddy/models.json`），字段含 id/name/vendor/apiKey/url/maxInputTokens/maxOutputTokens/supportsToolCall，url 须以 `/chat/completions` 结尾。
- Qoder 采用 BYOK，提供商为固定下拉列表，**无法自定义 API Base URL**。
- Hermes Agent 配置 `~/.hermes/config.yaml`（model 段配 default/provider/base_url）+ `~/.hermes/.env` 存密钥；`hermes setup`/`hermes model` 交互式向导，`hermes config set model.default <名>` 永久切换。

### 上下文管理

- CLAUDE.md 每个新会话自动加载，放项目架构、编码规范、常用命令；可在子目录放专属 CLAUDE.md 按需加载。
- claude-memory 插件通过 Hooks 在会话停止或压缩前提取持久事实存入本地 SQLite，新会话自动召回，区分全局与项目记忆。
- OpenViking Memory Plugin 挂载会话生命周期节点（输入前注入、回复后捕获），可配注入数量与 Token 预算。
- context-pilot-mcp 追踪文件读取频率，对过时文件返回 AST 压缩版；context-mode 将工具输出存 SQLite 按需取回。
- OpenClaw 每次会话强制加载 AGENTS.md、SOUL.md、IDENTITY.md、USER.md、TOOLS.md、HEARTBEAT.md、MEMORY.md 及当天+昨天日记，易臃肿；建议简化为 AGENTS.md + USER.md + 向量库，按需注入可降 Token 60–80%。

## 具体案例与踩坑

### OpenClaw 配置与路径类

- **配置文件路径**：`D:\.openclaw\.openclaw\openclaw.json`（双层目录）。`OPENCLAW_HOME` 应设为 `D:\` 而非 `D:\.openclaw`，否则程序创建双层目录导致配置读不到。
- **gateway token 实际在 `gateway.auth.token`**，而非 `gateway.token`；`config get gateway.token` 报 `Config path not found`。
- `openclaw-cn config list` 报 `too many arguments`，config 命令不接受该参数。
- 配置文件权限 `mode=666` 被安全审计标记 critical，需用 `icacls` 修复为仅当前用户可写。
- 全局模型配置正确但 agent 目录缺 `auth-profiles.json` 时，仍回退报 anthropic 缺 API key；排查先确认 `<OPENCLAW_HOME>\.openclaw\agents\main\agent` 下该文件存在且含对应 provider 的 apiKey。
- **JSON 语法坑**：对象间漏逗号、末尾多闭合花括号（`plugins` 后写成 `}}`）会使 tools 被排除在 JSON 结构外，网关启动即退出。
- `tools` 字段配错（写成 `sessions_spawn.allowlist` 结构）会导致网关无法启动或秒退；**`sessions_spawn` 是生成子智能体的工具名，`agentToAgent` 才是 agent 间通信配置**（格式 `{enabled: bool, allow: [agentId...]}`）。
- 子 Agent 默认被禁用 gateway、cron 等工具，且默认不获得会话工具，导致"只口头答应不干活"；Agent 默认只为人类服务，来自其他 Agent 的指令不触发工具调用，除非配 `allowFromAgents`。
- 子 Agent 不能生成子 Agent，避免嵌套扇出指数爆炸。
- Worker 若用 main session 会积累无关记忆，应用 isolated；代码库若不以 ro 只读挂载，Worker 可能误改代码。

### OpenClaw 网关与连接排错

- 网关默认 `loopback 127.0.0.1:18789`，Dashboard `http://127.0.0.1:18789/`。
- **WebSocket 报 `code=1008 reason=token_mismatch`**：浏览器访问根路径不带 token 被拒；用 `openclaw-cn dashboard` 自动生成带 token 的 URL 并打开。
- **RPC 探测失败报 `gateway timeout after 10000ms` 但端口仍监听**：进程存活但服务卡死，直接 restart 会报 `Port already in use`，需先 `taskkill /PID <pid> /F` 再 `openclaw-cn gateway restart`。
- 控制面板打不开不一定是服务挂了，可能是新浏览器设备未配对：用 `?token=<token>` 访问后 `openclaw-cn devices list` 查看 pending 并 approve。
- 清空浏览器数据会删除本地设备身份标识导致网关拒绝连接，需重新配对；`doctor --fix` 可自动创建缺失的 OAuth 目录（`$OPENCLAW_HOME\.openclaw\credentials`）并修正网关服务入口路径不匹配。
- `doctor --generate-gateway-token` 未输出令牌：因存在未修复的配置问题，诊断流程被拦截，需先 `doctor --fix`。
- 5.4 版本新增网关 Token 认证，缺失时报 `reason=token_missing` 与 `unauthorized: gateway token missing`；服务管理命令改为 `openclaw gateway start/stop/restart/status`，旧版 `openclaw start/stop` 已移除（报 `Unknown command`）。
- 5.4 移除旧插件接口 `openclaw/plugin-sdk/compat` 与 `openclaw/extension-api`，需改用具体子路径（如 `plugin-sdk/channel-reply-pipeline`、`runtime-store`）或 `api.runtime.agent.runEmbeddedPiAgent`。自查：`g