# MinerU OCR / Structure Recognition

独立的 PDF 布局分析、OCR、结构化 Markdown 和 RAG 批处理项目。

## 启动

```powershell
C:\Users\DuHeng\miniconda3\pythonw.exe .\mineru_gui.py
```

也可运行 `start_mineru_gui.bat`。本项目不会启动 RAW TCP/IP Listener。

## 功能

- 单 PDF 识别和目录递归批处理。
- 递归扫描在独立线程运行，避免阻塞 GUI。
- 顺序识别，降低显存峰值；默认档位为 `flash`。
- 自选输出目录，Markdown 文件平铺输出。
- 保留标题、段落、表格和 OCR 文本，移除图片引用和图片块。
- 日志显示扫描总数、当前文件、成功数和失败数。
- `mineru-gui.ini` 记忆输入、输出、页码、档位、模式和窗口位置。

## 本地运行资源

开发机通过未纳入 Git 的目录联接复用 `.venv-mineru`、`.cache`、`.mineru` 和 `.modelscope`。这些运行时、模型和缓存不提交仓库。

## 验证

```powershell
C:\Users\DuHeng\miniconda3\python.exe -m py_compile ippserver\mineru_gui.py mineru_gui.py
```

功能调整后还应进行对应的离屏组件测试或真实 PDF 端到端识别。
