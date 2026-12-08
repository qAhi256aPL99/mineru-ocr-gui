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
- 显存预算默认 3072 MiB，限制 PyTorch 分配器占用；PDF 按单页窗口、小批量处理。Windows 的 llama.cpp 视觉模型使用 CPU 单并发，保留所选档位和上下文长度，不缩小输入分辨率或关闭识别功能。
- 检测到显存不足后，等待当前进程退出，再以相同档位和页码在新进程中用 CPU 重试一次；可停止重试。CPU 处理较慢且需要更多系统内存。
- 显存预算不是整个程序的严格显存上限：驱动、CUDA 上下文等仍有额外占用；其他程序也可能使用显存。
- 自选输出目录，Markdown 文件平铺输出。
- 保留标题、段落、表格和 OCR 文本，移除图片引用和图片块。
- 日志显示扫描总数、当前文件、成功数和失败数，并持久化到 `logs/mineru-gui.log`。日志记录识别参数、MinerU 输出、错误、退出状态和 CPU 重试；达到 5 MiB 后轮转为 `mineru-gui.log.1`。
- `mineru-gui.ini` 记忆输入、输出、页码、档位、模式和窗口位置。

## 运行资源与输出

`.venv-mineru`、`.cache`、`.mineru`、`.modelscope`、`logs`、用户配置和识别输出均不提交仓库。开发机可以用普通目录或目录联接提供这些资源；目录联接不是运行要求。GUI 优先使用 `.venv-mineru\Scripts\python.exe`，否则查找 `PATH` 中安装了 MinerU 的 `python.exe`，通过 `mineru_worker.py` 设置内存策略后调用 MinerU Kit。部署时须将此脚本放在程序同目录。

## 验证

```powershell
.\.venv-mineru\Scripts\python.exe -m py_compile ippserver\mineru_gui.py ippserver\gui_components.py mineru_gui.py mineru_worker.py
.\.venv-mineru\Scripts\python.exe -m unittest discover -s tests -v
```

功能调整后还应进行对应的离屏组件测试或真实 PDF 端到端识别。

可用 `python tests/verify_pdf.py "PDF路径" --tier advanced --pages 3` 验证真实 GUI 工作进程、结果过滤和加载；加 `--force-oom` 可将测试预算降至 1 MiB，验证同档位 CPU 重试。该脚本离屏运行，不覆盖用户设置，输出保存在忽略提交的 `mineru-output/low-memory-test/`。

当前仓库没有自动下载模型或内置测试 PDF。语法检查只验证 Python 文件可加载；OCR 功能交付前仍需用真实 PDF 完成一次端到端识别。

## 许可证

本项目代码采用 [MIT License](LICENSE)。MinerU、模型及其他依赖仍适用各自的许可证和使用条款。
