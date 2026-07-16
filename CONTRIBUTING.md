# 参与贡献

感谢你参与 ClearNest。请先通过 Issue 描述错误或功能建议；提交 Pull Request 前，请运行：

```powershell
python -m unittest discover -s tests -v
```

涉及删除逻辑的改动必须保持以下原则：限定清理目录、不跟随符号链接、清理前明确确认，并为新规则补充测试。
