---
title: OpenClaw / AI Agent 系统
category: concept
tags: [openclaw, ai-agent, 模型部署, 多agent, 上下文管理, 本地部署]
created: 2026-12-02
origin: refined-from-chat
sources_count: 33
read_count: 33
topic_count: 15
---
# OpenClaw / AI Agent 系统

## 适用场景
- 在本地/HX470/迷你主机上部署 OpenClaw（或中文社区版 openclaw-cn），并接入本地 Ollama / llama.cpp 模型。
- Agent 上下文爆满、卡死、对话变慢，需要调整 contextWindow / 压缩策略。
- 想搭多 Agent 协作（多机器人绑定多 Agent、Boss+Worker 团队、飞书/QQ 群）。
- 定时任务（cron）创建失败、心跳不跑、网关连不上、插件升级后失效等排障。
- 选型对比：OpenClaw vs Claude Code vs Codex vs VCP vs Manus；本地跑 Agent 的硬件配置。

## 核心结论（5-10 条）
1. OpenClaw 本质是"胶水层/调度中枢"：模型负责**选**工具，OpenClaw 负责**执行**工具和管理记忆、通道、权限；技术含量在工程化而非算法创新。
2. 架构是「控制平面自研 + 执行平面复用」：Gateway/Agents/Skills/三层记忆为自研，通信渠道（Baileys/grammY 等）与浏览器控制复用开源。
3. 接入本地模型必须手写 `models.providers` 并设 `contextWindow`——不写会按默认 4096 处理，长对话必卡死。
4. 8GB 显存跑 14B 模型时 `contextWindow` 实操档位：4096 稳 → 8192 临界 → 16384+ 崩，不要贪大。
5. 心跳（Heartbeat）无需 cron 配置，设好 `every` 间隔即自动巡检；cron 只用于精确时间点任务。
6. 多 Agent 绑不同 IM 账号最稳的做法是「多机器人 + 多个 Agent + bindings 路由」，而非单机器人内部分身。
7. 多 Agent 协作失败的根因不是模型笨，而是缺组织结构：必须有工作空间隔离 + 验证者（Validator）+ 明确的 TODO/ARCH/PROGRESS 文档协议。
8. 上下文管理最省 token 的组合是：`CLAUDE.md`/项目规范文件（静态投喂）+ 记忆插件（压缩前提取、新会话自动注入）。
9. 纯云端部署的 OpenClaw 无法操作你本地电脑——要"动手"只能本地部署或用云电脑方案。
10. 模型访问国产/第三方中转时，1M 上下文与自动压缩能否生效，取决于网关是否透传；本地开关只决定客户端行为。

## 详细说明

### 1. 架构与定位
| 模块 | 自研/复用 | 说明 |
|---|---|---|
| Gateway 网关 | 自研 | 唯一中枢，负责消息路由、协议转换、会话管理、Lane Queue 串行队列 |
| Agents | 自研 | 主 Agent 分解任务 + 动态生成子 Agent 并行执行 |
| Skills | 自研 | Markdown 文档（SKILL.md）作能力包按需加载，省 token |
| 记忆 | 自研 | SOUL（人格）+ MEMORY（长期）+ Session（短期）三层 |
| Channel 通信 | 复用 | 封装 Baileys(WhatsApp)、grammY(Telegram) 等，接 20+ 平台 |
| 浏览器控制 | 复用 | 连 Chromium 内核浏览器 |

与 LangGraph 的区别：LangGraph 是图状态机（路线固定），OpenClaw 是 Skills + ReAct 循环（动态决策）。未直接依赖 LangGraph。

对比结论：
- **OpenClaw**：开源、本地化、权限最大、可接任意模型，但部署有门槛、token 成本与安全风险自担。
- **Claude Code**：Anthropic 官方闭源编程 Agent，订阅制，能力最强但数据上云、不做通用电脑操作。
- **Codex (OpenAI)**：定位同 Claude Code，强项是多 Agent 并行与长任务。
- **Manus**：闭源云端沙箱，开箱即用但触达不到本地文件。
- **VCPToolBox**：主打记忆系统与"AI 栖息地"，多智能体协作上限更高，但架构更重（前后端分离 + 中间层）。

### 2. 本地模型接入配置（openclaw.json）
```json
{
  "models": {
    "mode": "merge",
    "providers": {
      "ollama-local": {
        "baseUrl": "http://127.0.0.1:11434/v1",
        "apiKey": "no-key",
        "api": "openai-completions",
        "models": [{
          "id": "qwen3-14b-q4_k_m",
          "name": "Qwen3-14B",
          "reasoning": false,
          "input": ["text"],
          "cost": { "input": 0, "output": 0, "cacheRead": 0, "cacheWrite": 0 },
          "contextWindow": 32000,
          "maxTokens": 8192
        }]
      }
    }
  },
  "agents": { "defaults": { "model": { "primary": "ollama-local/qwen3-14b-q4_k_m" } } }
}
```
- `mode: "merge"` 必须写，否则手动配置不生效。
- `id` 必须与 Ollama/LM Studio 里显示的模型 ID **完全一致**。
- 不要改 `models.json`（系统缓存，重启会被覆盖）。
- 服务端也要对齐：LM Studio 拉 "Context Length" 滑块；Ollama 用 `--num-ctx`。

### 3. 上下文与显存配比（实测建议）
| 显存 | 模型 | contextWindow | 结果 |
|---|---|---|---|
| 8GB | Qwen3-14B (4bit) | 4096 | 稳定，占 6-7GB |
| 8GB | Qwen3-14B | 8192 | 临界，占 8-9GB |
| 8GB | Qwen3-14B | 16384+ | 卡死 |
| 32GB 统一内存 | Gemma 4 E4B（4-6GB） | — | 首选，响应 0.5-1s |
| 32GB 统一内存 | Gemma 4 26B MoE（~18GB） | — | 可用，但需关闭其他程序 |
| 32GB 统一内存 | Gemma 4 31B（20-24GB） | — | 不推荐 |

应急命令：`/compact` 压缩上下文、`/new` 新会话、`/context list` 查大文件占用。
修改配置后必须 `openclaw gateway restart`。

### 4. 心跳 vs 定时任务
```json
{
  "agents": { "defaults": { "heartbeat": {
    "every": "30m",
    "target": "last",
    "activeHours": { "start": "08:00", "end": "22:00" }
  }}}
}
```
- Heartbeat：全自动周期巡检，读 `HEARTBEAT.md` 清单，无事回 `HEARTBEAT_OK`（近零开销）；时间会有漂移。
- Cron：精确到分钟的一次性/周期任务，需要手动 `enabled: true`。
- 一次性任务参数必须是 `schedule: {"kind": "at", "at": "21:15"}` 或 `{"kind":"at","atMs":<ms>}`，传 `atMs` 顶层或 `everyMs` 会报 schema 校验错误。
- 周期任务用 `schedule.kind="cron" + expr + tz="Asia/Shanghai"`。
- 走 IM 渠道的提醒，payload 必须用 `kind: "agentTurn"`（`systemEvent` 不会发消息），且 `deliver/channel/to` 缺一不可。

### 5. 多渠道 / 多 Agent 配置
**多机器人 + 多 Agent（推荐）**
```json
{
  "channels": { "feishu": { "enabled": true, "accounts": {
    "product-manager": { "appId": "cli_xxx", "appSecret": "xxx" },
    "developer":       { "appId": "cli_yyy", "appSecret": "yyy" }
  }}},
  "bindings": [
    { "agentId": "product-manager-agent", "match": { "channel": "feishu", "accountId": "product-manager" } },
    { "agentId": "developer-agent",       "match": { "channel": "feishu", "accountId": "developer" } }
  ]
}
```
- QQ Bot 同类做法：在 `channels.qqbot.accounts.<botN>` 下加 `"agent": "<agentId>"`。
- 飞书必开权限：`im:message`、`im:message.group_at_msg:readonly`、`im:message:send_as_bot`；事件订阅用「长连接接收事件」。
- 首次配对：`openclaw pairing approve feishu <配对码>`。

### 6. 多 Agent 协作的落地规范
- 起步团队 3 个：PM（需求拆解/跟踪）+ DEV（全栈，先别拆前后端）+ TEST（验证）。前后端拆分是最常见的死锁来源，流程跑通再拆。
- 三个共享文档做通信总线：`TODO.md`（任务状态机：待分配/开发中/待测试/测试通过/需修复）、`ARCH.md`（技术栈与目录结构）、`PROGRESS.md`。
- 每个 Agent 系统提示必须写死：角色标签（[PM]/[DEV]/[TEST]）、职责、文件写入范围、禁止行为。
- 文件隔离：封装 `workspace.write('src/main.py', content)` 接口，底层映射到会话独立目录，防止路径乱飞。
- 必须有 Validator：Worker 输出先过验证 Agent（跑测试/检查规范），再汇报给 Boss，根治"假装完成任务"。
- 大文件（需求文档、代码、报告）走共享目录传递，不要塞消息体，避免超时和 token 浪费。
- 资源参考：3-5 个 Agent 团队建议 Ubuntu 22.04 + 4vCPU + 8GiB 起步。

### 7. Agent 执行中的实时干预
| 场景 | 方法 | 说明 |
|---|---|---|
| 快速纠正方向 | `@` + 指令 | 用户级，需 `agents.defaults.queue.mode = "steer"` |
| 临时提问不污染历史 | `/btw` / `/side` | 旁路对话，不入历史，走 `chat.side_result` 事件 |
| 强制系统级注入 | `chat.inject` API | 管理员级，标记为 system 消息 |
| 紧急停止 | `/abort` | 立即终止当前运行 |

注意：`steer` 不是"立刻打断 CPU"，而是"当前思考/工具周期结束后，下一周期优先处理"。批量删除这类危险操作应先用 `/abort`。

### 8. 上下文管理（Coding Agent 通用）
- `CLAUDE.md`（或 AGENTS.md/项目规范文件）放架构、编码规范、常用命令、关键文件位置，新会话自动加载，省掉重复交代。
- 用 `/compact [指令]` 带保留要求（"保留所有 API 设计决策，丢弃调试过程"）比裸调更有效。
- 出错先 `Esc+Esc`/`/rewind` 回退，不要在混乱上下文里打补丁。
- 记忆插件（如 claude-memory / ContextStream / OpenViking Memory）：压缩前提取关键决策入 SQLite，新会话/压缩后自动注入，区分全局记忆与项目记忆。
- 会话命名 + `--resume` 快速切换，配合 `/context` 监控占用。

### 9. 部署与运维命令
```bash
# 安装（Ubuntu / Windows PowerShell 同理）
curl -fsSL https://openclaw.ai/install.sh | bash
iwr -useb https://openclaw.ai/install.ps1 | iex

openclaw onboard --install-daemon   # 初始化 + 守护进程
openclaw gateway --port 18789       # 前台启动
openclaw gateway install            # 装成 systemd 用户服务
openclaw gateway status|restart|stop
openclaw doctor [--repair|--fix]    # 诊断（升级后必跑）
openclaw status / openclaw logs --follow
openclaw --version
```
- 网关默认端口 **18789**，默认 `bind: loopback`，认证推荐 Token。
- 中文社区版有两个站点：`open-claw.org.cn`（DeepSeek 驱动的定制版）与 `clawd.org.cn`（明确的 openclaw 中文分支），包名 `openclaw-cn`，源码运行需 `pnpm openclaw ...`，Node.js ≥ 22。
- Ollama 在 Ubuntu 上没有 service 时，手写 `/etc/systemd/system/ollama.service`（ExecStart=/usr/local/bin/ollama serve, Restart=always）→ `daemon-reload` → `enable --now`。

### 10. 本地跑 Agent 的硬件选型
| 方案 | 等效显存 | 可跑模型 | 特点 |
|---|---|---|---|
| Mac mini M4 24/32GB | 统一内存 | 32B 量化 | 静音低功耗，macOS 技能最原生，社区首选 |
| RTX 5070 Ti / 5060 Ti 16GB | 16GB | 32B 量化吃力 | 100+ tok/s，兼顾游戏，CUDA 生态最好 |
| AMD Strix Halo（锐龙 AI Max+ 395）128GB 统一内存 | 可分配 96GB | 70B/235B 量化 | 准系统约 1.5 万，速度 12-17 tok/s |
| 双 RTX 3090 | 48GB | 70B 量化 | 便宜但噪音/功耗/多卡调试折磨人 |
| HX470 (32GB LPDDR5, 4G UMA) | 4G VRAM + GTT | Gemma 4 E4B / 26B MoE | BIOS 中 UMA 设 4G 而非 16G |

### 11. 第三方编程 Agent 接外部模型能力
| 工具 | 接入方式 | 限制 |
|---|---|---|
| Kimi Code CLI | `~/.kimi/config.toml` 的 `[providers]`，type=kimi/openai/anthropic/google-genai/vertexai/openai_responses | 凭证不会自动读 shell 环境变量，需显式配 |
| CodeBuddy (腾讯) | `models.json`（用户级 `~/.codebuddy/` 或项目级） | 仅支持 OpenAI 接口格式，url 必须是完整 `/chat/completions` |
| Qoder | GUI 中 BYOK 选择服务商填 Key | 只能选官方预置服务商列表，无法填自定义 Base URL |
| Claude Code | 环境变量 `ANTHROPIC_BASE_URL` + `ANTHROPIC_MODEL` | 上下文上限由网关决定；`CLAUDE_CODE_DISABLE_1M_CONTEXT=1` 会强制回退 200K |
| Hermes Agent | `~/.hermes/config.yaml` + `.env`，或 `hermes setup/model` | `HERMES_HOME` 可改配置根目录 |

## 常见坑（现象 → 原因 → 解决）

1. **本地模型跑着跑着卡死、一句话都出不来** → OpenClaw 把上下文窗口默认识别成 4096，或设得超出显存 → 在 `models.providers.*.models[]` 里显式写 `contextWindow`，并按显存档位从 4096 递增试探；应急 `/compact` 或 `/new`。

2. **改完 openclaw.json 重启网关失败/配置不生效** → JSON 语法错误（末尾多逗号/少逗号）、`models.mode` 非 merge、或改的是 `models.json` 缓存 → 用 `openclaw doctor` 校验；`models.json` 不要手改。

3. **提示 `clawdbot : 无法将"clawdbot"项识别为...`** → 产品改过三次名（Clawdbot → Moltbot → OpenClaw），命令名已变 → 用 `openclaw`；必要时 `npm list -g --depth=0` / `where.exe openclaw` 确认。

4. **清空浏览器数据后网关连不上** → 清掉了控制台的设备身份，网关把它当新设备拒绝 → `openclaw doctor --generate-gateway-token` 取 Token → 控制台粘贴保存 → 命令行批准配对。

5. **cron 一次性任务一直报 `invalid cron.add params`** → 参数名用错（如 `atMs` 放在 `schedule` 顶层，或混用 `everyMs`/`expr`） → 一次性用 `{"schedule":{"kind":"at","at":"21:15"}}`，周期用 `kind:"cron" + expr`。

6. **QQ/飞书提醒设了但不发消息** → payload 用了 `systemEvent` → 改 `kind: "agentTurn"` 并把 `deliver/channel/to` 配齐。

7. **定时任务必须去面板手动启用** → `~/.openclaw/cron/jobs.json` 里 `enabled: false`，或时区/会话模式配置不当 → 改 `enabled: true`、加 `"timezone": "Asia/Shanghai"`、必要时 `sessionTarget: "isolated"`。

8. **升级后插件全挂/白板** → 大版本废弃了旧插件 SDK（`openclaw/plugin-sdk/compat`、`openclaw/extension-api`） → `grep -r "plugin-sdk/compat"` 定位，改成具体子路径导入或 `api.runtime.agent.runEmbeddedPiAgent({...})`；升级前备份 `.openclaw` 目录。

9. **飞书群里 @ 了机器人却不响应/纠偏指令无效** → `requireMention: true` 必须真正 @ 到机器人（XML `<at user_id="...">`），或 `sessionMode` 不是 `per-chat`，或未完成配对 → 逐项检查并用 `openclaw logs --follow | grep -i "feishu\|steer\|inject"` 确认。

10. **多 Agent 谎报完成、文件乱放、Boss 不检查** → 无工作空间隔离、无验证者、Boss 只有发令权没有管理手段 → 加 Workspace 抽象 + Validator 角色 + TODO.md 状态机，Boss 提示词里写明必须按状态机核对。

11. **上下文压缩后信息丢失、新会话要重新交代** → 只在对话里靠人工搬上下文 → 固定 `CLAUDE.md`/AGENTS.md + 记忆插件自动注入。

12. **Ubuntu 装完 openclaw 提示 command not found** → 安装脚本跑完但 npm 全局 bin 不在 PATH → 把 npm 全局路径加入 PATH 后重开终端，或用 `npx openclaw`。

13. **麒麟工控机装依赖失败（`E: 无法定位软件包 qtbase5-dev`）** → 无 IPv4 默认路由，APT 索引里没有开发包 → 走离线依赖包：在联网机下同版本麒麟源导出 deb，经现有 SSH 连接传入后本地安装。

14. **用第三方网关时 1M 上下文不生效** → 自己写了 `CLAUDE_CODE_DISABLE_1M_CONTEXT=1`，或网关只支持 200K → 删掉该变量，重启后在 `/model` 里看 Context 是否显示 1M；仍为 200K 则是网关侧限制。

15. **误判 HX470 是龙芯，下载了 LoongArch 版微信** → HX470 是 AMD 锐龙 AI 9 HX 470，属 x86_64 → 下载 x86/amd64 的 .deb，用 `sudo apt install ./xxx.deb` 安装。

## 来源
- deepseek/2026-03/2026-03-01_OpenClaw上下文设置修改_bd319648.md
- deepseek/2026-03/2026-03-03_OpenClaw定时任务手动启用排查_075a93ba.md
- deepseek/2026-03/2026-03-09_OpenClaw多Agent飞书群聊配置_25418056.md
- deepseek/2026-03/2026-03-12_多Agent协作系统优化方案_72f96c1c.md
- deepseek/2026-03/2026-03-21_OpenClaw重装清理指南_a1afbc24.md
- deepseek/2026-05/2026-05-05_OpenClaw架构解析_a30a9d38.md
- deepseek/2026-07/2026-07-27_CodeBuddy接外部模型_f5e00362.md
- deepseek/2026-08/2026-08-07_ClaudeCode1M配置解答_55830408.md
