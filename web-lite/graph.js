// KB Lite — full-screen force-directed graph (d3 v7, loaded locally)
const CAT_LABELS = {
  concept: '概念', project: '项目', summary: '摘要', note: '笔记', entity: '实体',
  guide: '指南', personal: '个人', reference: '参考', unresolved: '未解析', raw: '原文', chat: '对话', tag: '标签',
};
const THEME = {
  dark: { bg: '#1e1e1e', link: '#3a3a3a', linkHi: '#7f6df2', text: '#999', textHi: '#dcddde', labelBg: '#262626', grid: '#262626' },
  light: { bg: '#ffffff', link: '#d8d8de', linkHi: '#6b5ce7', text: '#666', textHi: '#222', labelBg: '#f2f3f5', grid: '#f4f4f6' },
};

export class Graph {
  constructor(host, opts = {}) {
    this.host = host;
    this.opts = opts;
    this.data = null;
    this.theme = 'dark';
    this.filterText = '';
    this.destroyed = false;
    this._build();
    window.addEventListener('resize', () => { if (!this.destroyed) this.resize(); });
  }

  _build() {
    if (typeof d3 === 'undefined') {
      this.host.innerHTML = '<div style="padding:40px;color:#999">d3 未加载（/static/d3.v7.min.js）</div>';
      return;
    }
    const host = this.host;
    this.width = host.clientWidth || window.innerWidth;
    this.height = host.clientHeight || window.innerHeight;
    this.svg = d3.select(host).append('svg')
      .attr('width', '100%').attr('height', '100%')
      .attr('viewBox', [0, 0, this.width, this.height])
      .style('background', THEME[this.theme].bg);
    this.root = this.svg.append('g');
    this.linkLayer = this.root.append('g').attr('class', 'links');
    this.nodeLayer = this.root.append('g').attr('class', 'nodes');
    this.labelLayer = this.root.append('g').attr('class', 'labels');
    this.zoomBehavior = d3.zoom().scaleExtent([0.08, 8]).on('zoom', ev => {
      this.root.attr('transform', ev.transform);
      this.k = ev.transform.k;
      this._updateLabelVisibility();
    });
    this.svg.call(this.zoomBehavior);
    this.k = 1;
  }

  async show() {
    if (!this.svg) return;
    this.resize();
    if (this.data) return;
    this.opts.status && (this.opts.status.textContent = '加载图谱…');
    try {
      this.data = await fetch('/api/graph').then(r => r.json());
    } catch (e) {
      this.opts.status && (this.opts.status.textContent = '图谱加载失败');
      return;
    }
    this._initData();
  }

  _initData() {
    const nodeById = new Map(this.data.nodes.map(n => [n.id, n]));
    const deg = new Map();
    const strong = (this.data.links || []).filter(l => {
      const s = typeof l.source === 'object' ? l.source.id : l.source;
      const t = typeof l.target === 'object' ? l.target.id : l.target;
      return nodeById.has(s) && nodeById.has(t) && !l.type?.includes('unresolved');
    }).map(l => ({
      source: typeof l.source === 'object' ? l.source.id : l.source,
      target: typeof l.target === 'object' ? l.target.id : l.target,
      type: l.type,
    }));
    strong.forEach(l => {
      deg.set(l.source, (deg.get(l.source) || 0) + 1);
      deg.set(l.target, (deg.get(l.target) || 0) + 1);
    });
    // Only render nodes participating in edges + all existing files (keeps it readable)
    const connected = new Set();
    strong.forEach(l => { connected.add(l.source); connected.add(l.target); });
    const extra = this.data.nodes.filter(n => n.exists && !n.id.startsWith('unresolved:'));
    const keep = new Set([...connected, ...extra.map(n => n.id)]);
    this.nodes = this.data.nodes.filter(n => keep.has(n.id)).map(n => ({
      ...n, degree: deg.get(n.id) || 0,
    }));
    this.links = strong;
    this._render();
    this._legend();
    const counts = {};
    this.nodes.forEach(n => { counts[n.category] = (counts[n.category] || 0) + 1; });
    this.opts.status && (this.opts.status.textContent =
      `${this.nodes.length} 个节点 · ${this.links.length} 条链接 · 拖拽移动，滚轮缩放，点击打开`);
  }

  _radius(n) {
    return 2.6 + Math.sqrt(n.degree) * 1.9 + (n.exists ? 1.4 : 0);
  }

  _render() {
    const self = this;
    const T = THEME[this.theme];

    this.link = this.linkLayer.selectAll('line').data(this.links).join('line')
      .attr('stroke', T.link).attr('stroke-opacity', 0.55).attr('stroke-width', 0.7);

    this.node = this.nodeLayer.selectAll('circle').data(this.nodes).join('circle')
      .attr('r', n => this._radius(n))
      .attr('fill', n => (n.exists ? n.color || '#888' : '#555'))
      .attr('stroke', n => (n.exists ? 'rgba(255,255,255,.10)' : 'none'))
      .attr('stroke-width', 1)
      .attr('opacity', n => (n.exists ? 1 : 0.55))
      .style('cursor', 'pointer')
      .call(d3.drag()
        .on('start', (ev, d) => { if (!ev.active) this.sim.alphaTarget(0.25).restart(); d.fx = d.x; d.fy = d.y; })
        .on('drag', (ev, d) => { d.fx = ev.x; d.fy = ev.y; })
        .on('end', (ev, d) => { if (!ev.active) this.sim.alphaTarget(0); d.fx = null; d.fy = null; }));

    this.node.on('mouseenter', (ev, d) => {
      this._highlight(d);
      const tip = this.opts.tip;
      if (tip) {
        tip.textContent = d.label + (d.category ? '  ·  ' + (CAT_LABELS[d.category] || d.category) : '');
        const r = this.host.getBoundingClientRect();
        tip.style.opacity = 1;
        tip.style.left = Math.min(r.width - 200, ev.clientX - r.left + 14) + 'px';
        tip.style.top = (ev.clientY - r.top + 12) + 'px';
      }
    }).on('mouseleave', () => {
      this._highlight(null);
      if (this.opts.tip) this.opts.tip.style.opacity = 0;
    }).on('click', (ev, d) => {
      ev.stopPropagation();
      if (d.exists && d.path) this.opts.onOpen && this.opts.onOpen(d.path);
      else if (this.opts.tip) {
        this.opts.tip.textContent = '未解析链接：' + d.label;
        this.opts.tip.style.opacity = 1;
        setTimeout(() => { if (this.opts.tip) this.opts.tip.style.opacity = 0; }, 1200);
      }
    });

    this.label = this.labelLayer.selectAll('text').data(this.nodes).join('text')
      .text(n => n.label.length > 22 ? n.label.slice(0, 21) + '…' : n.label)
      .attr('font-size', 8.5)
      .attr('fill', T.text)
      .attr('text-anchor', 'middle')
      .attr('dy', n => -this._radius(n) - 3)
      .style('display', n => (n.degree >= 5 || n.exists) ? null : 'none')
      .style('opacity', 0.9);

    this.sim = d3.forceSimulation(this.nodes)
      .force('link', d3.forceLink(this.links).id(d => d.id).distance(l => 45 + Math.random() * 30).strength(0.35))
      .force('charge', d3.forceManyBody().strength(d => -35 - Math.sqrt(d.degree) * 18).distanceMax(600))
      .force('center', d3.forceCenter(this.width / 2, this.height / 2))
      .force('collide', d3.forceCollide().radius(d => this._radius(d) + 3).iterations(1))
      .force('x', d3.forceX(this.width / 2).strength(0.02))
      .force('y', d3.forceY(this.height / 2).strength(0.02))
      .alphaDecay(0.035)
      .on('tick', () => this._tick());

    this.sim.on('end', () => this._updateLabelVisibility());
  }

  _tick() {
    const w = this.width, h = this.height;
    this.node
      .attr('cx', d => d.x = Math.max(-w, Math.min(w * 2, d.x)))
      .attr('cy', d => d.y = Math.max(-h, Math.min(h * 2, d.y)));
    this.label
      .attr('x', d => d.x).attr('y', d => d.y);
    this.link
      .attr('x1', d => d.source.x).attr('y1', d => d.source.y)
      .attr('x2', d => d.target.x).attr('y2', d => d.target.y);
  }

  _neighbors(d) {
    const set = new Set();
    if (!d) return set;
    this.links.forEach(l => {
      if (l.source.id === d.id) set.add(l.target.id);
      if (l.target.id === d.id) set.add(l.source.id);
    });
    return set;
  }

  _highlight(d) {
    const T = THEME[this.theme];
    const nb = this._neighbors(d);
    if (!d) {
      this.node.attr('opacity', n => (this._matchFilter(n) ? (n.exists ? 1 : 0.55) : 0.08));
      this.link.attr('stroke', T.link).attr('stroke-opacity', 0.55).attr('stroke-width', 0.7);
      this.label.attr('fill', T.text).style('opacity', n => this._matchFilter(n) ? 0.9 : 0.05);
      return;
    }
    this.node.attr('opacity', n => (n.id === d.id || nb.has(n.id)) ? 1 : 0.08);
    this.link
      .attr('stroke', l => (l.source.id === d.id || l.target.id === d.id) ? T.linkHi : T.link)
      .attr('stroke-opacity', l => (l.source.id === d.id || l.target.id === d.id) ? 0.95 : 0.05)
      .attr('stroke-width', l => (l.source.id === d.id || l.target.id === d.id) ? 1.6 : 0.7);
    this.label.attr('fill', n => (n.id === d.id || nb.has(n.id)) ? THEME[this.theme].textHi : THEME[this.theme].text)
      .style('opacity', n => (n.id === d.id || nb.has(n.id)) ? 1 : 0.05);
  }

  _matchFilter(n) {
    if (!this.filterText) return true;
    const f = this.filterText;
    return n.label.toLowerCase().includes(f) || (n.category || '').toLowerCase().includes(f) || (n.path || '').toLowerCase().includes(f);
  }

  filter(text) {
    this.filterText = (text || '').trim().toLowerCase();
    this.node.attr('opacity', n => this._matchFilter(n) ? (n.exists ? 1 : 0.55) : 0.07);
    this.label.style('opacity', n => this._matchFilter(n) ? 0.9 : 0.03);
  }

  _updateLabelVisibility() {
    if (!this.label) return;
    const k = this.zoomBehavior ? d3.zoomTransform(this.svg.node()).k : 1;
    this.label.style('display', n => ((n.degree >= 5 || n.exists) && (k > 0.55 || n.degree >= 12)) ? null : 'none');
  }

  _legend() {
    const host = document.querySelector('#graph-legend');
    if (!host) return;
    const counts = {};
    this.nodes.forEach(n => { counts[n.category] = (counts[n.category] || 0) + 1; });
    const colorOf = {};
    this.nodes.forEach(n => { colorOf[n.category] = n.color; });
    host.innerHTML = Object.entries(counts).sort((a, b) => b[1] - a[1])
      .map(([c, n]) => '<span><i style="background:' + (colorOf[c] || '#888') + '"></i>' +
        (CAT_LABELS[c] || c) + ' ' + n + '</span>').join('');
  }

  setTheme(t) {
    this.theme = t;
    const T = THEME[t] || THEME.dark;
    if (this.svg) {
      this.svg.style('background', T.bg);
      if (this.link) this.link.attr('stroke', T.link);
      if (this.label) this.label.attr('fill', T.text);
    }
  }

  restart() {
    if (!this.sim) return;
    this.nodes.forEach(n => { n.fx = null; n.fy = null; });
    this.sim.alpha(1).restart();
  }

  center() {
    if (!this.svg) return;
    this.svg.transition().duration(400).call(this.zoomBehavior.transform, d3.zoomIdentity
      .translate(this.width / 2, this.height / 2).scale(0.9)
      .translate(-this.width / 2, -this.height / 2));
  }

  zoom(factor) {
    if (!this.svg) return;
    this.svg.transition().duration(220).call(this.zoomBehavior.scaleBy, factor);
  }

  resize() {
    if (!this.svg) return;
    const w = this.host.clientWidth || window.innerWidth;
    const h = this.host.clientHeight || window.innerHeight;
    if (w === this.width && h === this.height) return;
    this.width = w; this.height = h;
    this.svg.attr('viewBox', [0, 0, w, h]);
    if (this.sim) {
      this.sim.force('center', d3.forceCenter(w / 2, h / 2));
      this.sim.force('x', d3.forceX(w / 2).strength(0.02));
      this.sim.force('y', d3.forceY(h / 2).strength(0.02));
      this.sim.alpha(0.25).restart();
    }
  }
}
