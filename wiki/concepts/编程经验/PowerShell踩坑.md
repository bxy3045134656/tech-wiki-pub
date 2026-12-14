# PowerShell 踩坑经验

## 中文编码乱码

**问题：** PowerShell 执行 API 请求时中文乱码，输出变成 `Ҫǡ` 这种字符。

**原因：** PowerShell 默认使用系统编码（GBK），但脚本/文件是 UTF-8。

**解决：**
```powershell
# 脚本文件保存为 UTF-8 with BOM
# 文件读取
Get-Content "file.md" -Encoding UTF8
# 文件写入
Set-Content "file.md" "内容" -Encoding UTF8NoBOM
# API 请求
Content-Type: application/json; charset=utf-8
# 控制台输出
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
```

**教训：** PowerShell 操作 UTF-8 文件，必须显式指定 `-Encoding` 参数。

---

## `&&` 不支持

**问题：** `cd "dir" && python script.py` 报语法错误。

**原因：** PowerShell 不支持 `&&` 操作符（Bash 语法），PowerShell 7+ 才支持。

**解决：**
```powershell
# 方法 1：分号
cd "D:\path" ; python script.py

# 方法 2：分开执行
cd "D:\path"
python script.py

# 方法 3：PowerShell 7+ 可用 &&
```

**教训：** Windows PowerShell（5.1）用分号 `;` 连接命令，不用 `&&`。

---

## curl 是 Invoke-WebRequest 别名

**问题：** `curl -s http://url` 报参数错误。

**原因：** PowerShell 的 `curl` 是 `Invoke-WebRequest` 的别名，不是 Linux 的 curl。

**解决：**
```powershell
# PowerShell 方式
Invoke-WebRequest -Uri "http://url" -UseBasicParsing

# 或用真正的 curl（如果安装了）
curl.exe -s http://url
```

**教训：** Windows 下 `curl` ≠ Linux 的 `curl`，注意区分。

---

## 哈希表语法

**问题：** `@{}` 和 `@()` 混淆。

**解决：**
- `@{}` — 哈希表（字典），键值对
- `@()` — 数组
- `@()` 可以为空数组，`@{}` 可以为空哈希表

---

_📅 2026-04-18 整理_
_🔗 相关：[[编程经验/index]]、[[tech-wiki 架构]]_
