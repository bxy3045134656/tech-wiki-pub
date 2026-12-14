# Python 踩坑经验

## f-string 花括号冲突

**问题：** 在 Python f-string 里写 JavaScript/CSS 代码，`{}` 被当成 f-string 变量，报 `SyntaxError: invalid syntax`。

**示例：**
```python
# ❌ 错误
html = f"""
<script>
    const x = {some_value};  // Python 以为这是 f-string 变量
</script>
"""

# ✅ 正确：CSS/JS 花括号要双写
html = f"""
<style>
    body {{ color: red; }}  /* 双花括号 = 字面量 {{ */
</style>
"""
```

**更好方案：** 用 `.replace()` 代替 f-string
```python
html = """<script>const x = PLACEHOLDER;</script>"""
html = html.replace('PLACEHOLDER', some_value)
```

**教训：** 生成含 `{}` 的代码（JS/CSS/JSON），用 `.replace()` 最安全。

---

## 路径大小写不敏感

**问题：** Windows 文件系统不区分大小写，但 `Path.exists()` 返回的路径大小写可能不一致。
- `[[Heartbeat]]` → 匹配到 `HEARTBEAT.md`
- 但 `HEARTBEAT.md` 的相对路径是 `HEARTBEAT.md`，不是 `Heartbeat.md`
- 导致图数据里源节点和目标节点 ID 不一致

**解决：** 用 `Path.resolve()` 标准化路径，再用 `relative_to()` 获取统一的相对路径。

```python
# 大小写不敏感查找
def find_file(link: str, file_index: dict) -> str:
    link_lower = link.lower()
    for lower_path, actual_path in file_index.items():
        if lower_path == link_lower:
            return str(actual_path.relative_to(workspace))
```

**教训：** Windows 下做路径匹配，**必须**做大小写不敏感处理。

---

## rglob 太慢

**问题：** 在 1657 个文件上递归 `rglob`，扫描时间过长甚至超时被 SIGKILL。

**原因：** `Path.rglob()` 每次调用都重新遍历整个目录树。

**解决：** 预先扫描一次，建立索引（字典），后续查找只查索引。
```python
# ✅ 一次扫描，建立索引
file_index = {}
for f in workspace.rglob('*.md'):
    file_index[f.name.lower()] = f

# 后续 O(1) 查找
target = file_index.get(target_name.lower())
```

**教训：** 大量文件时，先建索引再查找，不要重复 `rglob`。

---

_📅 2026-04-18 整理_
_🔗 相关：[[编程经验/index]]_
