#!/usr/bin/env python3
"""生成知识库的 L0/L1 摘要层（模仿 OpenViking 的上下文分层）。

L0 (.abstract.md)  每个目录一句话说明「这里放什么」
L1 (.overview.md)  每个目录下的文件清单，每篇一行摘要

设计原则：
- 摘要从文件自身的 H1 标题 + 首段提取，不调 LLM（省钱且可重复）
- 生成物以点号开头，不进索引
- 幂等：内容没变就不重写

用法:
    python3 scripts/kb_abstract.py
    python3 scripts/kb_abstract.py --check
"""
import os, re, sys
from pathlib import Path

KB_ROOT = Path(os.environ.get("KB_ROOT", "/home/xinyu/knowledge-base"))
SCAN_DIRS = ["wiki", "raw/notes", "raw/personal", "raw/brain-only",
             "raw/wechat-topics", "raw/wechat-refined"]

SKIP_DIR_NAMES = {".git", ".index", ".trash", "archives", "node_modules"}


def first_heading(text):
    for line in text.splitlines():
        s = line.strip()
        # 跳过：空行、frontmatter 分隔线、引用块、HTML 注释（旧库恢复时留下的 banner）
        if (not s or s.startswith("---") or s.startswith(">")
                or s.startswith("<!--")):
            continue
        if s.startswith("#"):
            return s.lstrip("#").strip()
        return s[:80]
    return ""


def first_paragraph(text):
    lines = text.splitlines()
    if lines and lines[0].strip() == "---":
        for i in range(1, len(lines)):
            if lines[i].strip() == "---":
                lines = lines[i + 1:]
                break
    buf, started = [], False
    for line in lines:
        s = line.strip()
        if s.startswith("#") or s.startswith("|") or s.startswith("```"):
            if started:
                break
            continue
        if not s:
            if started:
                break
            continue
        if s.startswith(">"):
            if started:
                break
            continue
        buf.append(s)
        started = True
    para = " ".join(buf)
    para = re.sub(r"\[\[([^\]|]+)(\|[^\]]+)?\]\]", r"\1", para)
    para = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", para)
    return para[:220]


def dir_summary(dirpath, files):
    titles = []
    for p in files[:12]:
        t = first_heading(p.read_text(encoding="utf-8", errors="replace"))
        if t:
            titles.append(t.strip("：: "))
    if not titles:
        return "空目录或无可读文件"
    head = "、".join(titles[:8])
    more = " 等 %d 篇" % len(files) if len(files) > 8 else ""
    return head + more


def process_dir(dirpath):
    files = sorted([p for p in dirpath.iterdir()
                    if p.is_file() and p.suffix == ".md" and not p.name.startswith(".")])
    if not files:
        return None
    rel = dirpath.relative_to(KB_ROOT)
    n = len(files)
    l0 = "%s｜%d 篇｜%s" % (rel, n, dir_summary(dirpath, files))
    lines = ["# %s 概览" % rel, "", "共 %d 篇。" % n, ""]
    for p in files:
        text = p.read_text(encoding="utf-8", errors="replace")
        title = first_heading(text) or p.stem
        para = first_paragraph(text)
        entry = "- **[%s](%s)** — %s" % (p.name, p.name, title)
        if para:
            entry += "：" + para
        lines.append(entry)
    l1 = "\n".join(lines) + "\n"
    return dirpath / ".abstract.md", l0 + "\n", dirpath / ".overview.md", l1


def main():
    check_only = "--check" in sys.argv
    written = 0
    for top in SCAN_DIRS:
        base = KB_ROOT / top
        if not base.exists():
            continue
        dirs = [base] + [d for d in base.rglob("*") if d.is_dir()]
        for dirpath in sorted(dirs):
            if any(part in SKIP_DIR_NAMES for part in dirpath.parts):
                continue
            res = process_dir(dirpath)
            if not res:
                continue
            l0p, l0, l1p, l1 = res
            if check_only:
                if not l0p.exists() or not l1p.exists():
                    print("缺:", l0p.parent.relative_to(KB_ROOT))
                continue
            old0 = l0p.read_text(encoding="utf-8") if l0p.exists() else None
            old1 = l1p.read_text(encoding="utf-8") if l1p.exists() else None
            if old0 != l0:
                l0p.write_text(l0, encoding="utf-8")
            if old1 != l1:
                l1p.write_text(l1, encoding="utf-8")
            written += 1
            print("OK", l0p.parent.relative_to(KB_ROOT))
    if not check_only:
        print("\n完成：处理 %d 个目录" % written)


if __name__ == "__main__":
    main()