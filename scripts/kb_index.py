#!/usr/bin/env python3
"""知识库向量索引 —— bge-m3 embedding + SQLite 本地存储。

用法:
    python3 kb_index.py build        全量构建索引
    python3 kb_index.py update       增量更新（只处理变化的文件）
    python3 kb_index.py search "查询" [--top 10]
    python3 kb_index.py stats        查看索引状态

设计:
  - 分块: 按 markdown 标题切分，每块 <= 1200 字符，带 150 字符重叠
  - 存储: SQLite（向量存 BLOB float32），零外部依赖
  - 增量: 用文件 mtime+size 判断是否需要重算
"""

import argparse
import json
import os
import sqlite3
import struct
import sys
import time
import urllib.request
import urllib.parse
import ipaddress
from pathlib import Path

KB_ROOT = Path(os.environ.get("KB_ROOT", "/home/xinyu/knowledge-base"))
DB_PATH = Path(os.environ.get("KB_DB", KB_ROOT / ".index" / "vectors.db"))
OLLAMA = os.environ.get("OLLAMA_URL", "http://127.0.0.1:11434")
EMBED_MODEL = os.environ.get("EMBED_MODEL", "bge-m3")
CHUNK_SIZE = 1200
CHUNK_OVERLAP = 150
SCAN_DIRS = ["wiki", "raw/notes", "raw/personal", "raw/reference", "raw/brain-only", "raw/wechat-topics", "raw/wechat-refined", "raw/archive-refined-20261202", "raw/archive-refined-20261204"]
SKIP_PARTS = {".git", ".trash", ".obsidian", ".index", "archives",
              "Knowledge-OLD", ".compile_cache", "node_modules"}
# inbox 是外部导入的原料暂存区，不是知识库主体
INBOX_PREFIX = "raw/inbox/"
# 原始会话归档：主会话、碎片、合并碎片、嵌套 archive 一律不入向量索引。
# 即使日后有人误把 raw/chat-archive 加进 SCAN_DIRS，这里也硬性拦截。
EXCLUDE_PREFIXES = ("raw/chat-archive/",)


# --------------------------------------------------------------- embedding
def embed_batch(texts, timeout=300):
    """批量向量化，返回 list[list[float]]。Ollama 支持 input 传数组。"""
    if not texts:
        return []
    host = urllib.parse.urlsplit(OLLAMA).hostname
    try:
        local = host == "localhost" or ipaddress.ip_address(host).is_loopback
    except ValueError:
        local = False
    if not local:
        raise ValueError("OLLAMA_URL must use a loopback address; remote embedding is disabled")
    payload = json.dumps({"model": EMBED_MODEL, "input": texts}).encode("utf-8")
    # 2026-12-14: 后端从 ollama 换成 llama.cpp（bge-m3 FP16 跑在 AMD 核显）。
    # ollama 原生接口是 /api/embed，返回 {"embeddings": [...]}；
    # llama.cpp 只提供 OpenAI 兼容的 /v1/embeddings，返回 {"data": [{"embedding": [...], "index": n}]}。
    # 走 OpenAI 格式时按 index 排序，确保顺序与输入一一对应。
    use_openai = os.environ.get("EMBED_API", "openai") == "openai"
    if use_openai:
        endpoint = OLLAMA + "/v1/embeddings"
    else:
        endpoint = OLLAMA + "/api/embed"
    req = urllib.request.Request(
        endpoint,
        data=payload,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    if use_openai:
        items = sorted(data["data"], key=lambda d: d.get("index", 0))
        return [it["embedding"] for it in items]
    return data["embeddings"]


def embed_one(text):
    return embed_batch([text])[0]


# --------------------------------------------------------------- chunking
def split_markdown(text, max_chars=CHUNK_SIZE, overlap=CHUNK_OVERLAP):
    """按标题切分，超长再按段落切。返回 [(chunk_text, heading), ...]"""
    lines = text.splitlines()
    blocks, current, heading = [], [], ""

    for line in lines:
        if line.startswith("#"):
            if current and "".join(current).strip():
                blocks.append(("".join(current), heading))
            heading = line.lstrip("#").strip()
            current = [line + "\n"]
        else:
            current.append(line + "\n")
    if current and "".join(current).strip():
        blocks.append(("".join(current), heading))

    chunks = []
    for body, head in blocks:
        body = body.strip()
        if not body:
            continue
        if len(body) <= max_chars:
            chunks.append((body, head))
            continue
        # 逐段滑窗
        step = max_chars - overlap
        for start in range(0, len(body), step):
            piece = body[start:start + max_chars].strip()
            if len(piece) < 40:
                continue
            chunks.append((piece, head))
            if start + max_chars >= len(body):
                break
    return chunks


# --------------------------------------------------------------- storage
def open_db():
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(DB_PATH))
    conn.execute(
        """CREATE TABLE IF NOT EXISTS chunks (
            id       INTEGER PRIMARY KEY,
            path     TEXT NOT NULL,
            heading  TEXT,
            content  TEXT NOT NULL,
            dim      INTEGER NOT NULL,
            vec      BLOB NOT NULL
        )"""
    )
    conn.execute(
        """CREATE TABLE IF NOT EXISTS files (
            path     TEXT PRIMARY KEY,
            mtime    REAL NOT NULL,
            size     INTEGER NOT NULL,
            chunks   INTEGER NOT NULL,
            indexed  REAL NOT NULL
        )"""
    )
    conn.execute("CREATE INDEX IF NOT EXISTS idx_chunks_path ON chunks(path)")
    conn.commit()
    return conn


def pack(vec):
    return struct.pack("<%df" % len(vec), *vec)


def unpack(blob):
    n = len(blob) // 4
    return struct.unpack("<%df" % n, blob)


# --------------------------------------------------------------- scan
# 内容重复时，哪个目录优先级高（数字越小越优先）
PRIORITY = {"wiki": 0, "raw/notes": 1, "raw/personal": 1, "raw/projects": 1,
            "raw/reference": 1, "raw/inbox": 3, "raw": 2}


def _path_priority(rel):
    """返回 (优先级, -路径长度)。越小越优先。"""
    best = 9
    for prefix, rank in PRIORITY.items():
        if rel.startswith(prefix + "/") or rel == prefix:
            best = min(best, rank)
    return (best, -len(rel))


def scan_files():
    """返回 {相对路径: (绝对路径, mtime, size)}，同内容只保留一份。"""
    import hashlib

    found = {}
    for sub in SCAN_DIRS:
        base = KB_ROOT / sub
        if not base.exists():
            continue
        for p in base.rglob("*.md"):
            if any(part in SKIP_PARTS for part in p.parts):
                continue
            # 2026-12-14: 跳过 kb_abstract.py 生成的 L0/L1 摘要文件（.abstract.md / .overview.md），
            # 它们是为 Agent 导航用的派生数据，不该进向量索引污染检索结果。
            if p.name.startswith("."):
                continue
            if (p.relative_to(KB_ROOT).as_posix().startswith(EXCLUDE_PREFIXES)
                    or not p.resolve().is_relative_to(KB_ROOT.resolve())
                    or p.resolve().is_relative_to((KB_ROOT / "raw/chat-archive").resolve())):
                continue
            try:
                st = p.stat()
            except OSError:
                continue
            if st.st_size < 40:
                continue
            rel = str(p.relative_to(KB_ROOT))
            found[rel] = (p, st.st_mtime, st.st_size)
    return dedupe(found)


def dedupe(found):
    """按内容哈希去重，保留优先级最高的那份。"""
    import hashlib

    by_hash = {}
    unreadable = {}
    for rel, meta in found.items():
        try:
            digest = hashlib.md5(meta[0].read_bytes()).hexdigest()
        except OSError:
            unreadable[rel] = meta
            continue
        by_hash.setdefault(digest, []).append((rel, meta))

    kept = dict(unreadable)
    dropped = 0
    for digest, group in by_hash.items():
        if len(group) == 1:
            kept[group[0][0]] = group[0][1]
            continue
        group.sort(key=lambda x: _path_priority(x[0]))
        kept[group[0][0]] = group[0][1]
        dropped += len(group) - 1
    if dropped:
        print("  去重: 跳过 %d 个内容重复文件" % dropped)
    return kept


def index_file(conn, rel, abspath, mtime, size):
    try:
        text = abspath.read_text(encoding="utf-8", errors="ignore")
    except OSError as exc:
        print("  SKIP %s (%s)" % (rel, exc))
        return 0

    chunks = split_markdown(text)
    if not chunks:
        return 0

    conn.execute("DELETE FROM chunks WHERE path = ?", (rel,))
    batch_size = 16
    written = 0
    for i in range(0, len(chunks), batch_size):
        window = chunks[i:i + batch_size]
        bodies = [c[0] for c in window]
        try:
            vectors = embed_batch(bodies)
        except Exception as exc:
            print("  EMBED_FAIL %s: %s" % (rel, exc))
            raise RuntimeError("embedding failed; file update rolled back") from exc
        if len(vectors) != len(window):
            raise ValueError("embedding count mismatch")
        for (body, head), vec in zip(window, vectors):
            conn.execute(
                "INSERT INTO chunks (path, heading, content, dim, vec) VALUES (?,?,?,?,?)",
                (rel, head, body, len(vec), pack(vec)),
            )
            written += 1

    conn.execute(
        "INSERT OR REPLACE INTO files (path, mtime, size, chunks, indexed) VALUES (?,?,?,?,?)",
        (rel, mtime, size, written, time.time()),
    )
    return written


# --------------------------------------------------------------- commands
def cmd_build(args):
    conn = open_db()
    backup_path = DB_PATH.with_name(DB_PATH.name + ".before-build-" + str(time.time_ns()))
    with sqlite3.connect(str(backup_path)) as backup:
        conn.backup(backup)
    print("索引备份:", backup_path)
    conn.execute("DELETE FROM chunks")
    conn.execute("DELETE FROM files")
    conn.commit()
    files = scan_files()
    print("待索引文件: %d" % len(files))
    total = 0
    t0 = time.time()
    for i, (rel, (p, mtime, size)) in enumerate(sorted(files.items()), 1):
        n = index_file(conn, rel, p, mtime, size)
        total += n
        conn.commit()
        if i % 10 == 0 or i == len(files):
            print("  [%d/%d] %s (+%d chunks) 总 %d" % (i, len(files), rel, n, total))
    print("\n完成: %d 文件 / %d 分块 / %.1f 秒" % (len(files), total, time.time() - t0))


def cmd_update(args):
    conn = open_db()
    files = scan_files()
    known = {row[0]: (row[1], row[2]) for row in conn.execute("SELECT path, mtime, size FROM files")}
    changed = [
        (rel, meta) for rel, meta in files.items()
        if rel not in known or known[rel] != (meta[1], meta[2])
    ]
    removed = [p for p in known if p not in files]

    if removed:
        for p in removed:
            conn.execute("DELETE FROM chunks WHERE path = ?", (p,))
            conn.execute("DELETE FROM files WHERE path = ?", (p,))
        conn.commit()
        print("移除 %d 个已删除文件" % len(removed))

    if not changed:
        print("无变化，索引已是最新")
        return

    print("需要更新: %d 个文件" % len(changed))
    total = 0
    for i, (rel, (p, mtime, size)) in enumerate(sorted(changed), 1):
        n = index_file(conn, rel, p, mtime, size)
        total += n
        conn.commit()
        print("  [%d/%d] %s (+%d)" % (i, len(changed), rel, n))
    print("\n完成: 更新 %d 文件 / %d 分块" % (len(changed), total))


def cmd_search(args):
    conn = open_db()
    qv = embed_one(args.query)
    rows = conn.execute("SELECT path, heading, content, vec FROM chunks").fetchall()
    if not rows:
        print("索引为空，先跑 build")
        return

    import math
    qn = math.sqrt(sum(x * x for x in qv))
    scored = []
    for path, head, content, blob in rows:
        v = unpack(blob)
        if len(v) != len(qv):
            continue
        dot = sum(a * b for a, b in zip(qv, v))
        vn = math.sqrt(sum(x * x for x in v))
        if vn == 0:
            continue
        scored.append((dot / (qn * vn), path, head, content))

    # inbox 原料降权：同等相似度下，核心知识优先
    adjusted = []
    for score, path, head, content in scored:
        boost = -0.05 if path.startswith(INBOX_PREFIX) else 0.0
        adjusted.append((score + boost, score, path, head, content))
    adjusted.sort(reverse=True, key=lambda x: x[0])

    print("查询: %s\n" % args.query)
    for adj, score, path, head, content in adjusted[: args.top]:
        snippet = content.replace("\n", " ")[:160]
        print("%.4f  %s" % (score, path))
        if head:
            print("        # %s" % head)
        print("        %s..." % snippet)
        print()



def cmd_grep(args):
    """本地 SQLite 字面检索，不发送任何数据。"""
    conn = open_db()
    rows = conn.execute("SELECT path, heading, content FROM chunks WHERE instr(lower(content), lower(?)) > 0 LIMIT ?", (args.query, args.top)).fetchall()
    print("匹配分块数（最多显示）:", len(rows))
    for path, heading, content in rows:
        print(path, "#", heading or "")
        print(content.replace("\n", " ")[:160])

def cmd_stats(args):
    conn = open_db()
    nfiles = conn.execute("SELECT COUNT(*) FROM files").fetchone()[0]
    nchunks = conn.execute("SELECT COUNT(*) FROM chunks").fetchone()[0]
    dim = conn.execute("SELECT dim FROM chunks LIMIT 1").fetchone()
    size = DB_PATH.stat().st_size if DB_PATH.exists() else 0
    print("索引文件: %s" % DB_PATH)
    print("文件数  : %d" % nfiles)
    print("分块数  : %d" % nchunks)
    print("向量维度: %s" % (dim[0] if dim else "n/a"))
    print("模型    : %s" % EMBED_MODEL)
    print("DB 大小 : %.2f MB" % (size / 1024 ** 2))


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("build")
    sub.add_parser("update")
    sub.add_parser("stats")
    gp = sub.add_parser("grep")
    gp.add_argument("query")
    gp.add_argument("--top", type=int, default=8)
    sp = sub.add_parser("search")
    sp.add_argument("query")
    sp.add_argument("--top", type=int, default=8)
    args = ap.parse_args()

    if args.cmd == "build":
        cmd_build(args)
    elif args.cmd == "update":
        cmd_update(args)
    elif args.cmd == "grep":
        cmd_grep(args)
    elif args.cmd == "search":
        cmd_search(args)
    elif args.cmd == "stats":
        cmd_stats(args)


if __name__ == "__main__":
    main()
