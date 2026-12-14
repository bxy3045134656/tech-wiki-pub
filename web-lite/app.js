// KB Lite — Obsidian-like SPA. Vanilla ES module, no dependencies.
import { Graph } from './graph.js';

const $ = (s, r = document) => r.querySelector(s);
const $$ = (s, r = document) => Array.from(r.querySelectorAll(s));
const API = {
  tree: () => fetch('/api/tree').then(r => r.json()),
  file: p => fetch('/api/file?path=' + encodeURIComponent(p)).then(r => r.json()),
  search: (q, limit = 40) => fetch('/api/search?q=' + encodeURIComponent(q) + '&limit=' + limit).then(r => r.json()),
  graph: () => fetch('/api/graph').then(r => r.json()),
};

const state = {
  tree: null,
  current: null,      // {path, title, html, outline, backlinks, tags}
  openFolders: new Set(JSON.parse(localStorage.getItem('kb.openFolders') || '[]')),
  files: [],          // flat list for quick open
  modal: { mode: 'search', items: [], active: 0, token: 0 },
  graph: null,
  theme: localStorage.getItem('kb.theme') || 'dark',
};

/* ─────────── utils */
const escapeHTML = s => String(s).replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
const escapeReg = s => s.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
let toastTimer;
function toast(msg) {
  const t = $('#toast');
  t.textContent = msg;
  t.classList.add('show');
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => t.classList.remove('show'), 1600);
}
function saveFolders() {
  localStorage.setItem('kb.openFolders', JSON.stringify([...state.openFolders]));
}

/* ─────────── theme */
function applyTheme(t) {
  state.theme = t;
  document.documentElement.dataset.theme = t;
  try { localStorage.setItem('kb.theme', t); } catch {}
  const label = $('#theme-label');
  if (label) label.textContent = t === 'dark' ? '暗色模式' : '亮色模式';
  const icon = $('#theme-icon');
  if (icon) icon.innerHTML = t === 'dark'
    ? '<path d="M21 12.8A9 9 0 1 1 11.2 3a7 7 0 0 0 9.8 9.8z"/>'
    : '<circle cx="12" cy="12" r="4.5"/><path d="M12 2v2M12 20v2M2 12h2M20 12h2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M19.1 4.9l-1.4 1.4M6.3 17.7l-1.4 1.4"/>';
  if (state.graph) { try { state.graph.setTheme(t); } catch (e) { console.warn('graph theme', e); } }
}

/* ─────────── icons */
const ICONS = {
  folder: '<svg viewBox="0 0 24 24"><path d="M3 7.5A1.5 1.5 0 0 1 4.5 6H9l2 2.4h8.5A1.5 1.5 0 0 1 21 10v8a1.5 1.5 0 0 1-1.5 1.5h-15A1.5 1.5 0 0 1 3 18z"/></svg>',
  folderOpen: '<svg viewBox="0 0 24 24"><path d="M3 8V7.5A1.5 1.5 0 0 1 4.5 6H9l2 2.4h7.5A1.5 1.5 0 0 1 20 10v1.5"/><path d="M3 8h17.5a1 1 0 0 1 .95 1.3l-1.7 7A1.6 1.6 0 0 1 18.2 17.5H4a1 1 0 0 1-1-1z"/></svg>',
  file: '<svg viewBox="0 0 24 24"><path d="M13.5 3H7a1.5 1.5 0 0 0-1.5 1.5v15A1.5 1.5 0 0 0 7 21h10a1.5 1.5 0 0 0 1.5-1.5V8z"/><path d="M13.5 3v5H18"/></svg>',
  chev: '<svg viewBox="0 0 24 24" width="14" height="14" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><path d="m9 6 6 6-6 6"/></svg>',
  backlink: '<svg viewBox="0 0 24 24" width="12" height="12" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M9 14 4 9l5-5"/><path d="M4 9h10a6 6 0 0 1 0 12h-3"/></svg>',
};

/* ─────────── reset focus (re-render without losing keyboard focus context) */
function focusLost() {
  const a = document.activeElement;
  return a && (a.tagName === 'INPUT' || a.tagName === 'TEXTAREA') && $('#modal-backdrop').classList.contains('hidden') === false;
}

/* ─────────── tree */
async function loadTree() {
  const root = await API.tree();
  state.tree = root;
  state.files = [];
  (function walk(n) {
    (n.children || []).forEach(c => c.type === 'file' ? state.files.push(c) : walk(c));
  })(root);
  renderTree();
  $('#sidebar-stats').textContent = state.files.length + ' 篇笔记';
}

function renderTree() {
  const host = $('#file-tree');
  host.innerHTML = '';
  host.appendChild(buildLevel(state.tree.children));
  if (state.current) highlightActive(state.current.path);
}

function buildLevel(children) {
  const frag = document.createDocumentFragment();
  children.forEach(node => {
    if (node.type === 'folder') {
      const open = state.openFolders.has(node.path);
      const item = document.createElement('div');
      item.className = 'tree-item folder' + (open ? ' open' : '');
      item.dataset.path = node.path;
      const row = document.createElement('div');
      row.className = 'tree-row';
      row.innerHTML = '<span class="chev">' + ICONS.chev + '</span>' +
        '<span class="ico">' + (open ? ICONS.folderOpen : ICONS.folder) + '</span>' +
        '<span class="label">' + escapeHTML(node.name) + '</span>' +
        '<span class="badge">' + countFiles(node) + '</span>';
      row.addEventListener('click', () => toggleFolder(node.path, item, row));
      item.appendChild(row);
      const kids = document.createElement('div');
      kids.className = 'tree-children';
      kids.appendChild(buildLevel(node.children || []));
      item.appendChild(kids);
      frag.appendChild(item);
    } else {
      const item = document.createElement('div');
      item.className = 'tree-item file';
      item.dataset.path = node.path;
      const row = document.createElement('div');
      row.className = 'tree-row';
      row.title = node.path;
      row.innerHTML = '<span class="chev"></span><span class="ico">' + ICONS.file + '</span>' +
        '<span class="label">' + escapeHTML(node.name) + '</span>';
      row.addEventListener('click', () => navigate(node.path));
      item.appendChild(row);
      frag.appendChild(item);
    }
  });
  return frag;
}
function countFiles(node) {
  if (node.type === 'file') return 1;
  return (node.children || []).reduce((a, c) => a + countFiles(c), 0);
}
function toggleFolder(path, item, row) {
  const open = state.openFolders.has(path);
  if (open) state.openFolders.delete(path); else state.openFolders.add(path);
  item.classList.toggle('open', !open);
  row.querySelector('.ico').innerHTML = !open ? ICONS.folderOpen : ICONS.folder;
  saveFolders();
}

function highlightActive(path) {
  $$('#file-tree .tree-item.active').forEach(e => e.classList.remove('active'));
  const el = $('#file-tree .tree-item.file[data-path="' + CSS.escape(path) + '"]');
  if (el) {
    el.classList.add('active');
    const row = el.querySelector('.tree-row');
    if (row) row.scrollIntoView({ block: 'nearest' });
  }
}

/* ─────────── router */
function parseHash() {
  const h = location.hash || '';
  if (h.startsWith('#/f/')) return { view: 'file', path: decodeURIComponent(h.slice(4)) };
  if (h.startsWith('#/g')) return { view: 'graph', query: h.slice(3).replace(/^\?/, '') };
  return { view: 'home' };
}
function navigate(path) {
  const h = '#/f/' + encodeURIComponent(path);
  if (location.hash === h) openFile(path);
  else location.hash = h;
}

async function route() {
  const r = parseHash();
  if (r.view === 'graph') {
    showGraph();
    return;
  }
  hideGraph();
  if (r.view === 'home') {
    state.current = null;
    renderEmpty();
    renderOutline(); renderBacklinks(); renderMeta(); renderBreadcrumbs(null);
    highlightActive('');
    return;
  }
  await openFile(r.path);
}

async function openFile(path) {
  try {
    const data = await API.file(path);
    if (data.error) { toast('找不到：' + path); return; }
    state.current = data;
    renderDocument(data);
    renderOutline(); renderBacklinks(); renderMeta(); renderBreadcrumbs(data);
    highlightActive(data.path);
    autoExpandFor(data.path);
    document.title = data.title + ' · 知识库';
    $('#view-scroll').scrollTop = 0;
    updateProgress();
  } catch (e) {
    console.error(e);
    toast('加载失败');
  }
}

function autoExpandFor(path) {
  const parts = path.split('/');
  parts.pop();
  let changed = false;
  let acc = '';
  for (const p of parts) {
    acc = acc ? acc + '/' + p : p;
    if (!state.openFolders.has(acc)) { state.openFolders.add(acc); changed = true; }
  }
  if (changed) { saveFolders(); renderTree(); }
}

/* ─────────── document rendering */
function renderEmpty() {
  $('#document').innerHTML = `
    <div class="empty-state">
      <div class="empty-logo"><svg viewBox="0 0 24 24"><path fill="currentColor" d="M12 2 3 7v10l9 5 9-5V7z" opacity=".9"/></svg></div>
      <h1>开始探索</h1>
      <p>从左侧目录选择一篇笔记，或按 <kbd>Ctrl</kbd>+<kbd>K</kbd> 搜索。</p>
      <div class="empty-actions">
        <button class="cta" data-action="graph">打开关系图谱</button>
        <button class="cta ghost" data-action="search">搜索笔记</button>
      </div>
    </div>`;
  $$('#document [data-action]').forEach(b => b.addEventListener('click', () => {
    if (b.dataset.action === 'graph') openGraph(); else openModal('search');
  }));
}

function renderDocument(doc) {
  const wrap = document.createElement('div');
  wrap.className = 'markdown-preview-view';
  const meta = [];
  if (doc.tags && doc.tags.length) {
    meta.push(...doc.tags.map(t => '<span class="tag">#' + escapeHTML(t) + '</span>'));
  }
  if (doc.mtime) meta.push('<span class="date">修改于 ' + new Date(doc.mtime * 1000).toLocaleDateString('zh-CN') + '</span>');
  const metaHTML = meta.length ? '<div class="note-meta">' + meta.join('') + '</div>' : '';

  let html = doc.html || '';
  // If document lacks an H1, show the title as inline title (Obsidian behavior)
  if (!/<h1[\s>]/i.test(html)) {
    html = '<div class="inline-title">' + escapeHTML(doc.title) + '</div>' + metaHTML + html;
  } else {
    html = metaHTML + html;
  }
  wrap.innerHTML = html;
  enhance(wrap);
  $('#document').innerHTML = '';
  $('#document').appendChild(wrap);
}

/* post-process: code blocks, links, tasks, headings anchors */
function enhance(root) {
  $$('pre', root).forEach(pre => {
    const code = pre.querySelector('code');
    if (!code) return;
    const block = document.createElement('div');
    block.className = 'code-block';
    pre.parentNode.insertBefore(block, pre);
    block.appendChild(pre);
    let lang = '';
    const cls = code.className || '';
    const m = cls.match(/language-([\w+#-]+)/);
    if (m) lang = m[1];
    if (lang) {
      const lab = document.createElement('span');
      lab.className = 'code-lang';
      lab.textContent = lang;
      block.appendChild(lab);
      code.innerHTML = highlight(code.textContent, lang);
    }
    const btn = document.createElement('button');
    btn.className = 'code-copy';
    btn.textContent = '复制';
    btn.addEventListener('click', async () => {
      try {
        await navigator.clipboard.writeText(code.textContent);
        btn.textContent = '已复制';
        btn.classList.add('copied');
        setTimeout(() => { btn.textContent = '复制'; btn.classList.remove('copied'); }, 1400);
      } catch { btn.textContent = '失败'; setTimeout(() => btn.textContent = '复制', 1200); }
    });
    block.appendChild(btn);
  });

  // task list styling
  $$('li', root).forEach(li => {
    const t = li.textContent.trimStart();
    if (t.startsWith('[ ]') || t.startsWith('[x]') || t.startsWith('[X]')) li.classList.add('task-list-item');
  });

  // internal links
  $$('a.internal-link', root).forEach(a => {
    a.addEventListener('click', e => {
      const href = a.getAttribute('href') || '';
      if (href.startsWith('#/f/') || a.dataset.path) {
        e.preventDefault();
        navigate(decodeURIComponent(href.replace('#/f/', '')) || a.dataset.path);
      } else if (href.startsWith('#')) {
        e.preventDefault();
        scrollToHeading(decodeURIComponent(href.slice(1)));
      }
    });
  });

  // heading anchor click → copy link
  $$('h1[id],h2[id],h3[id],h4[id],h5[id],h6[id]', root).forEach(h => {
    h.style.cursor = 'pointer';
    h.addEventListener('click', () => {
      location.hash = '#/f/' + encodeURIComponent(state.current.path);
      setTimeout(() => scrollToHeading(h.id), 0);
      navigator.clipboard?.writeText(location.origin + location.pathname + location.search + '#/f/' + encodeURIComponent(state.current.path)).catch(() => {});
    });
  });
}

function scrollToHeading(id) {
  const el = document.getElementById(id) || $('#' + CSS.escape(id));
  if (!el) return;
  const scroller = $('#view-scroll');
  const top = el.getBoundingClientRect().top - scroller.getBoundingClientRect().top + scroller.scrollTop - 56;
  scroller.scrollTo({ top, behavior: 'smooth' });
  $$('#outline a').forEach(a => a.classList.toggle('active', a.dataset.id === id));
}

/* ─────────── syntax highlighting (lightweight, language-agnostic) */
const KEYWORDS = /\b(function|return|const|let|var|if|else|for|while|switch|case|break|continue|new|class|extends|import|from|export|default|async|await|try|catch|finally|throw|typeof|instanceof|in|of|this|super|yield|delete|void|null|undefined|true|false|def|elif|lambda|pass|raise|with|as|assert|global|nonlocal|yield|and|or|not|is|None|True|False|fn|pub|mut|impl|struct|enum|trait|use|mod|match|loop|unsafe|where|int|char|float|double|unsigned|signed|static|struct|typedef|sizeof|extern|volatile|register|auto|goto|do|include|define|ifdef|ifndef|endif|pragma|process|begin|end|module|always|assign|wire|reg|input|output|logic|parameter|localparam|timescale|generate|endgenerate|initial|event|public|private|protected|interface|package|enum|const|static|final|abstract|implements|throws|catch|finally|package|namespace|using|template|typename|class|virtual|override|try|except|finally|print|echo|SELECT|FROM|WHERE|INSERT|UPDATE|DELETE|JOIN|ON|GROUP|BY|ORDER|LIMIT|CREATE|TABLE|INDEX|PRIMARY|KEY|NOT|NULL|AND|OR|INTO|VALUES|SET|AS)\b/;
const TYPEK = /\b(string|String|number|boolean|any|void|never|object|symbol|bigint|uint8_t|uint16_t|uint32_t|uint64_t|int8_t|int16_t|int32_t|int64_t|size_t|bool|float|double|byte|word|dword|Array|Promise|List|Dict|Map|Set|Optional|Tuple)\b/;

function highlight(code, lang) {
  const l = (lang || '').toLowerCase();
  if (['mermaid', 'text', 'txt', 'plain', 'markdown', 'md', 'diff', 'log', 'output'].includes(l)) return escapeHTML(code);
  const tokens = [];
  const stash = (cls, txt) => {
    tokens.push('<span class="tok-' + cls + '">' + escapeHTML(txt) + '</span>');
    return '\u0000' + (tokens.length - 1) + '\u0000';
  };
  let src = code;
  const commentRe = /(#|\/\/)[^\n]*/g;
  const htmlCommentRe = /<!--[\s\S]*?-->/g;
  const strRe = /("(?:[^"\\\n]|\\.)*"|'(?:[^'\\\n]|\\.)*'|`(?:[^`\\]|\\.)*`)/g;
  const numRe = /\b(0x[0-9a-fA-F]+|\d+(?:\.\d+)?(?:[eE][+-]?\d+)?)\b/g;

  // stash strings first
  src = src.replace(htmlCommentRe, m => stash('com', m));
  src = src.replace(strRe, m => stash('str', m));
  src = src.replace(commentRe, m => stash('com', m));
  src = src.replace(numRe, m => stash('num', m));

  // escape remaining then restore token markers
  let out = escapeHTML(src);
  out = out.replace(/\b([A-Za-z_$][\w$]*)\b(?=\()/g, a => '<span class="tok-fn">' + a + '</span>');
  out = out.replace(KEYWORDS, a => '<span class="tok-kw">' + a + '</span>');
  out = out.replace(TYPEK, a => '<span class="tok-type">' + a + '</span>');
  out = out.replace(/\u0000(\d+)\u0000/g, (_, i) => tokens[+i]);
  return out;
}

/* ─────────── outline / backlinks / meta / breadcrumbs */
function renderOutline() {
  const host = $('#outline');
  if (!state.current || !state.current.outline || !state.current.outline.length) {
    host.innerHTML = '<div class="pane-empty">当前笔记无标题</div>';
    return;
  }
  host.innerHTML = state.current.outline.map(h =>
    '<a href="#" data-id="' + escapeHTML(h.id) + '" class="lvl-' + h.level + '" title="' + escapeHTML(h.text) + '">' + escapeHTML(h.text) + '</a>'
  ).join('');
  $$('#outline a').forEach(a => a.addEventListener('click', e => {
    e.preventDefault();
    scrollToHeading(a.dataset.id);
  }));
  updateOutlineActive();
}

function updateOutlineActive() {
  if (!state.current) return;
  const scroller = $('#view-scroll');
  const base = scroller.getBoundingClientRect().top + 80;
  let currentId = null;
  for (const h of state.current.outline) {
    const el = document.getElementById(h.id);
    if (el && el.getBoundingClientRect().top <= base) currentId = h.id;
  }
  if (!currentId && state.current.outline.length) currentId = state.current.outline[0].id;
  $$('#outline a').forEach(a => a.classList.toggle('active', a.dataset.id === currentId));
}

function renderBacklinks() {
  const host = $('#backlinks');
  const bl = (state.current && state.current.backlinks) || [];
  $('#backlinks-count').textContent = bl.length || '';
  if (!bl.length) { host.innerHTML = '<div class="pane-empty">没有反链</div>'; return; }
  host.innerHTML = bl.map(b =>
    '<a href="#/f/' + encodeURIComponent(b.path) + '" data-path="' + escapeHTML(b.path) + '" title="' + escapeHTML(b.path) + '">' +
    '<span class="bl-ico">' + ICONS.backlink + '</span><span>' + escapeHTML(b.title) + '</span></a>'
  ).join('');
  $$('#backlinks a').forEach(a => a.addEventListener('click', e => {
    e.preventDefault(); navigate(a.dataset.path);
  }));
}

function renderMeta() {
  const pane = $('#pane-meta');
  const fm = state.current && state.current.frontmatter;
  if (!fm || !Object.keys(fm).length) { pane.classList.add('hidden'); return; }
  pane.classList.remove('hidden');
  const skip = new Set(['tags']);
  const rows = Object.entries(fm).filter(([k]) => !skip.has(k)).slice(0, 8).map(([k, v]) =>
    '<div class="row"><span class="k">' + escapeHTML(k) + '</span><span class="v">' +
    escapeHTML(Array.isArray(v) ? v.join(', ') : v) + '</span></div>');
  $('#meta').innerHTML = rows.join('');
}

function renderBreadcrumbs(doc) {
  const host = $('#breadcrumbs');
  const exp = '<button id="sidebar-expand" class="icon-btn ' + ($('#sidebar').classList.contains('collapsed') ? '' : 'hidden') + '" title="展开侧边栏"><svg viewBox="0 0 24 24" class="svg-icon"><path d="M3 6h18M3 12h12M3 18h18"/></svg></button>';
  if (!doc) { host.innerHTML = exp + '<span class="crumb current">知识库</span>'; bindExpand(); return; }
  const parts = doc.path.split('/');
  const crumbs = ['<span class="crumb link" data-home="1">知识库</span>'];
  let acc = '';
  parts.forEach((p, i) => {
    acc = acc ? acc + '/' + p : p;
    if (i === parts.length - 1) crumbs.push('<span class="crumb current">' + escapeHTML(doc.title) + '</span>');
    else crumbs.push('<span class="crumb">' + escapeHTML(p) + '</span>');
  });
  host.innerHTML = exp + crumbs.join('<span class="sep">/</span>');
  bindExpand();
  const home = host.querySelector('[data-home]');
  if (home) home.addEventListener('click', () => { location.hash = ''; renderEmpty(); });
}
function bindExpand() {
  const b = $('#sidebar-expand');
  if (b) b.addEventListener('click', () => toggleSidebar(false));
}

/* ─────────── panels toggles */
function toggleSidebar(collapse) {
  const sb = $('#sidebar');
  const c = collapse === undefined ? !sb.classList.contains('collapsed') : collapse;
  sb.classList.toggle('collapsed', c);
  const b = $('#sidebar-expand');
  if (b) b.classList.toggle('hidden', !c);
  setTimeout(() => { if (state.graph) state.graph.resize(); }, 220);
}

/* ─────────── search modal */
function openModal(mode) {
  state.modal.mode = mode;
  const back = $('#modal-backdrop');
  back.classList.remove('hidden');
  const input = $('#modal-input');
  input.value = '';
  input.placeholder = mode === 'quick' ? '快速切换文件…' : '搜索笔记…';
  input.focus();
  state.modal.items = [];
  state.modal.active = 0;
  if (mode === 'quick') renderQuickList(''); else $('#modal-results').innerHTML = '<div class="modal-empty">输入关键词开始搜索</div>';
}
function closeModal() {
  $('#modal-backdrop').classList.add('hidden');
  state.modal.token++;
}
function highlightMark(text, q) {
  const esc = escapeHTML(text || '');
  if (!q) return esc;
  try {
    return esc.replace(new RegExp('(' + escapeReg(escapeHTML(q)) + ')', 'gi'), '<mark>$1</mark>');
  } catch { return esc; }
}
function renderQuickList(q) {
  const ql = q.toLowerCase();
  const list = state.files
    .filter(f => !ql || f.name.toLowerCase().includes(ql) || f.path.toLowerCase().includes(ql))
    .slice(0, 200);
  state.modal.items = list.map(f => ({ path: f.path, title: f.name, sub: f.path, snippet: '' }));
  state.modal.active = 0;
  drawResults(q);
}
async function runSearch(q) {
  if (!q.trim()) { $('#modal-results').innerHTML = '<div class="modal-empty">输入关键词开始搜索</div>'; state.modal.items = []; return; }
  const token = ++state.modal.token;
  const data = await API.search(q, 40);
  if (token !== state.modal.token) return;
  state.modal.items = (data.results || []).map(r => ({ path: r.path, title: r.title, sub: r.path, snippet: r.snippet }));
  state.modal.active = 0;
  drawResults(q);
}
function drawResults(q) {
  const host = $('#modal-results');
  if (!state.modal.items.length) {
    host.innerHTML = '<div class="modal-empty">没有找到匹配笔记</div>';
    return;
  }
  host.innerHTML = state.modal.items.map((it, i) =>
    '<div class="result' + (i === state.modal.active ? ' active' : '') + '" data-i="' + i + '">' +
    '<span class="r-ico">' + ICONS.file + '</span>' +
    '<div class="body"><div class="r-title">' + highlightMark(it.title, q) + '</div>' +
    '<div class="r-path">' + escapeHTML(it.sub) + '</div>' +
    (it.snippet ? '<div class="r-snippet">' + highlightMark(it.snippet, q) + '</div>' : '') +
    '</div></div>'
  ).join('');
  $$('#modal-results .result').forEach(el => {
    el.addEventListener('click', () => pickResult(+el.dataset.i));
    el.addEventListener('mousemove', () => {
      const i = +el.dataset.i;
      if (state.modal.active !== i) {
        state.modal.active = i;
        $$('#modal-results .result').forEach(x => x.classList.toggle('active', +x.dataset.i === i));
      }
    });
  });
  const act = $('#modal-results .result.active');
  if (act) act.scrollIntoView({ block: 'nearest' });
}
function pickResult(i) {
  const it = state.modal.items[i];
  if (!it) return;
  closeModal();
  navigate(it.path);
}
function moveActive(delta) {
  if (!state.modal.items.length) return;
  state.modal.active = (state.modal.active + delta + state.modal.items.length) % state.modal.items.length;
  const act = $('#modal-results .result.active');
  $$('#modal-results .result').forEach(x => x.classList.toggle('active', +x.dataset.i === state.modal.active));
  const na = $('#modal-results .result.active');
  if (na) na.scrollIntoView({ block: 'nearest' });
}

let searchDebounce;
function bindModal() {
  const input = $('#modal-input');
  input.addEventListener('input', () => {
    const v = input.value;
    if (state.modal.mode === 'quick') { renderQuickList(v); return; }
    clearTimeout(searchDebounce);
    searchDebounce = setTimeout(() => runSearch(v), 140);
  });
  input.addEventListener('keydown', e => {
    if (e.key === 'ArrowDown') { e.preventDefault(); moveActive(1); }
    else if (e.key === 'ArrowUp') { e.preventDefault(); moveActive(-1); }
    else if (e.key === 'Enter') { e.preventDefault(); pickResult(state.modal.active); }
    else if (e.key === 'Escape') { e.preventDefault(); closeModal(); }
    e.stopPropagation();
  });
  $('#modal-backdrop').addEventListener('mousedown', e => {
    if (e.target === e.currentTarget) closeModal();
  });
}

/* ─────────── graph */
function openGraph() {
  if (location.hash.startsWith('#/g')) showGraph(); else location.hash = '#/g';
}
function showGraph() {
  $('#view-scroll').classList.add('hidden');
  $('#graph-view').classList.remove('hidden');
  if (!state.graph) state.graph = new Graph($('#graph-canvas'), {
    onOpen: p => { location.hash = '#/f/' + encodeURIComponent(p); },
    tip: $('#graph-tip'), status: $('#graph-status'),
  });
  state.graph.setTheme(state.theme);
  state.graph.show();
  document.title = '关系图谱 · 知识库';
}
function hideGraph() {
  if ($('#graph-view').classList.contains('hidden')) return;
  $('#graph-view').classList.add('hidden');
  $('#view-scroll').classList.remove('hidden');
}
function bindGraphControls() {
  $$('[data-graph]').forEach(b => b.addEventListener('click', () => {
    const a = b.dataset.graph;
    if (a === 'close') { location.hash = ''; return; }
    if (!state.graph) return;
    if (a === 'restart') state.graph.restart();
    if (a === 'center') state.graph.center();
    if (a === 'zoom-in') state.graph.zoom(1.35);
    if (a === 'zoom-out') state.graph.zoom(1 / 1.35);
  }));
  $('#graph-filter').addEventListener('input', e => {
    if (state.graph) state.graph.filter(e.target.value);
  });
}

/* ─────────── progress bar + outline highlight */
function updateProgress() {
  const s = $('#view-scroll');
  const max = s.scrollHeight - s.clientHeight;
  const p = max > 0 ? Math.min(100, (s.scrollTop / max) * 100) : 0;
  $('#reading-bar').style.width = p + '%';
  updateOutlineActive();
}

/* ─────────── resizable panels */
function bindResizers() {
  const drag = (el, varName, min, max, invert) => {
    let startX, startW;
    el.addEventListener('mousedown', e => {
      e.preventDefault();
      el.classList.add('dragging');
      startX = e.clientX;
      const target = varName === '--sidebar-width' ? $('#sidebar') : $('#rightbar');
      startW = target.getBoundingClientRect().width;
      const move = ev => {
        let d = ev.clientX - startX;
        if (invert) d = -d;
        const w = Math.max(min, Math.min(max, startW + d));
        document.documentElement.style.setProperty(varName, w + 'px');
        if (state.graph) state.graph.resize();
      };
      const up = () => {
        el.classList.remove('dragging');
        window.removeEventListener('mousemove', move);
        window.removeEventListener('mouseup', up);
        document.body.style.userSelect = '';
      };
      document.body.style.userSelect = 'none';
      window.addEventListener('mousemove', move);
      window.addEventListener('mouseup', up);
    });
  };
  drag($('#sidebar-resizer'), '--sidebar-width', 180, 460, false);
  drag($('#right-resizer'), '--rightbar-width', 180, 460, true);
}

/* ─────────── keyboard */
function bindKeys() {
  document.addEventListener('keydown', e => {
    const mod = e.ctrlKey || e.metaKey;
    const inModal = !$('#modal-backdrop').classList.contains('hidden');
    if (e.key === 'Escape') {
      if (inModal) { closeModal(); return; }
      if (!$('#graph-view').classList.contains('hidden')) { location.hash = ''; return; }
      return;
    }
    if (mod && e.key.toLowerCase() === 'k') { e.preventDefault(); openModal('search'); return; }
    if (mod && e.key.toLowerCase() === 'p') { e.preventDefault(); openModal('quick'); return; }
    if (mod && e.key.toLowerCase() === 'g') { e.preventDefault(); openGraph(); return; }
    if (mod && e.shiftKey && e.key.toLowerCase() === 'l') { e.preventDefault(); toggleSidebar(); return; }
    if (mod && e.key.toLowerCase() === 'e') { e.preventDefault(); toggleRightbar(); return; }
    if (mod && e.key.toLowerCase() === 'd') { e.preventDefault(); applyTheme(state.theme === 'dark' ? 'light' : 'dark'); return; }
    if (e.key === '/' && !inModal && !/INPUT|TEXTAREA/.test(document.activeElement.tagName)) {
      e.preventDefault(); openModal('search');
    }
  });
}

function toggleRightbar() {
  const rb = $('#rightbar');
  rb.classList.toggle('collapsed');
  setTimeout(() => { if (state.graph) state.graph.resize(); }, 220);
}

/* ─────────── boot */
let booted = false;
async function boot() {
  if (booted) return;
  booted = true;
  applyTheme(state.theme);
  bindModal();
  bindKeys();
  bindResizers();
  bindGraphControls();

  $('#btn-search').addEventListener('click', () => openModal('search'));
  $('#btn-quick-open').addEventListener('click', () => openModal('quick'));
  $('#btn-graph').addEventListener('click', openGraph);
  $('#btn-theme').addEventListener('click', () => applyTheme(state.theme === 'dark' ? 'light' : 'dark'));
  $('#sidebar-toggle').addEventListener('click', () => toggleSidebar(true));
  $('#btn-right-toggle').addEventListener('click', toggleRightbar);
  $('#btn-new-chatless').addEventListener('click', async () => {
    const r = await fetch('/api/reload').then(x => x.json()).catch(() => null);
    if (r) toast('索引已刷新 · ' + r.files + ' 篇'); 
    await loadTree();
    if (state.current) openFile(state.current.path);
  });
  $('#btn-outline-toggle').addEventListener('click', () => {
    const nav = $('#outline');
    const collapsed = nav.classList.toggle('hidden');
    $('#btn-outline-toggle').textContent = collapsed ? '+' : '−';
  });
  $('#view-scroll').addEventListener('scroll', updateProgress, { passive: true });

  window.addEventListener('hashchange', route);
  await loadTree();
  await route();
}
document.addEventListener('DOMContentLoaded', boot);
