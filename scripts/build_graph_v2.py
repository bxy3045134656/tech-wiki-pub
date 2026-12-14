#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
build_graph_v2.py — 知识图谱构建（优化版）

改进:
  1. 只扫描 tech-wiki/wiki/ 和 memory/（排除 .trash, projects, agents 等）
  2. 支持 SHA256 增量编译（未改文件跳过）
  3. 自动追加操作日志到 log/

用法:
    python build_graph_v2.py <wiki根目录>

输出:
    wiki/graph.json
    wiki/graph.html
    log/YYYYMMDD.md（追加）
"""

import os
import re
import sys
import json
import io
import hashlib
from pathlib import Path
from collections import defaultdict
from datetime import datetime

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8', errors='replace')
sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding='utf-8', errors='replace')

# ======================== 配置 ========================

# 只扫描这些目录
SCAN_DIRS = ['wiki', 'raw/notes', 'raw/reference']

# 排除目录
EXCLUDE_DIRS = {
    'node_modules', '.git', '__pycache__', 'venv', '.venv',
    'dist', 'build', 'target', '.trash', 'trash',
    'projects', 'agents', 'skills', 'memory',
    'dream', '.dreams', 'backup', 'philosophy',
    'self-improving', 'ai-history', 'tieba-heartbeat',
}

# 类别映射
CATEGORY_MAP = {
    'wiki/concepts': 'wiki_concept',
    'wiki/entities': 'wiki_entity',
    'wiki/summaries': 'wiki_summary',
    'wiki/outputs': 'wiki_output',
    'raw/notes': 'raw_notes',
    'raw/reference': 'raw_reference',
}

COLORS = {
    'wiki_concept': '#4CAF50',
    'wiki_entity': '#2196F3',
    'wiki_summary': '#8BC34A',
    'wiki_output': '#FFC107',
    'raw_notes': '#66BB6A',
    'raw_reference': '#78909C',
    'index': '#FFFFFF',
    'unknown': '#BDBDBD',
}

# ======================== 工具函数 ========================

def compute_sha256(filepath: Path) -> str:
    """计算文件 SHA256"""
    h = hashlib.sha256()
    try:
        with open(filepath, 'rb') as f:
            for chunk in iter(lambda: f.read(8192), b''):
                h.update(chunk)
        return h.hexdigest()
    except Exception:
        return ''

def load_cache(cache_path: Path) -> dict:
    """加载增量缓存"""
    if cache_path.exists():
        try:
            with open(cache_path, 'r', encoding='utf-8') as f:
                return json.load(f)
        except Exception:
            pass
    return {'files': {}, 'stats': {}}

def find_wikilinks(text: str) -> list[str]:
    return re.findall(r'\[\[([^\]]+)\]\]', text)

def get_category(rel_path: str) -> str:
    for prefix, cat in sorted(CATEGORY_MAP.items(), key=lambda x: -len(x[0])):
        if rel_path.replace('\\', '/').startswith(prefix):
            return cat
    if rel_path.startswith('wiki/'):
        return 'wiki_concept'
    return 'unknown'

def get_display_label(rel_path: str, category: str) -> str:
    name = Path(rel_path).stem
    if category == 'wiki_summary':
        return name.replace('_', ' ')
    return name

# ======================== 构建图谱 ========================

def build_graph(wiki_root: Path, cache: dict = None) -> tuple:
    """构建知识图谱，支持增量编译"""

    nodes = {}
    edges = defaultdict(int)
    file_index = {}
    cache = cache or {'files': {}}
    new_cache = {'files': {}, 'stats': {}}
    scanned = 0
    skipped = 0

    # 扫描目录
    all_md_files = []
    for scan_dir in SCAN_DIRS:
        d = wiki_root / scan_dir
        if not d.exists():
            continue
        for f in d.rglob('*.md'):
            if f.name in ('graph.json', 'graph.html', 'SKILL.md'):
                continue
            if any(part in EXCLUDE_DIRS for part in f.parts):
                continue
            all_md_files.append(f)

    print(f"  找到 {len(all_md_files)} 个 .md 文件")

    # 建立文件索引（大小写不敏感）
    for fp in all_md_files:
        try:
            rel = str(fp.relative_to(wiki_root)).replace('\\', '/')
        except ValueError:
            continue
        file_index[rel.lower()] = fp

    # 扫描每个文件
    for fp in all_md_files:
        try:
            rel = str(fp.relative_to(wiki_root)).replace('\\', '/')
        except ValueError:
            continue

        # SHA256 增量检查
        current_hash = compute_sha256(fp)
        cached_hash = cache.get('files', {}).get(rel, {}).get('hash', '')

        if current_hash == cached_hash and cache.get('files', {}).get(rel, {}).get('node'):
            # 使用缓存的节点
            cached_node = cache['files'][rel]['node']
            nodes[rel] = cached_node
            scanned += 1
            continue

        skipped += 1
        category = get_category(rel)
        node_id = rel

        nodes[node_id] = {
            'id': node_id,
            'label': get_display_label(rel, category),
            'category': category,
            'path': node_id,
            'color': COLORS.get(category, '#BDBDBD'),
        }

        # 保存到缓存
        new_cache['files'][rel] = {
            'hash': current_hash,
            'node': nodes[node_id],
        }

        # 提取 wikilinks
        try:
            content = fp.read_text(encoding='utf-8', errors='replace')
        except Exception:
            continue

        links = find_wikilinks(content)
        for link in links:
            link = link.strip()
            if not link or link.startswith('#'):
                continue
            if '#' in link:
                link = link.split('#')[0]
                if not link:
                    continue

            target_id = resolve_link(link, fp, wiki_root, file_index)
            if target_id and target_id != node_id:
                edges[(node_id, target_id)] += 1

    new_cache['stats'] = {
        'scanned': scanned,
        'rebuilt': skipped,
        'total': len(nodes),
        'edges': len(edges),
        'timestamp': datetime.now().isoformat(),
    }

    return {
        'nodes': list(nodes.values()),
        'edges': [
            {'source': src, 'target': tgt, 'count': count}
            for (src, tgt), count in sorted(edges.items())
            if src in nodes and tgt in nodes
        ]
    }, new_cache, len(all_md_files), scanned, skipped


def resolve_link(link: str, source_file: Path, wiki_root: Path, file_index: dict) -> str:
    """解析 wikilink（大小写不敏感）"""
    source_dir = source_file.parent
    candidates = set()

    candidates.add((source_dir / link).resolve())
    candidates.add((source_dir / (link + '.md')).resolve())
    candidates.add((wiki_root / link).resolve())
    candidates.add((wiki_root / (link + '.md')).resolve())

    for c in candidates:
        try:
            rel = str(c.relative_to(wiki_root)).replace('\\', '/')
            if rel.lower() in file_index:
                return str(file_index[rel.lower()].relative_to(wiki_root)).replace('\\', '/')
        except ValueError:
            pass

    link_lower = link.lower()
    if not link_lower.endswith('.md'):
        link_lower += '.md'

    best_match = None
    best_len = 0
    for lower_path, actual_path in file_index.items():
        if lower_path == link_lower:
            try:
                return str(actual_path.relative_to(wiki_root)).replace('\\', '/')
            except ValueError:
                pass
        if lower_path.endswith('/' + link_lower) and len(link_lower) > best_len:
            best_match = actual_path
            best_len = len(link_lower)

    if best_match:
        try:
            return str(best_match.relative_to(wiki_root)).replace('\\', '/')
        except ValueError:
            pass

    return None


# ======================== HTML 可视化 ========================

def generate_html(graph: dict) -> str:
    nodes_json = json.dumps(graph['nodes'], ensure_ascii=False)
    edges_json = json.dumps(graph['edges'], ensure_ascii=False)
    colors_json = json.dumps(COLORS, ensure_ascii=False)
    node_count = len(graph['nodes'])
    edge_count = len(graph['edges'])

    html = """<!DOCTYPE html>
<html lang="zh-CN">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>\\U0001f99e 诺诺的知识图谱</title>
    <script src="https://d3js.org/d3.v7.min.js"></script>
    <style>
        * { margin: 0; padding: 0; box-sizing: border-box; }
        body { font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif; background: #1a1a2e; color: #eee; overflow: hidden; }
        #header { position: fixed; top: 0; left: 0; right: 0; z-index: 100; background: linear-gradient(135deg, #16213e 0%, #1a1a2e 100%); padding: 12px 20px; display: flex; align-items: center; gap: 16px; border-bottom: 1px solid #333; }
        #header h1 { font-size: 18px; font-weight: 600; color: #4fc3f7; }
        #search { flex: 1; max-width: 300px; padding: 8px 12px; border: 1px solid #444; border-radius: 8px; background: #0f0f23; color: #eee; font-size: 14px; }
        #stats { font-size: 12px; color: #888; }
        #legend { position: fixed; bottom: 20px; left: 20px; z-index: 100; background: rgba(22, 33, 62, 0.9); padding: 12px 16px; border-radius: 8px; font-size: 12px; }
        .legend-item { display: flex; align-items: center; gap: 8px; margin: 4px 0; }
        .legend-dot { width: 10px; height: 10px; border-radius: 50%; flex-shrink: 0; }
        svg { width: 100vw; height: 100vh; }
        .link { stroke: #444; stroke-opacity: 0.4; }
        .node { cursor: pointer; }
        .node text { font-size: 10px; fill: #ccc; pointer-events: none; }
    </style>
</head>
<body>
    <div id="header">
        <h1>\\U0001f99e 知识图谱</h1>
        <input type="text" id="search" placeholder="搜索节点...">
        <span id="stats">PLACEHOLDER_STATS</span>
    </div>
    <div id="legend"></div>
    <svg id="graph"></svg>
    <script>
        var graphData = { "nodes": PLACEHOLDER_NODES, "edges": PLACEHOLDER_EDGES };
        var COLORS = PLACEHOLDER_COLORS;
        var width = window.innerWidth, height = window.innerHeight;
        var svg = d3.select('#graph').attr('width', width).attr('height', height);
        var g = svg.append('g');
        var zoom = d3.zoom().scaleExtent([0.1, 4]).on('zoom', function(e) { g.attr('transform', e.transform); });
        svg.call(zoom);
        var simulation = d3.forceSimulation(graphData.nodes)
            .force('link', d3.forceLink(graphData.edges).id(d => d.id).distance(80))
            .force('charge', d3.forceManyBody().strength(-30))
            .force('center', d3.forceCenter(width/2, height/2).strength(0.1))
            .force('collision', d3.forceCollide().radius(8))
            .force('x', d3.forceX(width/2).strength(0.02))
            .force('y', d3.forceY(height/2).strength(0.02))
            .alphaDecay(0.01);
        var links = g.selectAll('.link').data(graphData.edges).join('line').attr('class','link').attr('stroke-width', d => Math.sqrt(d.count));
        var nodeGroups = g.selectAll('.node').data(graphData.nodes).join('g').attr('class','node').call(d3.drag().on('start',dragStarted).on('drag',dragged).on('end',dragEnded));
        nodeGroups.append('circle').attr('r', d => { var deg = graphData.edges.filter(e => { var s = typeof e.source==='object'?e.source.id:e.source; var t = typeof e.target==='object'?e.target.id:e.target; return s===d.id||t===d.id; }).length; return Math.max(6,Math.min(14,6+deg*2)); }).attr('fill', d => d.color||'#BDBDBD').attr('stroke','#555').attr('stroke-width',1.5);
        nodeGroups.append('text').text(d => d.label).attr('x',14).attr('y',4);
        var legend = d3.select('#legend');
        var cats = []; graphData.nodes.forEach(n => { if(cats.indexOf(n.category)<0) cats.push(n.category); });
        cats.sort(); cats.forEach(c => { var item = legend.append('div').attr('class','legend-item'); item.append('div').attr('class','legend-dot').style('background',COLORS[c]||'#BDBDBD'); item.append('span').text(c.replace(/_/g,' ')); });
        simulation.on('tick', () => { links.attr('x1',d=>d.source.x).attr('y1',d=>d.source.y).attr('x2',d=>d.target.x).attr('y2',d=>d.target.y); nodeGroups.attr('transform',d=>'translate('+d.x+','+d.y+')'); });
        function dragStarted(e,d){ if(!e.active) simulation.alphaTarget(0.3).restart(); d.fx=d.x; d.fy=d.y; }
        function dragged(e,d){ d.fx=e.x; d.fy=e.y; }
        function dragEnded(e,d){ if(!e.active) simulation.alphaTarget(0); d.fx=null; d.fy=null; }
        document.getElementById('search').addEventListener('input',function(){ var q=this.value.toLowerCase(); nodeGroups.classed('dimmed',function(d){return d.label.toLowerCase().indexOf(q)<0&&d.path.toLowerCase().indexOf(q)<0;}); });
    </script>
</body>
</html>"""

    html = html.replace('PLACEHOLDER_NODES', nodes_json)
    html = html.replace('PLACEHOLDER_EDGES', edges_json)
    html = html.replace('PLACEHOLDER_COLORS', colors_json)
    html = html.replace('PLACEHOLDER_STATS', f'{node_count} 节点 · {edge_count} 连接')
    return html


# ======================== 日志记录 ========================

def append_log(wiki_root: Path, stats: dict):
    """追加操作日志"""
    log_dir = wiki_root / 'log'
    log_dir.mkdir(parents=True, exist_ok=True)
    today = datetime.now().strftime('%Y-%m-%d')
    now = datetime.now().strftime('%H:%M')
    log_file = log_dir / f'{today}.md'

    log_entry = f"""## [{now}] build_graph | 知识图谱构建

- 扫描文件: {stats.get('total', 0)} 个
- 重建节点: {stats.get('rebuilt', 0)} 个（缓存命中: {stats.get('scanned', 0)}）
- 节点总数: {stats.get('total', 0)} 个
- 连接总数: {stats.get('edges', 0)} 条

"""

    if log_file.exists():
        content = log_file.read_text(encoding='utf-8')
        if f'## [{now}]' not in content:
            log_file.write_text(content + log_entry, encoding='utf-8')
    else:
        log_file.write_text(f'# {today}\n\n' + log_entry, encoding='utf-8')


# ======================== 主函数 ========================

def main():
    if len(sys.argv) < 2:
        print("用法: python build_graph_v2.py <wiki根目录>")
        print("示例: python build_graph_v2.py D:/openclaw/data/.openclaw/workspace/tech-wiki")
        sys.exit(1)

    wiki_root = Path(sys.argv[1])
    if not wiki_root.exists():
        print(f"❌ 目录不存在: {wiki_root}")
        sys.exit(1)

    print(f"🔍 构建知识图谱: {wiki_root}")

    # 加载缓存
    cache_path = wiki_root / 'wiki' / '.graph_cache.json'
    cache = load_cache(cache_path)

    # 构建图谱
    graph, new_cache, total_files, scanned, skipped = build_graph(wiki_root, cache)

    categories = defaultdict(int)
    for node in graph['nodes']:
        categories[node['category']] += 1

    print(f"\n✅ 扫描了 {total_files} 个文件")
    print(f"📊 重建 {skipped} 个节点，缓存命中 {scanned} 个")
    print(f"📊 总计 {len(graph['nodes'])} 个节点，{len(graph['edges'])} 条边")
    print("\n📁 按类别分布:")
    for cat, count in sorted(categories.items(), key=lambda x: -x[1]):
        print(f"   {cat}: {count}")

    # 保存图谱
    output_dir = wiki_root / 'wiki'
    output_dir.mkdir(parents=True, exist_ok=True)

    json_path = output_dir / 'graph.json'
    with open(json_path, 'w', encoding='utf-8') as f:
        json.dump(graph, f, ensure_ascii=False, indent=2)
    print(f"\n📄 图谱数据: {json_path}")

    # 保存缓存
    with open(cache_path, 'w', encoding='utf-8') as f:
        json.dump(new_cache, f, ensure_ascii=False, indent=2)
    print(f"💾 增量缓存: {cache_path}")

    # 生成 HTML
    html_content = generate_html(graph)
    html_path = output_dir / 'graph.html'
    with open(html_path, 'w', encoding='utf-8') as f:
        f.write(html_content)
    print(f"🌐 可视化页面: {html_path}")

    # 追加日志
    append_log(wiki_root, new_cache.get('stats', {}))
    print(f"📝 日志已更新")


if __name__ == '__main__':
    main()
