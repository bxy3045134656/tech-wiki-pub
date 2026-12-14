#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
extract_pdf.py — PDF 自动提取文本

功能:
  1. 扫描 raw/reference/ 和 raw/papers/ 中的 PDF 文件
  2. 使用 pdfplumber 提取文本
  3. 生成 Markdown 文件到 raw/notes/ 供编译
  4. 已提取的 PDF 跳过（SHA256 增量）

用法:
    python extract_pdf.py <wiki根目录>

输出:
    raw/notes/ 下的 Markdown 文件
    .pdf_extract_cache.json — 提取缓存
    log/YYYYMMDD.md — 操作日志
"""

import os
import sys
import json
import io
import hashlib
from pathlib import Path
from datetime import datetime

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8', errors='replace')
sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding='utf-8', errors='replace')

try:
    import pdfplumber
except ImportError:
    print("❌ 需要安装 pdfplumber: pip install pdfplumber")
    sys.exit(1)


def compute_sha256(filepath: Path) -> str:
    h = hashlib.sha256()
    try:
        with open(filepath, 'rb') as f:
            for chunk in iter(lambda: f.read(8192), b''):
                h.update(chunk)
        return h.hexdigest()
    except Exception:
        return ''


def load_cache(cache_path: Path) -> dict:
    if cache_path.exists():
        try:
            with open(cache_path, 'r', encoding='utf-8') as f:
                return json.load(f)
        except Exception:
            pass
    return {'files': {}}


def should_extract_pdf(pdf_name: str) -> bool:
    """判断 PDF 是否值得提取为 Markdown"""
    name_lower = pdf_name.lower()
    
    # ✅ 值得提取的关键词（教程/指南/笔记/开发）
    extract_keywords = [
        "教程", "指南", "笔记", "开发", "设计", "优化",
        "入门", "课程", "移植", "架构", "分析", "研究"
    ]
    for kw in extract_keywords:
        if kw in name_lower:
            return True
            
    # ❌ 不值得提取的关键词（纯参数/说明书/原理图）
    skip_keywords = [
        "说明书", "规格书", "原理图", "尺寸图", "引脚",
        "datasheet", "schematic", "outline", "pinout"
    ]
    for kw in skip_keywords:
        if kw in name_lower:
            return False
            
    # 默认策略：保守，不提取（除非明确匹配到提取关键词）
    return False


def extract_pdf_text(pdf_path: Path) -> tuple[str, int]:
    """提取 PDF 文本，返回 (文本内容, 页数)"""
    try:
        with pdfplumber.open(pdf_path) as pdf:
            pages_text = []
            for i, page in enumerate(pdf.pages):
                text = page.extract_text()
                if text:
                    pages_text.append(f'# Page {i+1}')
                    pages_text.append(text)
                    pages_text.append('')
            return '\n'.join(pages_text), len(pdf.pages)
    except Exception as e:
        print(f"  ⚠️ 提取失败: {e}")
        return '', 0


def main():
    if len(sys.argv) < 2:
        print("用法: python extract_pdf.py <wiki根目录>")
        sys.exit(1)

    wiki_root = Path(sys.argv[1])
    if not wiki_root.exists():
        print(f"❌ 目录不存在: {wiki_root}")
        sys.exit(1)

    print(f"📄 PDF 自动提取: {wiki_root}")

    # 缓存
    cache_path = wiki_root / '.pdf_extract_cache.json'
    cache = load_cache(cache_path)
    new_cache = {'files': {}}

    # 扫描 PDF
    pdf_files = []
    for d in ['raw/reference', 'raw/papers', 'raw/notes']:
        p = wiki_root / d
        if p.exists():
            pdf_files.extend(p.rglob('*.pdf'))

    print(f"  找到 {len(pdf_files)} 个 PDF 文件")

    extracted = []
    skipped = []

    for pdf in pdf_files:
        try:
            rel = str(pdf.relative_to(wiki_root)).replace('\\', '/')
        except ValueError:
            continue

        current_hash = compute_sha256(pdf)
        cached_hash = cache.get('files', {}).get(rel, {}).get('hash', '')

        if current_hash == cached_hash:
            skipped.append(rel)
            new_cache['files'][rel] = cache['files'][rel]
            continue

        # 判断是否值得提取
        if not should_extract_pdf(pdf.name):
            print(f"  ⏭️ 跳过（参数/说明书）: {pdf.name}")
            new_cache['files'][rel] = {
                'hash': current_hash,
                'status': 'skipped',
                'last_extract': datetime.now().isoformat(),
            }
            continue

        # 提取文本
        print(f"  📖 提取: {pdf.name}")
        text, page_count = extract_pdf_text(pdf)

        if not text:
            print(f"  ⚠️ 跳过（无法提取文本）")
            new_cache['files'][rel] = {
                'hash': current_hash,
                'status': 'failed',
                'last_extract': datetime.now().isoformat(),
            }
            continue

        # 生成 Markdown
        md_name = pdf.stem + '.md'
        md_path = wiki_root / 'raw' / 'notes' / md_name

        header = f"""# {pdf.stem}

> 📄 来源: `{rel}`
> 📅 提取日期: {datetime.now().strftime('%Y-%m-%d')}
> 📊 页数: {page_count}

---

"""
        md_path.write_text(header + text, encoding='utf-8')
        extracted.append(rel)
        new_cache['files'][rel] = {
            'hash': current_hash,
            'status': 'extracted',
            'output': str(md_path.relative_to(wiki_root)).replace('\\', '/'),
            'pages': page_count,
            'last_extract': datetime.now().isoformat(),
        }
        print(f"  ✅ 提取成功 → {md_path.name}")

    # 打印结果
    print(f"\n📊 提取结果:")
    print(f"   总 PDF: {len(pdf_files)}")
    print(f"   已提取: {len(extracted)}")
    print(f"   已跳过: {len(skipped)} （未变化）")

    # 保存缓存
    with open(cache_path, 'w', encoding='utf-8') as f:
        json.dump(new_cache, f, ensure_ascii=False, indent=2)
    print(f"\n💾 缓存已保存: {cache_path}")

    # 追加日志
    log_dir = wiki_root / 'log'
    log_dir.mkdir(parents=True, exist_ok=True)
    today = datetime.now().strftime('%Y-%m-%d')
    now = datetime.now().strftime('%H:%M')
    log_file = log_dir / f'{today}.md'

    log_entry = f"""## [{now}] extract_pdf | PDF 自动提取

- 总 PDF: {len(pdf_files)}
- 已提取: {len(extracted)}
- 已跳过: {len(skipped)}

"""
    if extracted:
        log_entry += "**新提取的文件:**\n"
        for f in extracted:
            log_entry += f"- {f}\n"
        log_entry += "\n"

    if log_file.exists():
        content = log_file.read_text(encoding='utf-8')
        if f'## [{now}]' not in content:
            log_file.write_text(content + log_entry, encoding='utf-8')
    else:
        log_file.write_text(f'# {today}\n\n' + log_entry, encoding='utf-8')
    print(f"📝 日志已更新")


if __name__ == '__main__':
    main()
