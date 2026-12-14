
#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
build_graph_v3.py — 知识图谱构建（全库版）

相比 v2：
  1. 扫描 wiki/ + raw/notes + raw/reference + raw/personal（+ raw/brain-only 蒸馏笔记）
  2. raw/chat-archive 全部原始会话（含 _fragments 碎片、_fragments_merged、archive 归档）
     一律排除，不生成节点、不参与提及匹配；非原文的蒸馏/知识页正常收录
  3. 节点：文件节点（concept/note/reference/personal/chat）+ tag 节点 + project 中心节点
  4. 边：
       - wiki [[双链]]（含 [[目标|别名]]）；解析不到 → markdown-link-unresolved 虚线节点
       - 相对路径 markdown 链接 [文字](path.md)
       - 同 tag：<=30 节点的 tag 两两相连，超过则扇出到 tag 中心节点
       - （已移除 chat-archive 的 project/source 中心节点与 concept→chat 提及边）

输出 wiki/graph.json（兼容 {nodes:[{id,label,category,path,color}], edges:[{source,target,count}]}，
额外 weight/type 字段）与 wiki/graph-stats.json。只读扫描。

用法：python3 scripts/build_graph_v3.py [仓库根目录]
"""

import os
import re
import sys
import json
from pathlib import Path
from collections import defaultdict

ROOT = Path(sys.argv[1] if len(sys.argv) > 1 else Path(__file__).resolve().parent.parent).resolve()
OUT_GRAPH = ROOT / 'wiki' / 'graph.json'
OUT_STATS = ROOT / 'wiki' / 'graph-stats.json'

WALK_DIRS = ['wiki', 'raw/notes', 'raw/reference', 'raw/personal', 'raw/brain-only']
# 原始会话归档目录：绝对排除（主会话/碎片/合并/嵌套 archive）
EXCLUDE_PREFIXES = ('raw/chat-archive/',)

TAG_FANOUT_LIMIT = 30
MAX_FILE_BYTES = 2 * 1024 * 1024

CAT_COLORS = {
    'concept': '#4CAF50',
    'note': '#66BB6A',
    'reference': '#78909C',
    'personal': '#BA68C8',
    'tag': '#29B6F6',
    'project': '#EF5350',
    'unresolved': '#9E9E9E',
}

CATEGORY_BY_PREFIX = [
    ('wiki/concepts', 'concept'),
    ('wiki/summaries', 'concept'),
    ('wiki/entities', 'concept'),
    ('wiki/guides', 'concept'),
    ('wiki', 'concept'),
    ('raw/notes', 'note'),
    ('raw/reference', 'reference'),
    ('raw/personal', 'personal'),
    ('raw/brain-only', 'note'),
]

DATE_PREFIX_RE = re.compile(r'^\d{4}-\d{2}-\d{2}[_-]?')
HASH_SUFFIX_RE = re.compile(r'_[0-9a-f]{8}(?:_\d+)?$')
WIKILINK_RE = re.compile(r'\[\[([^\[\]]+?)\]\]')
MDLINK_RE = re.compile(r'(?<!!)\[[^\[\]]*\]\(([^()\s]+\.md)(?:#[^()]*)?\)')
FRONTMATTER_RE = re.compile(r'^---\s*\n(.*?)\n---\s*\n', re.S)
TAG_LINE_RE = re.compile(r'^tags?\s*:\s*(.*)$', re.M)
HASHTAG_RE = re.compile(r'(?<![#\w])#([\w\u4e00-\u9fff][\w\u4e00-\u9fff/-]{1,29})')
CPP_PREPROC = {'define', 'include', 'ifndef', 'endif', 'pragma', 'ifdef', 'else', 'undef', 'error'}


def norm_rel(p):
    return str(p).replace('\\', '/').lstrip('./')


def category_of(rel):
    for prefix, cat in CATEGORY_BY_PREFIX:
        if rel == prefix or rel.startswith(prefix + '/'):
            return cat
    return 'note'


def display_label(rel):
    stem = Path(rel).stem
    return stem.strip() or Path(rel).stem


def iter_md(rel_dir):
    base = ROOT / rel_dir
    if not base.is_dir():
        return
    for dirpath, dirnames, filenames in os.walk(base):
        dirnames[:] = sorted(d for d in dirnames if not d.startswith('.'))
        for fn in sorted(filenames):
            if not fn.endswith('.md'):
                continue
            rel = norm_rel(Path(dirpath, fn).relative_to(ROOT))
            resolved = (ROOT / rel).resolve()
            if (rel.startswith(EXCLUDE_PREFIXES)
                    or not resolved.is_relative_to(ROOT)
                    or resolved.is_relative_to((ROOT / "raw/chat-archive").resolve())):
                continue
            yield rel


def read_text(path, limit=None):
    try:
        with open(path, 'rb') as f:
            data = f.read(limit) if limit else f.read()
        return data.decode('utf-8', errors='replace')
    except OSError:
        return ''


def split_frontmatter(text):
    m = FRONTMATTER_RE.match(text)
    if not m:
        return {}, text
    fm = {}
    for line in m.group(1).splitlines():
        if ':' in line and not line.startswith((' ', '\t', '-')):
            k, v = line.split(':', 1)
            fm[k.strip()] = v.strip().strip('"\'')
    return fm, text[m.end():]


def parse_tags(fm, body):
    tags = set()
    raw = fm.get('tags') or fm.get('tag')
    if raw:
        if raw.startswith('[') and raw.endswith(']'):
            parts = re.split(r'[,，]', raw[1:-1])
        else:
            parts = re.split(r'[,，\s]+', raw)
        for t in parts:
            t = t.strip().strip('"\'#')
            if t:
                tags.add(t)
    else:
        m = TAG_LINE_RE.search(body[:4000])
        if m:
            for t in re.split(r'[,，\s]+', m.group(1).strip()):
                t = t.strip().strip('"\'#')
                if t:
                    tags.add(t)
    for t in HASHTAG_RE.findall(body[:20000]):
        if t.lower() in CPP_PREPROC:
            continue
        tags.add(t)
    tags.discard('')
    return tags


def strip_code_blocks(text):
    return re.sub(r'\`\`\`.*?\`\`\`', '\n', text, flags=re.S)


nodes = {}
edges = defaultdict(int)
file_texts = {}
name_index = defaultdict(list)


def add_node(nid, label, category, path, **extra):
    if nid in nodes:
        return
    node = {'id': nid, 'label': label, 'category': category,
            'path': path, 'color': CAT_COLORS.get(category, '#BDBDBD')}
    node.update(extra)
    nodes[nid] = node


def add_edge(a, b, etype, count=1):
    if a == b or a not in nodes or b not in nodes:
        return
    edges[(a, b, etype)] += count


# ---- 1. 文件节点
for scan_dir in WALK_DIRS:
    for rel in iter_md(scan_dir):
        cat = category_of(rel)
        add_node(rel, display_label(rel), cat, rel)
        text = read_text(ROOT / rel, MAX_FILE_BYTES)
        fm, body = split_frontmatter(text)
        tags = parse_tags(fm, body)
        file_texts[rel] = (text, tags)
        name_index[Path(rel).stem].append(rel)
        if display_label(rel) != Path(rel).stem:
            name_index[display_label(rel)].append(rel)

# ---- 1b. 原始会话归档(raw/chat-archive)已在 iter_md/EXCLUDE_PREFIXES 中整体排除


# ---- 2. wiki 双链
def _pick(hits, origin_rel, suffix=''):
    """按优先级挑选：wiki 同目录 > 任意 wiki 下匹配 > 其他。"""
    hits = [r for r in hits if r != origin_rel and r.endswith(suffix)]
    if not hits:
        return None
    same_dir = [r for r in hits if Path(r).parent == Path(origin_rel).parent]
    if same_dir:
        return same_dir[0]
    in_wiki = [r for r in hits if r.startswith('wiki/')]
    return (in_wiki or hits)[0]


def resolve_wikilink(target, origin_rel):
    t = target.strip()
    if '|' in t:
        t = t.split('|', 1)[0]
    if '#' in t:
        t = t.split('#', 1)[0]
    t = norm_rel(t.strip()).rstrip('/')
    if not t:
        return None
    # 1) 显式路径（可能是 wiki 根相对，也可能是“概念组/页名”这类组内相对）
    if '/' in t:
        cand = t if t.endswith('.md') else t + '.md'
        for base in ('', 'wiki/', str(Path(origin_rel).parent) + '/'):
            alt = norm_rel(base + cand)
            hit = _pick([alt], origin_rel)
            if hit:
                return hit
        # 组内相对：目标页名在 wiki 下同名且路径以该组结尾；或按末段文件名匹配
        suffix = '/' + cand
        hits = [r for r in nodes if r.endswith(suffix) and r.startswith('wiki/')]
        hit = _pick(hits, origin_rel)
        if hit:
            return hit
        leaf = t.rsplit('/', 1)[-1]
        hit = _pick(name_index.get(Path(leaf).stem if leaf.endswith('.md') else leaf, []), origin_rel, '.md')
        if hit:
            return hit
        # 显式相对/根相对路径（../raw/personal/xx）
        for up in range(1, 5):
            alt = norm_rel(str(Path(*['..'] * up) / cand))
            hit = _pick([str(Path(origin_rel).parent / alt)], origin_rel)
            if hit:
                return hit
    # 2) 仅按文件名匹配
    stem = Path(t).stem
    hits = name_index.get(stem, [])
    hit = _pick(hits, origin_rel, '.md')
    if not hit and not t.endswith('.md'):
        hit = _pick(name_index.get(t, []), origin_rel, '.md')
    if not hit:
        hit = _pick(name_index.get(stem, []), origin_rel)
    return hit


unresolved = {}

for rel, (text, _tags) in file_texts.items():
    body = strip_code_blocks(text)
    for m in WIKILINK_RE.finditer(body):
        raw_target = m.group(1)
        if 'raw/chat-archive/' in raw_target.replace('\\', '/'):
            continue
        target = resolve_wikilink(raw_target, rel)
        if target:
            add_edge(rel, target, 'wikilink')
            continue
        name = raw_target.split('|')[0].split('#')[0].strip()
        if not name:
            continue
        uid = 'unresolved:' + name
        if uid not in nodes:
            unresolved[uid] = name
            add_node(uid, name, 'unresolved', '', dashed=True)
        add_edge(rel, uid, 'unresolved')

# ---- 3. md 相对链接
for rel, (text, _tags) in file_texts.items():
    body = strip_code_blocks(text)
    for m in MDLINK_RE.finditer(body):
        raw = m.group(1)
        if 'raw/chat-archive/' in raw.replace('\\', '/'):
            continue
        if raw.startswith(('http://', 'https://', 'mailto:')):
            continue
        raw = raw.split('#')[0]
        cand = norm_rel(str(Path(rel).parent / raw))
        if cand in nodes:
            add_edge(rel, cand, 'mdlink')
        else:
            uid = 'unresolved:' + raw
            if uid not in nodes:
                unresolved[uid] = raw
                add_node(uid, raw.split('/')[-1].rsplit('.md', 1)[0], 'unresolved', '', dashed=True)
            add_edge(rel, uid, 'unresolved')

# ---- 4. 标签
tag_members = defaultdict(list)
for rel, (_t, tags) in file_texts.items():
    for t in tags:
        tag_members[t].append(rel)

for tag, members in tag_members.items():
    tid = 'tag:' + tag
    add_node(tid, '#' + tag, 'tag', '', tag=tag)
    members = sorted(set(members))
    if len(members) < 2:
        continue
    n = len(members)
    if n <= TAG_FANOUT_LIMIT:
        for i in range(n):
            add_edge(members[i], tid, 'tag')
            for j in range(i + 1, n):
                add_edge(members[i], members[j], 'same-tag')
    else:
        for m in members:
            add_edge(m, tid, 'tag')

# ---- 5. chat 中心节点与 concept→chat 提及已移除（原始会话不入图谱）

# ---- 统计
node_categories = defaultdict(int)
for n in nodes.values():
    node_categories[n['category']] += 1

deg = defaultdict(int)
edge_list = []
for (a, b, t), c in edges.items():
    if a not in nodes or b not in nodes:
        continue
    w = min(c, 2) if t in ('tag', 'project', 'source') else c
    edge_list.append({'source': a, 'target': b, 'count': c, 'weight': w, 'type': t})
    deg[a] += 1
    deg[b] += 1

adj = defaultdict(set)
for e in edge_list:
    adj[e['source']].add(e['target'])
    adj[e['target']].add(e['source'])

seen = set()
components = []
for nid in nodes:
    if nid in seen:
        continue
    stack = [nid]
    seen.add(nid)
    size = 0
    while stack:
        cur = stack.pop()
        size += 1
        for nb in adj.get(cur, ()):
            if nb not in seen:
                seen.add(nb)
                stack.append(nb)
    components.append(size)
components.sort(reverse=True)
isolated = sum(1 for nid in nodes if deg[nid] == 0)

graph = {'nodes': list(nodes.values()), 'edges': edge_list}
OUT_GRAPH.parent.mkdir(parents=True, exist_ok=True)
with open(OUT_GRAPH, 'w', encoding='utf-8') as f:
    json.dump(graph, f, ensure_ascii=False, separators=(',', ':'))

by_edge_type = defaultdict(int)
for e in edge_list:
    by_edge_type[e['type']] += 1

stats = {
    'generated_by': 'scripts/build_graph_v3.py',
    'nodes': len(nodes),
    'edges': len(edge_list),
    'by_category': dict(sorted(node_categories.items(), key=lambda x: -x[1])),
    'by_edge_type': dict(sorted(by_edge_type.items(), key=lambda x: -x[1])),
    'edge_count_sum': sum(e['count'] for e in edge_list),
    'isolated_nodes': isolated,
    'components': len(components),
    'largest_component': components[0] if components else 0,
    'top10_component_sizes': components[:10],
    'unresolved_links': len(unresolved),
    'tags': len(tag_members),
    'project_nodes': sum(1 for n in nodes.values() if n['category'] == 'project' and 'project' in n),
    'source_nodes': sum(1 for n in nodes.values() if n['category'] == 'project' and 'source' in n),
    'files_scanned': {'wiki_and_raw_notes': len(file_texts), 'chat_archive': 0},
    'excluded_prefixes': list(EXCLUDE_PREFIXES),
}
with open(OUT_STATS, 'w', encoding='utf-8') as f:
    json.dump(stats, f, ensure_ascii=False, indent=2)

print(json.dumps(stats, ensure_ascii=False, indent=2))
