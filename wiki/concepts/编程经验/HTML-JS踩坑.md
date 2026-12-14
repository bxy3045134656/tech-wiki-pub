# HTML/JS 踩坑经验

## D3.js file:// 协议限制

**问题：** 双击打开 `graph.html`（`file://` 协议），浏览器报错 "Unsafe attempt to load URL" 或脚本不执行。

**原因：** Chrome/Edge 把 `file://` URL 当作独立安全源，不允许加载 CDN 资源。

**解决：**
1. 用 Firefox 打开（对 file:// 限制少）
2. 启动本地 HTTP 服务器：
```powershell
cd "workspace根目录"
python -m http.server 8765 --bind 127.0.0.1 --directory "workspace路径"
```
3. 浏览器访问 `http://localhost:8765/path/to/file.html`

**教训：** 前端 HTML 含 CDN 资源，必须用 HTTP 服务器打开，不能直接双击。

---

## D3 力导向图孤立节点飞散

**问题：** 361 个节点只有 9 条边，大部分节点飞出屏幕看不到。

**原因：** 力导向图排斥力（charge: -200）远大于引力，孤立节点互相排斥飞到无限远。

**解决：** 调低排斥力，加强中心引力：
```js
d3.forceSimulation(nodes)
    .force('charge', d3.forceManyBody().strength(-30))  // 从 -200 降到 -30
    .force('center', d3.forceCenter(w/2, h/2).strength(0.1))
    .force('x', d3.forceX(w/2).strength(0.02))          // 额外 x 轴约束
    .force('y', d3.forceY(h/2).strength(0.02))          // 额外 y 轴约束
    .force('collision', d3.forceCollide().radius(8));    // 防重叠
```

**教训：** 稀疏图谱（边少节点多）需要降低排斥力、增加约束。

---

## D3 节点找不到报错

**问题：** `Uncaught Error: node not found: Heartbeat.md`

**原因：** 边的 source/target 引用了不存在的节点 ID。
- wiki 里写 `[[Heartbeat]]` → 实际文件是 `HEARTBEAT.md`
- Windows 不区分大小写，但 JS 严格匹配

**解决：**
1. Python 端建图时过滤：`if src in nodes and tgt in nodes`
2. 路径匹配做大小写不敏感处理
3. D3 侧加 try-catch（治标不治本）

**教训：** 图数据的边，两端节点必须都存在，不能只有一端。

---

_📅 2026-04-18 整理_
_🔗 相关：[[编程经验/index]]_
