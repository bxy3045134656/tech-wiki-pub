# QQ Bot 文件发送路径限制

## 🐛 问题
使用 `<qqmedia>路径</qqmedia>` 发送文件时，如果文件不在 QQ Bot 的 media 下载目录下，发送会失败。

**错误示例：**
```
<qqmedia>D:\openclaw\data\.openclaw\workspace\skills\ernie-image\tests\comfy_outputs\ernie__00003_.png</qqmedia>
```
→ 用户收不到文件/图片

## 🔍 原因
QQ Bot 的文件发送机制有限制，只从特定目录读取文件。

## ✅ 解决
**文件必须先复制到 QQ media 目录，再用绝对路径发送：**

```powershell
Copy-Item "原路径\文件.png" -Destination "C:\Users\XinYu\.openclaw\media\qqbot\downloads\" -Force
```

```
<qqmedia>C:\Users\XinYu\.openclaw\media\qqbot\downloads\文件.png</qqmedia>
```

**QQ Bot media 目录：**
```
C:\Users\XinYu\.openclaw\media\qqbot\downloads\
```

## 💡 教训
**所有通过 QQ Bot 发送的文件，必须先复制到 `C:\Users\XinYu\.openclaw\media\qqbot\downloads\` 目录！**

这个教训在 2026-04-15 就遇到过，2026-04-18 又忘了。建议写入脚本自动处理。

_📅 2026-04-18 记录_
