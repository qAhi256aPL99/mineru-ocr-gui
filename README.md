# MinerU OCR / Structure Recognition

独立的 PDF 布局分析、OCR、结构化 Markdown 和 RAG 批处理项目。

## 环境

- Windows 10/11，Python 3.11。
- 已验证版本：MinerU 4.0.8、PySide6 6.11.2。
- 首次识别需要下载 MinerU 模型，因此需要网络和足够的磁盘空间。
- NVIDIA GPU 可提高速度；没有 CUDA 时可以使用 CPU，但速度会明显降低。

在仓库根目录创建独立环境：

```powershell
python -m venv .venv-mineru
.\.venv-mineru\Scripts\python.exe -m pip install -r .\requirements.txt
```

MinerU/PyTorch 的 GPU 安装方式受显卡、驱动和 CUDA 版本影响。上述命令提供通用环境；如需指定 CUDA 版 PyTorch，请按 PyTorch 官方与 MinerU 4.0.8 的兼容说明安装后，再执行依赖安装。

## 启动

```powershell
.\.venv-mineru\Scripts\pythonw.exe .\mineru_gui.py
```

也可双击 `start_mineru_gui.bat`。脚本按自身位置启动，不依赖固定用户名或仓库绝对路径；它优先使用 `.venv-mineru`，否则使用 `PATH` 中的 `pythonw.exe`。本项目不会启动 RAW TCP/IP Listener。

## 功能

- 单 PDF 识别和目录递归批处理。
- 递归扫描在独立线程运行，避免阻塞 GUI。
- 顺序识别，降低显存峰值；默认档位为 `flash`。
- 自选输出目录，Markdown 文件平铺输出。
- 保留标题、段落、表格和 OCR 文本，移除图片引用和图片块。
- 日志显示扫描总数、当前文件、成功数和失败数。
- `mineru-gui.ini` 记忆输入、输出、页码、档位、模式和窗口位置。

## 运行资源与输出

`.venv-mineru`、`.cache`、`.mineru`、`.modelscope`、用户配置和识别输出均不提交仓库。开发机可以用普通目录或目录联接提供这些资源；目录联接不是运行要求。GUI 优先调用 `.venv-mineru\Scripts\mineru-kit.exe`，否则查找 `PATH` 中的 `mineru-kit.exe`。

## 验证

```powershell
.\.venv-mineru\Scripts\python.exe -m py_compile ippserver\mineru_gui.py ippserver\gui_components.py mineru_gui.py
```

功能调整后还应进行对应的离屏组件测试或真实 PDF 端到端识别。

当前仓库没有自动下载模型或内置测试 PDF。语法检查只验证 Python 文件可加载；OCR 功能交付前仍需用真实 PDF 完成一次端到端识别。
