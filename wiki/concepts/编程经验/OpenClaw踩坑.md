# OpenClaw 踩坑经验

## Cron delivery 推送配置

**问题：** Cron 任务执行成功但 QQ 收不到推送。

**错误格式：**
```json
"delivery": {
    "mode": "announce",
    "channel": "qqbot:c2c:openid"  // ❌ 合并写法
}
```

**正确格式：**
```json
"delivery": {
    "mode": "announce",
    "channel": "qqbot",              // ✅ 分开
    "to": "qqbot:c2c:openid"
}
```

**Agent 到 QQ 映射：**
| Agent | QQ openid |
|-------|-----------|
| main (诺诺) | 469BB7CC68421A43943DF9D98B100FBA |
| ace | 97DA2BF1970574E31423BAA9C7415770 |

**教训：** delivery 的 channel 和 to 必须分开写，不能合并。

---

## 端口冲突

**问题：** QQ 消息发不过来，两个 Gateway 进程同时运行在 18789 端口。

**原因：** 手动启动 + 正式服务同时运行。

**解决：** 停掉多余进程，只保留一个 Gateway。

**教训：** 不要手动启动 Gateway，用 `schtasks /run /tn "OpenClaw Gateway"`。

---

## 网关重启

**❌ 禁止：**
- `openclaw gateway restart` — 会关闭网关
- `Get-Process node | Stop-Process` — 杀死所有 Node.js 进程
- `taskkill /F /IM node.exe` — 全局杀进程

**✅ 正确：**
```powershell
schtasks /run /tn "OpenClaw Gateway"
```

**教训：** 安全 > 效率，不确定时先查 AGENTS.md 的安全红线。

---

## sub-agent 循环

**问题：** 反复读取同一文件 10+ 次，spawn 36 个 sub-agent，鑫宇连发 3 条"停"。

**教训：**
- 工具报错 **2 次** → 换方法，不要死磕
- 定期 `subagents list` 检查数量
- 鑫宇说"停" → 立刻停，不要解释

---

## OpenClaw Gateway 没有 REST API

**问题：** 开发 Agent Company Desktop v3.0 时，假设 Gateway 有 REST API（`/api/agents`、`/api/sessions` 等），结果全部返回 404。

**原因：** OpenClaw Gateway **没有 REST API**，只暴露 `/health` 端点。所有操作必须通过 CLI 命令完成。

**正确方式：**
```rust
let output = tokio::task::spawn_blocking(|| {
    std::process::Command::new("node")
        .args(&["openclaw", "message", "send", ...])
        .creation_flags(0x08000000) // CREATE_NO_WINDOW
        .output()
}).await?;
```

**教训：** 对接第三方系统，先验证 API 可用性再写代码。

---

## Windows 上 SQLite 路径格式

**问题：** Tauri (Rust) 中使用 `sqlx::SqlitePool::connect()` 连接 SQLite，Windows 上所有 URL 格式都失败：`sqlite:///D:/path`、`sqlite://D:/path`、`sqlite:D:/path`、裸路径 → `code: 14 unable to open database file`。

**原因：** `sqlx` 的 URL 连接方式在 Windows 上对文件路径解析有 bug，`sqlite://` 协议前缀 + Windows 盘符路径组合会失败。

**正确方式：**
```rust
let options = SqliteConnectOptions::new()
    .filename(&db_path)
    .create_if_missing(true);
let pool = sqlx::SqlitePool::connect_with(options).await?;
```

**教训：** Windows 上 SQLite 连接**不要用 URL 格式**，直接用 `SqliteConnectOptions::new().filename(path)`。

---

## openclaw.json Agent 列表路径

**问题：** 桌面应用创建群聊时显示"暂无可用 Agent"，无法选择 Agent。

**原因：** 代码在根级找 `list` 字段，但实际 JSON 结构是 `agents.list`：
```json
{ "agents": { "list": [{ "id": "main" }, { "id": "ace" }] } }
```

**正确方式：**
```rust
struct OpenclawConfig { agents: AgentList }
struct AgentList { list: Vec<Agent> }
```

**教训：** 解析配置文件时，先查看原始 JSON 结构再写代码，不要凭直觉猜字段位置。

---

## 群聊消息路由机制

**问题：** 桌面应用创建群聊后，发消息时 Agent 回复回到私聊窗口，不显示在群聊中。

**原因：** OpenClaw 群聊本质是**在私聊会话上加标记**（`[群聊:xxx]`），没有独立的群聊会话。前端发消息时需优先匹配 `chatType === 'group'` 的会话。

**解决：** 前端优先查找 `chatType === 'group'` 的会话，回退到 `direct`。

**教训：** 理解底层架构（群聊=私聊+标记）是修复路由问题的前提。

---

_📅 2026-04-18 整理 + 2026-04-19 补充_
_🔗 相关：[[编程经验/index]]、[[AI与Agent系统]]_
