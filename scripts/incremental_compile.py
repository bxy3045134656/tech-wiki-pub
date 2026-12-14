#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
incremental_compile.py — SHA256 增量编译

功能:
  1. 计算 raw/notes/ 和 raw/reference/ 文件的 SHA256
  2. 只编译有变化的文件
  3. 未变化的文件跳过，节省 token

用法:
    python incremental_compile.py <wiki根目录>

输出:
    .compile_cache.json — 编译缓存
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


def get_scan_dirs(wiki_root: Path) -> list[Path]:
    """获取需要扫描的目录"""
    dirs = []
    for d in ['raw/notes', 'raw/reference']:
        p = wiki_root / d
        if p.exists():
            dirs.append(p)
    return dirs


def main():
    if len(sys.argv) < 2:
        print("用法: python incremental_compile.py <wiki根目录>")
        sys.exit(1)

    wiki_root = Path(sys.argv[1])
    if not wiki_root.exists():
        print(f"❌ 目录不存在: {wiki_root}")
        sys.exit(1)

    print(f"🔍 SHA256 增量编译扫描: {wiki_root}")

    cache_path = wiki_root / '.compile_cache.json'
    cache = load_cache(cache_path)
    new_cache = {'files': {}}

    scan_dirs = get_scan_dirs(wiki_root)
    all_files = []
    for d in scan_dirs:
        all_files.extend(d.rglob('*.md'))

    print(f"  找到 {len(all_files)} 个 .md 文件")

    changed = []
    unchanged = []

    for fp in all_files:
        try:
            rel = str(fp.relative_to(wiki_root)).replace('\\', '/')
        except ValueError:
            continue

        current_hash = compute_sha256(fp)
        cached_hash = cache.get('files', {}).get(rel, {}).get('hash', '')

        if current_hash == cached_hash:
            unchanged.append(rel)
            new_cache['files'][rel] = cache['files'][rel]
        else:
            changed.append(rel)
            new_cache['files'][rel] = {
                'hash': current_hash,
                'path': rel,
                'last_scan': datetime.now().isoformat(),
                'status': 'needs_compile' if not cached_hash else 'modified',
            }

    # 打印结果
    print(f"\n📊 扫描结果:")
    print(f"   总文件: {len(all_files)}")
    print(f"   未变化: {len(unchanged)} （跳过编译）")
    print(f"   新文件: {len([f for f in changed if new_cache['files'][f]['status'] == 'needs_compile'])}")
    print(f"   已修改: {len([f for f in changed if new_cache['files'][f]['status'] == 'modified'])}")

    if changed:
        print(f"\n📝 需要编译的文件:")
        for f in changed:
            status = new_cache['files'][f]['status']
            print(f"   [{status}] {f}")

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

    log_entry = f"""## [{now}] incremental_compile | SHA256 增量编译

- 总文件: {len(all_files)}
- 未变化: {len(unchanged)} （跳过）
- 新文件: {len([f for f in changed if new_cache['files'][f]['status'] == 'needs_compile'])}
- 已修改: {len([f for f in changed if new_cache['files'][f]['status'] == 'modified'])}

"""

    if log_file.exists():
        content = log_file.read_text(encoding='utf-8')
        if f'## [{now}]' not in content:
            log_file.write_text(content + log_entry, encoding='utf-8')
    else:
        log_file.write_text(f'# {today}\n\n' + log_entry, encoding='utf-8')
    print(f"📝 日志已更新")

    # 返回需要编译的文件列表（供外部调用）
    return changed


if __name__ == '__main__':
    main()
