# KB Lite

Obsidian 风格的知识库单页前端（轻量、全离线、零 CDN）。

- 技术栈：原生 HTML/CSS/ES Modules，无构建工具，无 npm 依赖
- 外部库：仅 d3 v7（`static/d3.v7.min.js`，本地文件 + SRI 校验）
- 后端：Python 3 + markdown 库（只读，绝不修改原始 md）
- 端口：8084（systemd user 服务 `kb-lite.service`，已 enable，linger 已开启）

## 目录
```
web-lite/
├── index.html      页面骨架
├── style.css       Obsidian 暗/亮主题
├── app.js          路由 / 目录树 / 渲染 / 搜索 / 快捷键
├── graph.js        d3 力导向图谱
├── serve.py        后端 API + 静态服务
└── static/d3.v7.min.js
```

## API
| 端点 | 说明 |
|---|---|
| `GET /api/tree` | 目录树（wiki + raw，排除 _fragments/_fragments_merged/node_modules/.git/web-quartz） |
| `GET /api/file?path=` | 渲染后 HTML + title/tags/frontmatter/outline/backlinks |
| `GET /api/search?q=&limit=` | 标题/路径/标签/正文子串 + 模糊子序列，wiki 加权 |
| `GET /api/graph` | 节点 + 边（合并 graph.json） |
| `GET /api/backlinks?path=` | 反链 |
| `GET /api/reload` | 重建索引 |
| `GET /health` | 健康检查 |

## 快捷键
Ctrl/Cmd+K 搜索 · Ctrl/Cmd+P 快速切换 · Ctrl/Cmd+G 图谱 · Ctrl/Cmd+Shift+L 折叠侧栏 · Ctrl/Cmd+E 右侧栏 · Ctrl/Cmd+D 切换主题 · Esc 关闭

## 运维
```bash
systemctl --user status kb-lite.service
systemctl --user restart kb-lite.service
journalctl --user -u kb-lite.service -f
curl localhost:8084/health
curl localhost:8084/api/reload    # 新增/修改 md 后刷新索引
```
