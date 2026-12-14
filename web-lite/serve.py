#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""KB Lite - Obsidian-like lightweight read-only frontend. Port 8084."""
import os, re, json, html, unicodedata, threading
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
from urllib.parse import urlparse, parse_qs, quote, unquote
import markdown

KB_ROOT = os.environ.get("KB_ROOT", "/home/xinyu/knowledge-base")
WEB_ROOT = os.path.join(KB_ROOT, "web-lite")
GRAPH_JSON = os.path.join(KB_ROOT, "wiki", "graph.json")
PORT = int(os.environ.get("KB_LITE_PORT", "8084"))
HOST = os.environ.get("KB_LITE_HOST", "0.0.0.0")
ROOTS = [("wiki", "Wiki"), ("raw", "Raw")]
EXCLUDE_DIRS = {"_fragments", "_fragments_merged", "node_modules", ".git", "web-quartz",
                "web", "web-lite", ".obsidian", "scripts", "log", ".index", "__pycache__"}
EXCLUDE_FILES = {".compile_cache.json", ".pdf_extract_cache.json"}
# raw/chat-archive 会话归档（含碎片）以及与它并列的 archive 目录: 不进入树/搜索/图谱
EXCLUDE_PREFIXES = ("raw/chat-archive", "raw/archive/", "chat-archive")
MD_EXTENSIONS = ["extra", "tables", "fenced_code", "sane_lists", "admonition"]
MD_EXTENSION_CONFIGS = {}


def _slugify(value, separator='-'):
    value = unicodedata.normalize('NFKC', str(value)).strip().lower()
    value = re.sub(r"[^\w\u4e00-\u9fff\- ]+", "", value)
    value = re.sub(r"\s+", separator, value)
    return value.strip(separator)


def _md():
    return markdown.Markdown(extensions=MD_EXTENSIONS, extension_configs=MD_EXTENSION_CONFIGS)


def _safe_path(rel):
    rel = unquote(rel or '').replace(chr(92), '/').lstrip('/')
    full = os.path.realpath(os.path.join(KB_ROOT, rel))
    root = os.path.realpath(KB_ROOT)
    if full != root and not full.startswith(root + os.sep):
        return None
    return full


def _excluded(rel):
    rel = rel.replace(chr(92), '/')
    norm = unicodedata.normalize('NFC', rel).lstrip('/')
    for pref in EXCLUDE_PREFIXES:
        if norm == pref or norm.startswith(pref + '/'):
            return True
    parts = rel.split('/')
    for p in parts[:-1]:
        if p in EXCLUDE_DIRS or p.startswith('.'):
            return True
    if parts[-1] in EXCLUDE_FILES or parts[-1].startswith('.'):
        return True
    return False


def _read_text(path):
    with open(path, 'r', encoding='utf-8', errors='replace') as f:
        return f.read()


def _parse_frontmatter(text):
    fm = {}
    body = text
    if text.startswith('---'):
        m = re.match(r"^---\s*\n(.*?)\n---\s*\n?", text, re.S)
        if m:
            raw, body = m.group(1), text[m.end():]
            for line in raw.splitlines():
                if ':' not in line or line.lstrip().startswith('#'):
                    continue
                k, v = line.split(':', 1)
                k, v = k.strip(), v.strip()
                if v.startswith('[') and v.endswith(']'):
                    v = [x.strip().strip(chr(34)).strip(chr(39)) for x in v[1:-1].split(",") if x.strip()]
                else:
                    v = v.strip(chr(34)).strip(chr(39))
                fm[k] = v
    return fm, body


def _strip_md(s):
    s = re.sub(r"\[\[([^\]|]+)\|?([^\]]*)\]\]", lambda m: m.group(2) or m.group(1), s)
    s = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", s)
    s = re.sub(r"[*_`~]", "", s)
    return s.strip()


def _subseq(needle, hay):
    it = iter(hay)
    return all(ch in it for ch in needle)


def _sort_tree(children):
    children.sort(key=lambda c: (0 if c['type'] == 'folder' else 1, c['name'].lower()))
    for c in children:
        if c['type'] == 'folder':
            _sort_tree(c['children'])


class KBIndex:
    def __init__(self):
        self.lock = threading.Lock()
        self.files, self.by_name, self.wikilinks = {}, {}, {}
        self.graph = {'nodes': [], 'links': []}
        self.load()

    def _walk(self):
        out = []
        for root, _label in ROOTS:
            base = os.path.join(KB_ROOT, root)
            if not os.path.isdir(base):
                continue
            for dirpath, dirnames, filenames in os.walk(base):
                dirnames[:] = sorted(d for d in dirnames if d not in EXCLUDE_DIRS and not d.startswith('.'))
                for fn in sorted(filenames):
                    if not fn.lower().endswith('.md'):
                        continue
                    rel = os.path.relpath(os.path.join(dirpath, fn), KB_ROOT).replace(os.sep, '/')
                    if not _excluded(rel):
                        out.append(rel)
        return out

    def load(self):
        with self.lock:
            files, by_name, links = {}, {}, {}
            for rel in self._walk():
                full = os.path.join(KB_ROOT, rel)
                try:
                    text = _read_text(full)
                except OSError:
                    continue
                fm, body = _parse_frontmatter(text)
                stem = os.path.splitext(os.path.basename(rel))[0]
                m = re.search(r"^#\s+(.+)$", body, re.M)
                title = str(fm.get('title') or (m.group(1).strip() if m else stem))
                tags = fm.get('tags') or []
                if isinstance(tags, str):
                    tags = [t.strip() for t in tags.split(',') if t.strip()]
                heads = []
                for hm in re.finditer(r"^(#{1,6})\s+(.+?)\s*#*\s*$", body, re.M):
                    heads.append({'level': len(hm.group(1)), 'text': _strip_md(hm.group(2))})
                files[rel] = {'path': rel, 'title': title, 'stem': stem,
                              'category': str(fm.get('category') or rel.split('/')[0]),
                              'tags': [str(t) for t in tags], 'headings': heads,
                              'mtime': int(os.path.getmtime(full))}
                by_name.setdefault(stem.lower(), rel)
                links[rel] = re.findall(r"\[\[([^\]|#]+)", text)
            self.files, self.by_name, self.wikilinks = files, by_name, links
            self._build_graph()

    def resolve(self, target):
        t = unquote(target or '').split('|')[0].split('#')[0].strip().replace(chr(92), '/')
        if t.endswith('.md'):
            t = t[:-3]
        cand = t.lstrip('/')
        for prefix in ('', 'wiki/', 'raw/'):
            for suf in ('.md', ''):
                p = prefix + cand + suf
                if p in self.files:
                    return p
        base = cand.split('/')[-1].lower()
        if base in self.by_name:
            return self.by_name[base]
        nm = unicodedata.normalize('NFC', base)
        for k, v in self.by_name.items():
            if unicodedata.normalize('NFC', k) == nm:
                return v
        return None

    def _build_graph(self):
        colors = {'concept': '#7f6df2', 'project': '#4CAF50', 'summary': '#e0a458',
                  'note': '#4aa3df', 'entity': '#c678dd', 'guide': '#56b6c2',
                  'personal': '#d19a66', 'reference': '#98c379', 'unresolved': '#555',
                  'raw': '#888'}
        nodes, edges, seen, eseen = [], [], set(), set()
        for rel, rec in self.files.items():
            cat = rec['category'] if rec['category'] in colors else 'note'
            nodes.append({'id': rel, 'label': rec['title'], 'category': cat, 'path': rel,
                          'color': colors[cat], 'exists': True})
            seen.add(rel)
            for name in self.wikilinks.get(rel, []):
                tgt = self.resolve(name)
                if tgt is None:
                    tid = 'unresolved:' + name.strip()
                    if tid not in seen:
                        seen.add(tid)
                        nodes.append({'id': tid, 'label': name.strip(), 'category': 'unresolved',
                                      'path': '', 'color': colors['unresolved'], 'exists': False})
                    tgt = tid
                if (rel, tgt) not in eseen:
                    eseen.add((rel, tgt))
                    edges.append({'source': rel, 'target': tgt, 'type': 'wikilink', 'weight': 1})
        try:
            g = json.load(open(GRAPH_JSON, encoding='utf-8'))
            for n in g.get('nodes', []):
                nid = n.get('id')
                npath = n.get('path') or ''
                if nid and _excluded(npath or nid):
                    continue
                if nid and nid not in seen:
                    seen.add(nid)
                    cat = n.get('category') or 'note'
                    path = n.get('path') or ''
                    nodes.append({'id': nid, 'label': n.get('label') or nid, 'category': cat,
                                  'path': path, 'color': n.get('color') or colors.get(cat, '#888'),
                                  'exists': bool(path and os.path.exists(os.path.join(KB_ROOT, path)))})
            for e in (g.get('edges') or g.get('links') or []):
                s, t = e.get('source'), e.get('target')
                if not s or not t or s not in seen or t not in seen or (s, t) in eseen:
                    continue
                eseen.add((s, t))
                edges.append({'source': s, 'target': t, 'type': e.get('type', 'wikilink'),
                              'weight': e.get('weight', 1)})
        except (OSError, ValueError, TypeError):
            pass
        self.graph = {'nodes': nodes, 'links': edges}

    def backlinks(self, rel):
        out = []
        for src, names in self.wikilinks.items():
            if src == rel or _excluded(src):
                continue
            if any(self.resolve(n) == rel for n in names):
                out.append({'path': src, 'title': self.files.get(src, {}).get('title', src)})
        return sorted(out, key=lambda x: x['title'])

    def tree(self):
        root = {'name': '知识库', 'path': '', 'type': 'folder', 'children': []}
        for rel, rec in self.files.items():
            parts = rel.split('/')
            cur = root
            for i, part in enumerate(parts):
                if i == len(parts) - 1:
                    cur['children'].append({'name': rec['title'], 'stem': rec['stem'],
                                            'path': rel, 'type': 'file', 'tags': rec['tags']})
                else:
                    found = next((c for c in cur['children'] if c['type'] == 'folder' and c['name'] == part), None)
                    if found is None:
                        found = {'name': part, 'path': '/'.join(parts[:i + 1]), 'type': 'folder', 'children': []}
                        cur['children'].append(found)
                    cur = found
        _sort_tree(root['children'])
        return root

    def search(self, q, limit=40):
        q = (q or '').strip()
        if not q:
            return []
        ql = q.lower()
        hits = []
        for rel, rec in self.files.items():
            score, snippet = 0, ''
            title, stem = rec['title'].lower(), rec['stem'].lower()
            if ql == title or ql == stem:
                score += 100
            if title.startswith(ql) or stem.startswith(ql):
                score += 40
            elif ql in title:
                score += 25
            elif ql in stem:
                score += 20
            if ql in rel.lower():
                score += 10
            if any(ql in t.lower() for t in rec['tags']):
                score += 15
            try:
                text = _read_text(os.path.join(KB_ROOT, rel))
            except OSError:
                text = ''
            tl = text.lower()
            n = tl.count(ql)
            if n:
                score += min(n, 10) * 2
                i = tl.find(ql)
                snippet = text[max(0, i - 40): i + 80].replace(chr(10), ' ').strip()
            if rel.startswith('wiki/'):
                score = score * 1.8 + 10
            if score >= 20 and title != stem and ql in title:
                score += 12
            if score:
                hits.append({'path': rel, 'title': rec['title'], 'tags': rec['tags'],
                             'score': round(score, 1), 'snippet': snippet})
        if not hits and len(ql) > 1:
            for rel, rec in self.files.items():
                if _subseq(ql, rec['title'].lower()) or _subseq(ql, rel.lower()):
                    hits.append({'path': rel, 'title': rec['title'], 'tags': rec['tags'], 'score': 1, 'snippet': ''})
        hits.sort(key=lambda h: (-h['score'], h['title']))
        return hits[:limit]

    def render(self, rel):
        full = _safe_path(rel)
        if not full or not os.path.isfile(full) or not full.lower().endswith('.md'):
            return None
        rel_norm = os.path.relpath(full, KB_ROOT).replace(os.sep, '/')
        if _excluded(rel_norm):
            return None
        text = _read_text(full)
        fm, body = _parse_frontmatter(text)
        headings, seen = [], {}

        def annotate(m):
            txt = _strip_md(m.group(2))
            slug = _slugify(txt) or 'section'
            if slug in seen:
                seen[slug] += 1
                sid = '%s-%d' % (slug, seen[slug])
            else:
                seen[slug] = 0
                sid = slug
            headings.append({'level': len(m.group(1)), 'text': txt, 'id': sid})
            return m.group(1) + ' ' + m.group(2).strip() + ' {#' + sid + '}'

        body = re.sub(r'^(#{1,6})\s+(.+?)\s*#*\s*$', annotate, body, flags=re.M)
        body = re.sub(r"\[\[([^\]]+)\]\]", self._wikilink_html, body)
        html_body = _md().convert(body)
        html_body = re.sub(r'href="([^"]+)"', self._rewrite_href, html_body)
        rec = self.files.get(rel_norm, {})
        tags = fm.get('tags') or []
        if isinstance(tags, str):
            tags = [t.strip() for t in tags.split(',') if t.strip()]
        title = str(fm.get('title') or (headings[0]['text'] if headings else rec.get('title', rel_norm)))
        return {'path': rel_norm, 'title': title, 'tags': [str(t) for t in tags],
                'frontmatter': {k: v for k, v in fm.items() if isinstance(v, (str, list, int, float))},
                'outline': [h for h in headings if h['level'] <= 3],
                'headings': headings, 'html': html_body,
                'backlinks': self.backlinks(rel_norm), 'mtime': int(os.path.getmtime(full))}

    def _wikilink_html(self, m):
        parts = m.group(1).split('|', 1)
        target = parts[0].strip()
        label = parts[1].strip() if len(parts) > 1 else None
        if target.startswith('#'):
            anchor = _slugify(target.lstrip('#'))
            return '<a class="internal-link" href="#%s">%s</a>' % (quote(anchor), html.escape(label or target.lstrip('#')))
        resolved = self.resolve(target)
        disp = label or target.split('/')[-1].replace(chr(92), '/')
        if resolved:
            return '<a class="internal-link" href="#/f/%s" data-path="%s">%s</a>' % (
                quote(resolved, safe=''), html.escape(resolved), html.escape(disp))
        return '<span class="internal-link is-unresolved" title="未创建">%s</span>' % html.escape(disp)

    def _rewrite_href(self, m):
        href = m.group(1)
        if re.match(r'^([a-z]+:|#|mailto:)', href):
            return m.group(0)
        target = unquote(href).split('#')[0]
        resolved = self.resolve(target)
        if resolved:
            return 'href="#/f/%s" data-path="%s"' % (quote(resolved, safe=''), html.escape(resolved))
        return m.group(0)


_INDEX = None


def get_index():
    global _INDEX
    if _INDEX is None:
        _INDEX = KBIndex()
    return _INDEX


class Handler(BaseHTTPRequestHandler):
    server_version = 'KBLite/1.0'

    def log_message(self, fmt, *args):
        if not os.environ.get('KB_LITE_QUIET'):
            super().log_message(fmt, *args)

    def _send(self, code, body, ctype='application/json; charset=utf-8'):
        if isinstance(body, str):
            body = body.encode('utf-8')
        self.send_response(code)
        self.send_header('Content-Type', ctype)
        self.send_header('Content-Length', str(len(body)))
        self.send_header('Cache-Control', 'no-cache')
        self.send_header('X-Content-Type-Options', 'nosniff')
        self.end_headers()
        if self.command != 'HEAD':
            self.wfile.write(body)

    def _json(self, obj, code=200):
        self._send(code, json.dumps(obj, ensure_ascii=False))

    def do_HEAD(self):
        self.do_GET()

    def do_GET(self):
        u = urlparse(self.path)
        path, qs = u.path, parse_qs(u.query)
        try:
            if path.startswith('/api/'):
                return self._api(path, qs)
            if path.startswith('/static/'):
                return self._static('static/' + path[len('/static/'):])
            if path in ('/', '/index.html'):
                return self._static('index.html')
            if path in ('/style.css', '/app.js', '/graph.js', '/favicon.ico'):
                return self._static(path.lstrip('/'))
            if path == '/health':
                idx = get_index()
                return self._json({'ok': True, 'files': len(idx.files),
                                   'nodes': len(idx.graph['nodes']), 'links': len(idx.graph['links'])})
            full = _safe_path(path)
            if full and os.path.isfile(full) and full.lower().endswith('.md'):
                rec = get_index().render(os.path.relpath(full, KB_ROOT))
                if rec:
                    return self._json(rec)
            return self._send(404, 'Not Found', 'text/plain; charset=utf-8')
        except BrokenPipeError:
            pass
        except Exception as e:
            import traceback; traceback.print_exc()
            self._json({'error': str(e)}, 500)

    def _api(self, path, qs):
        idx = get_index()
        if path == '/api/tree':
            return self._json(idx.tree())
        if path == '/api/file':
            p = (qs.get('path') or [''])[0]
            rec = idx.render(p)
            return self._json(rec if rec else {'error': 'not found', 'path': p}, 200 if rec else 404)
        if path == '/api/search':
            q = (qs.get('q') or [''])[0]
            try:
                limit = int((qs.get('limit') or ['40'])[0])
            except ValueError:
                limit = 40
            return self._json({'query': q, 'results': idx.search(q, limit)})
        if path == '/api/graph':
            return self._json(idx.graph)
        if path == '/api/backlinks':
            p = (qs.get('path') or [''])[0]
            return self._json({'path': p, 'backlinks': idx.backlinks(p)})
        if path == '/api/reload':
            idx.load()
            return self._json({'ok': True, 'files': len(idx.files), 'nodes': len(idx.graph['nodes']),
                               'links': len(idx.graph['links'])})
        if path == '/api/stats':
            c = {}
            for n in idx.graph['nodes']:
                c[n['category']] = c.get(n['category'], 0) + 1
            return self._json({'files': len(idx.files), 'nodes': len(idx.graph['nodes']),
                               'links': len(idx.graph['links']), 'categories': c})
        return self._json({'error': 'unknown api'}, 404)

    def _static(self, rel):
        full = os.path.realpath(os.path.join(WEB_ROOT, unquote(rel)))
        if not full.startswith(os.path.realpath(WEB_ROOT)) or not os.path.isfile(full):
            return self._send(404, 'Not Found', 'text/plain; charset=utf-8')
        ctype = {'.html': 'text/html; charset=utf-8', '.css': 'text/css; charset=utf-8',
                 '.js': 'text/javascript; charset=utf-8',
                 '.json': 'application/json; charset=utf-8', '.svg': 'image/svg+xml',
                 '.ico': 'image/x-icon'}.get(os.path.splitext(full)[1].lower(), 'application/octet-stream')
        with open(full, 'rb') as f:
            data = f.read()
        return self._send(200, data, ctype)


def main():
    idx = get_index()
    print('KB Lite: %d md files, %d nodes, %d links' % (
          len(idx.files), len(idx.graph['nodes']), len(idx.graph['links'])), flush=True)
    srv = ThreadingHTTPServer((HOST, PORT), Handler)
    print('Serving on http://%s:%d/' % (HOST, PORT), flush=True)
    srv.serve_forever()


if __name__ == '__main__':
    main()
