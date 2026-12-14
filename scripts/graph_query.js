// 知识图谱关联查询
// 用法: node graph_query.js "关键词" [maxResults]
// 例: node graph_query.js "FPGA" 10

const fs = require('fs');
const path = require('path');
const scriptDir = __dirname;
const graphPath = path.join(scriptDir, '..', 'wiki', 'graph.json');
const args = process.argv.slice(2);

if (args.length < 1) {
  console.log('用法: node graph_query.js "关键词" [最大结果数]');
  console.log('示例: node graph_query.js "FPGA" 10');
  process.exit(1);
}

const keyword = args[0].toLowerCase();
const maxResults = parseInt(args[1]) || 10;

const graph = JSON.parse(fs.readFileSync(graphPath, 'utf8'));
const nodes = graph.nodes || [];
const edges = graph.edges || [];

// 关键词匹配节点
const match = (text) => text.toLowerCase().includes(keyword);
const matchedIds = new Set();

nodes.forEach(n => {
  if (match(n.id) || match(n.label) || match(n.category || '') || match(n.path || '')) {
    matchedIds.add(n.id);
  }
});

// 找到关联节点（通过边连接）
const relatedIds = new Set();
edges.forEach(e => {
  if (matchedIds.has(e.source)) relatedIds.add(e.target);
  if (matchedIds.has(e.target)) relatedIds.add(e.source);
});

// 去重：已匹配的也算
relatedIds.forEach(id => matchedIds.add(id));

// 输出结果
const results = nodes.filter(n => matchedIds.has(n.id)).slice(0, maxResults);

if (results.length === 0) {
  console.log(`未找到与 "${keyword}" 相关的节点`);
} else {
  console.log(`找到 ${results.length} 个相关节点:`);
  results.forEach(n => {
    const edgeCount = edges.filter(e => e.source === n.id || e.target === n.id).length;
    console.log(`  [${n.category}] ${n.label} (${n.path}) - ${edgeCount} 条关联`);
  });
}
