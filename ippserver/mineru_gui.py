"""Standalone PySide6 launcher for MinerU structure recognition."""

import re
import os
import sys
import shutil
from datetime import datetime
from pathlib import Path

from PySide6 import QtCore, QtGui, QtWidgets

from .gui_components import PathPicker


class DirectoryScanner(QtCore.QObject):
    finished = QtCore.Signal(list)

    def __init__(self, directory):
        super().__init__()
        self.directory = directory

    @QtCore.Slot()
    def run(self):
        files = []
        for root, _, names in os.walk(self.directory):
            if QtCore.QThread.currentThread().isInterruptionRequested():
                self.finished.emit([])
                return
            files.extend(
                Path(root) / name for name in names if Path(name).suffix.lower() == ".pdf"
            )
        self.finished.emit(sorted(files, key=lambda path: str(path).casefold()))


class Window(QtWidgets.QWidget):
    LOG_MAX_BYTES = 5 * 1024 * 1024

    def __init__(self):
        super().__init__()
        # In a compiled one-file build resources live beside the EXE.
        self.project_root = (
            Path(sys.executable).resolve().parent
            if getattr(sys, "frozen", False) or "__compiled__" in globals()
            else Path(__file__).resolve().parent.parent
        )
        self.process = None
        self.output_path = None
        self.output_directory = None
        self.batch_queue = []
        self.batch_total = 0
        self.batch_done = 0
        self.batch_failed = 0
        self.batch_cancelled = False
        self.current_input = None
        self.current_output_stem = None
        self.scan_thread = None
        self.scanner = None
        self.settings = QtCore.QSettings(
            str(self.project_root / "mineru-gui.ini"), QtCore.QSettings.IniFormat
        )
        self.log_path = self.project_root / "logs" / "mineru-gui.log"
        self.last_log_line = ""
        self.memory_error = False
        self.memory_log_tail = ""
        self.cpu_retry = False
        self.setWindowTitle("MinerU 结构识别")
        self.resize(860, 620)

        form = QtWidgets.QFormLayout()
        self.input = PathPicker(file_filter="PDF files (*.pdf);;All files (*)")
        self.input.edit.textChanged.connect(self.update_output_name)
        self.batch_mode = QtWidgets.QCheckBox("批处理目录")
        self.batch_mode.toggled.connect(self.toggle_batch_mode)
        self.batch_input = PathPicker(directory=True)
        self.batch_input.setVisible(False)
        self.output_directory_picker = PathPicker(
            str(self.project_root / "mineru-output"), directory=True
        )
        self.output_name = QtWidgets.QLineEdit()
        self.output_name.setPlaceholderText("默认使用 PDF 文件名")
        self.pages = QtWidgets.QLineEdit("all")
        self.pages.setPlaceholderText("例如 all、1-5,8")
        self.tier = QtWidgets.QComboBox()
        self.tier.addItems(["flash", "basic", "standard", "advanced"])
        self.tier.setCurrentText("flash")
        self.memory_budget = QtWidgets.QSpinBox()
        self.memory_budget.setRange(256, 65536)
        self.memory_budget.setSingleStep(256)
        self.memory_budget.setValue(3072)
        self.memory_budget.setSuffix(" MiB")
        self.memory_budget.setToolTip("PyTorch 显存预算；视觉模型使用 CPU。显存不足时以同一档位用 CPU 重试，速度会降低。")
        form.addRow("输入 PDF", self.input)
        form.addRow("处理方式", self.batch_mode)
        form.addRow("PDF 目录", self.batch_input)
        form.addRow("输出目录", self.output_directory_picker)
        form.addRow("输出文件名", self.output_name)
        form.addRow("页码", self.pages)
        form.addRow("识别档位", self.tier)
        form.addRow("显存预算", self.memory_budget)

        self.start = QtWidgets.QPushButton("开始识别")
        self.stop = QtWidgets.QPushButton("停止")
        self.stop.setEnabled(False)
        self.open_output = QtWidgets.QPushButton("打开输出目录")
        self.start.clicked.connect(self.start_parse)
        self.stop.clicked.connect(self.stop_parse)
        self.open_output.clicked.connect(self.show_output_directory)
        buttons = QtWidgets.QHBoxLayout()
        buttons.addWidget(self.start)
        buttons.addWidget(self.stop)
        buttons.addWidget(self.open_output)
        buttons.addStretch()

        self.status = QtWidgets.QLabel("就绪")
        self.status.setTextInteractionFlags(QtCore.Qt.TextSelectableByMouse)
        self.stage = QtWidgets.QLabel("等待开始")
        self.progress = QtWidgets.QProgressBar()
        self.progress.setRange(0, 100)
        self.progress.setValue(0)
        self.progress.setFormat("%p%")
        progress_row = QtWidgets.QHBoxLayout()
        progress_row.addWidget(self.stage)
        progress_row.addWidget(self.progress, 1)

        self.log = QtWidgets.QPlainTextEdit()
        self.log.setReadOnly(True)
        self.log.setLineWrapMode(QtWidgets.QPlainTextEdit.NoWrap)
        self.log.setMaximumBlockCount(2000)
        self.log.setFont(QtGui.QFontDatabase.systemFont(QtGui.QFontDatabase.FixedFont))
        self.result = QtWidgets.QPlainTextEdit()
        self.result.setReadOnly(True)
        self.result.setLineWrapMode(QtWidgets.QPlainTextEdit.NoWrap)
        self.result.setFont(QtGui.QFontDatabase.systemFont(QtGui.QFontDatabase.FixedFont))

        log_box = QtWidgets.QGroupBox("识别日志")
        log_layout = QtWidgets.QVBoxLayout(log_box)
        log_layout.addWidget(self.log)
        result_box = QtWidgets.QGroupBox("结构结果")
        result_layout = QtWidgets.QVBoxLayout(result_box)
        result_layout.addWidget(self.result)
        splitter = QtWidgets.QSplitter(QtCore.Qt.Vertical)
        splitter.addWidget(log_box)
        splitter.addWidget(result_box)
        splitter.setSizes([220, 340])

        layout = QtWidgets.QVBoxLayout(self)
        layout.addLayout(form)
        layout.addLayout(buttons)
        layout.addWidget(self.status)
        layout.addLayout(progress_row)
        layout.addWidget(splitter, 1)

        self._load_settings()
        self._write_log("GUI 启动")
        self.input.edit.textChanged.connect(self._save_settings)
        self.batch_mode.toggled.connect(self._save_settings)
        self.batch_input.edit.textChanged.connect(self._save_settings)
        self.output_directory_picker.edit.textChanged.connect(self._save_settings)
        self.pages.textChanged.connect(self._save_settings)
        self.tier.currentTextChanged.connect(self._save_settings)
        self.memory_budget.valueChanged.connect(self._save_settings)

    def _load_settings(self):
        self.input.setText(self.settings.value("input_pdf", ""))
        self.batch_input.setText(self.settings.value("batch_directory", ""))
        self.output_directory_picker.setText(
            self.settings.value("output_directory", str(self.project_root / "mineru-output"))
        )
        self.pages.setText(self.settings.value("pages", "all"))
        self.memory_budget.setValue(self.settings.value("memory_mb", 3072, type=int))
        tier = self.settings.value("tier", "flash")
        if self.tier.findText(tier) >= 0:
            self.tier.setCurrentText(tier)
        self.batch_mode.setChecked(
            self.settings.value("batch_mode", False, type=bool)
        )
        geometry = self.settings.value("geometry")
        if geometry:
            self.restoreGeometry(geometry)

    def _save_settings(self, *args):
        self.settings.setValue("input_pdf", self.input.text())
        self.settings.setValue("batch_mode", self.batch_mode.isChecked())
        self.settings.setValue("batch_directory", self.batch_input.text())
        self.settings.setValue("output_directory", self.output_directory_picker.text())
        self.settings.setValue("pages", self.pages.text().strip() or "all")
        self.settings.setValue("tier", self.tier.currentText())
        self.settings.setValue("memory_mb", self.memory_budget.value())
        self.settings.sync()

    def _write_log(self, message):
        self.log_path.parent.mkdir(parents=True, exist_ok=True)
        if self.log_path.is_file() and self.log_path.stat().st_size >= self.LOG_MAX_BYTES:
            backup = self.log_path.with_suffix(".log.1")
            if backup.is_file():
                backup.unlink()
            self.log_path.replace(backup)
        timestamp = datetime.now().astimezone().isoformat(timespec="seconds")
        with self.log_path.open("a", encoding="utf-8", newline="\n") as stream:
            stream.write(f"{timestamp} {message.rstrip()}\n")

    def update_output_name(self, input_path):
        if input_path and not self.output_name.isModified():
            self.output_name.setText(f"{Path(input_path).stem}.md")

    def toggle_batch_mode(self, enabled):
        self.input.setVisible(not enabled)
        self.batch_input.setVisible(enabled)
        self.output_name.setEnabled(not enabled)

    def start_parse(self):
        if self.batch_mode.isChecked():
            directory = Path(self.batch_input.text())
            if not directory.is_dir():
                QtWidgets.QMessageBox.warning(self, "无法识别", "请选择包含 PDF 文件的目录。")
                return
            self.batch_cancelled = False
            self.log.clear()
            self.status.setText(f"正在递归扫描：{directory}")
            self._write_log(f"开始扫描目录 input={directory}")
            self.stage.setText("扫描 PDF")
            self.progress.setRange(0, 0)
            self.start.setEnabled(False)
            self.stop.setEnabled(True)
            self.scan_thread = QtCore.QThread(self)
            self.scanner = DirectoryScanner(directory)
            self.scanner.moveToThread(self.scan_thread)
            self.scan_thread.started.connect(self.scanner.run)
            self.scanner.finished.connect(self._scan_finished)
            self.scanner.finished.connect(self.scan_thread.quit)
            self.scan_thread.finished.connect(self.scanner.deleteLater)
            self.scan_thread.finished.connect(self._scan_thread_finished)
            self.scan_thread.start()
            return
        self.batch_queue = []
        self.batch_cancelled = False
        self._start_parse_file(Path(self.input.text()))

    def _scan_finished(self, files):
        self.progress.setRange(0, 100)
        if self.batch_cancelled:
            return
        self.batch_queue = files
        if not self.batch_queue:
            self.start.setEnabled(True)
            self.stop.setEnabled(False)
            self.status.setText("扫描完成，未发现 PDF。")
            self.stage.setText("未发现 PDF")
            return
        self.batch_total = len(self.batch_queue)
        self.batch_done = 0
        self.batch_failed = 0
        self.log.appendPlainText(f"递归发现 {self.batch_total} 个 PDF：{self.batch_input.text()}")
        self._write_log(f"扫描完成 pdf_count={self.batch_total} input={self.batch_input.text()}")
        self._start_next_parse()

    def _scan_thread_finished(self):
        self.scan_thread = None
        self.scanner = None

    def _start_next_parse(self):
        if self.batch_cancelled:
            return
        if not self.batch_queue:
            self.start.setEnabled(True)
            self.stop.setEnabled(False)
            self.status.setText(
                f"批处理完成：成功 {self.batch_done}，失败 {self.batch_failed}，共 {self.batch_total}"
            )
            self.stage.setText("完成")
            self.progress.setValue(100)
            return
        self._start_parse_file(self.batch_queue.pop(0))

    def _start_parse_file(self, input_path, cpu_retry=False):
        input_path = Path(input_path)
        self.current_input = input_path
        python = self.project_root / ".venv-mineru" / "Scripts" / "python.exe"
        if not python.is_file():
            python = Path(shutil.which("python.exe") or "python.exe")
        worker = self.project_root / "mineru_worker.py"
        output_name = (f"{input_path.stem}.md" if self.batch_mode.isChecked()
                       else self.output_name.text().strip() or f"{input_path.stem}.md")
        self.current_output_stem = Path(output_name).stem
        if not input_path.is_file():
            QtWidgets.QMessageBox.warning(self, "无法识别", "请选择存在的 PDF 文件。")
            return
        if input_path.suffix.lower() != ".pdf":
            QtWidgets.QMessageBox.warning(self, "无法识别", "当前测试入口只接受 PDF 文件。")
            return
        if not python.is_file() or not worker.is_file():
            QtWidgets.QMessageBox.critical(
                self,
                "无法识别",
                "未找到 MinerU 运行时。GUI 可以独立启动；请将 .venv-mineru 放在程序同目录，"
                "或把安装了 MinerU 的 python.exe 加入 PATH。无 CUDA 时将自动使用 CPU。",
            )
            return
        if Path(output_name).suffix.lower() != ".md":
            output_name += ".md"
            self.output_name.setText(output_name)

        base_output = Path(self.output_directory_picker.text())
        base_output.mkdir(parents=True, exist_ok=True)
        self.output_directory = base_output
        self.output_directory.mkdir(parents=True, exist_ok=True)
        self.output_path = None
        if not self.batch_mode.isChecked() and not cpu_retry:
            self.log.clear()
        elif self.batch_mode.isChecked() and not cpu_retry:
            index = self.batch_total - len(self.batch_queue)
            self.log.appendPlainText(f"[{index}/{self.batch_total}] {input_path}")
        self.result.clear()
        self.last_log_line = ""
        self.memory_error = False
        self.memory_log_tail = ""
        self.cpu_retry = cpu_retry
        if not cpu_retry:
            self.active_tier = self.tier.currentText()
            self.active_pages = self.pages.text().strip() or "all"
        else:
            retry_message = "显存不足，释放原进程后以相同档位使用 CPU 重试。"
            self.log.appendPlainText(retry_message)
            self._write_log(f"{retry_message} input={input_path} tier={self.active_tier} pages={self.active_pages}")
        self.progress.setValue(0)
        self.stage.setText("启动 MinerU")
        self.status.setText("正在识别...")
        self.start.setEnabled(False)
        self.stop.setEnabled(True)

        self.process = QtCore.QProcess(self)
        self.process.setWorkingDirectory(str(self.project_root))
        self.process.setProcessChannelMode(QtCore.QProcess.MergedChannels)
        environment = QtCore.QProcessEnvironment.systemEnvironment()
        environment.insert("HOME", str(self.project_root))
        environment.insert("USERPROFILE", str(self.project_root))
        environment.insert("MINERU_HOME", str(self.project_root / ".mineru"))
        environment.insert("MODELSCOPE_CACHE", str(self.project_root / ".cache" / "modelscope"))
        environment.insert("MS_CACHE_HOME", str(self.project_root / ".cache" / "modelscope"))
        environment.insert("HF_HOME", str(self.project_root / ".cache" / "huggingface"))
        environment.insert("XDG_CACHE_HOME", str(self.project_root / ".cache"))
        environment.insert("MINERU_MODEL_SOURCE", "modelscope")
        environment.insert("MINERU_MODEL_SMALL_BACKEND", "torch")
        environment.insert("MINERU_GUI_MEMORY_MB", str(self.memory_budget.value()))
        environment.insert("MINERU_GUI_CPU_ONLY", "1" if cpu_retry else "0")
        environment.insert("PYTHONIOENCODING", "utf-8")
        self.process.setProcessEnvironment(environment)
        self.process.readyReadStandardOutput.connect(self.read_process_output)
        self.process.finished.connect(self.parse_finished)
        self.process.errorOccurred.connect(self.parse_error)
        arguments = [
            "-u", str(worker), "parse", str(input_path), "--output", str(self.output_directory / output_name),
            "--pages", self.active_pages,
            "--tier", self.active_tier, "--ocr-mode", "auto",
        ]
        self._write_log(
            f"开始识别 input={input_path} output={self.output_directory / output_name} "
            f"tier={self.active_tier} pages={self.active_pages} memory_mb={self.memory_budget.value()} "
            f"cpu_retry={cpu_retry}"
        )
        self.process.start(str(python), arguments)

    def read_process_output(self):
        if self.process:
            data = bytes(self.process.readAllStandardOutput()).decode("utf-8", errors="replace")
            if data:
                self._write_log(data)
                memory_text = (self.memory_log_tail + data).lower()
                if any(marker in memory_text for marker in (
                    "cuda out of memory", "cuda error: out of memory",
                    "allocation would exceed allowed memory", "torch.outofmemoryerror",
                    "vulkan out of memory", "erroroutofdevicememory",
                )):
                    self.memory_error = True
                self.memory_log_tail = memory_text[-256:]
                self.update_progress(data)
                clean_data = re.sub(r"\x1b\[[0-?]*[ -/]*[@-~]", "", data)
                for line in clean_data.replace("\r", "\n").splitlines():
                    line = line.strip()
                    if line and line != self.last_log_line:
                        self.log.appendPlainText(line)
                        self.last_log_line = line

    def update_progress(self, data):
        stages = [
            (r"Loading weights:\s*(\d+)%", "加载模型", 0, 15),
            (r"Layout Predict:\s*(\d+)%", "布局识别", 15, 40),
            (r"OCR-det:\s*(\d+)%", "OCR 文本检测", 40, 65),
            (r"OCR-rec Predict:\s*(\d+)%", "OCR 文字识别", 65, 95),
        ]
        for pattern, label, start, end in stages:
            matches = re.findall(pattern, data)
            if matches:
                stage_percent = int(matches[-1])
                total_percent = start + round((end - start) * stage_percent / 100)
                self.stage.setText(f"{label} {stage_percent}%")
                self.progress.setValue(max(self.progress.value(), total_percent))
        if "model_list infer finished" in data:
            self.stage.setText("生成结构结果")
            self.progress.setValue(max(self.progress.value(), 98))
        if re.search(r"已解析\s+\d+\s+个输入", data):
            self.stage.setText("完成")
            self.progress.setValue(100)

    def parse_finished(self, exit_code, exit_status):
        self.read_process_output()
        if self.process:
            self.process.deleteLater()
        normal = exit_status == QtCore.QProcess.NormalExit and exit_code == 0
        if not normal and self.memory_error and not self.cpu_retry and not self.batch_cancelled:
            self.process = None
            self._start_parse_file(self.current_input, cpu_retry=True)
            return
        if normal and self.output_directory:
            candidates = list(self.output_directory.glob(f"{self.current_output_stem}*.md"))
            if candidates:
                preferred = self.output_directory / f"{self.current_output_stem}.md"
                self.output_path = preferred if preferred.is_file() else max(candidates, key=lambda path: path.stat().st_mtime)
        if normal and self.output_path and self.output_path.is_file():
            markdown = self.output_path.read_text(encoding="utf-8")
            markdown = self._remove_image_blocks(markdown)
            self.output_path.write_text(markdown, encoding="utf-8")
            self.result.setPlainText(markdown)
            self.status.setText(f"识别完成：{self.output_path}")
            self.stage.setText("完成")
            self.progress.setValue(100)
            self._write_log(f"识别完成 input={self.current_input} output={self.output_path}")
        elif normal:
            self.status.setText("进程完成，但未找到输出文件。")
            self.stage.setText("未找到输出")
            self._write_log(f"进程完成但未找到输出 input={self.current_input}")
        else:
            self.status.setText(f"识别失败，退出码 {exit_code}")
            self.stage.setText("失败")
            self._write_log(f"识别失败 input={self.current_input} exit_code={exit_code} exit_status={exit_status}")
        self.process = None
        if self.batch_mode.isChecked():
            if normal and self.output_path and self.output_path.is_file():
                self.batch_done += 1
            else:
                self.batch_failed += 1
            self.status.setText(f"批处理：{self.batch_done}/{self.batch_total}，当前 {self.current_input.name}")
            self.progress.setValue(round(self.batch_done * 100 / self.batch_total))
            self.start.setEnabled(False)
            self.stop.setEnabled(True)
            QtCore.QTimer.singleShot(0, self._start_next_parse)
        else:
            self.start.setEnabled(True)
            self.stop.setEnabled(False)

    @staticmethod
    def _remove_image_blocks(markdown):
        """Keep semantic Markdown text while dropping image-only output blocks."""
        lines = markdown.splitlines()
        kept = []
        image_line = re.compile(
            r"^\s*(?:!\[[^\]]*\]\([^)]*\)|<img\b[^>]*>|\[[^\]]*\]\([^)]*\.(?:png|jpe?g|webp|gif|bmp)(?:\?[^)]*)?\))\s*$",
            re.IGNORECASE,
        )
        image_caption = re.compile(r"^\s*(?:图\s*\d+[：:]?|figure\s+\d+[：:]?)\s*$", re.IGNORECASE)
        for line in lines:
            if image_line.match(line) or image_caption.match(line):
                continue
            kept.append(line)
        # Collapse whitespace left behind by removed image blocks without
        # touching paragraph/table structure.
        text = "\n".join(kept)
        return re.sub(r"\n{3,}", "\n\n", text).strip() + "\n"

    def parse_error(self, error):
        if self.process:
            self.status.setText(f"进程错误：{self.process.errorString()}")
            self.stage.setText("进程错误")
            self._write_log(
                f"进程错误 input={self.current_input} error={error} message={self.process.errorString()}"
            )
        if error == QtCore.QProcess.FailedToStart:
            self.start.setEnabled(True)
            self.stop.setEnabled(False)
            self.process = None

    def stop_parse(self):
        self.batch_cancelled = True
        self.batch_queue.clear()
        if self.scan_thread and self.scan_thread.isRunning():
            self.scan_thread.requestInterruption()
        if self.process and self.process.state() != QtCore.QProcess.NotRunning:
            self.process.kill()
            self.process.waitForFinished(3000)
        self.start.setEnabled(True)
        self.stop.setEnabled(False)
        self.status.setText("已停止")
        self.stage.setText("已停止")
        self._write_log(f"已停止 input={self.current_input}")

    def show_output_directory(self):
        output_directory = Path(self.output_directory_picker.text())
        output_directory.mkdir(parents=True, exist_ok=True)
        QtGui.QDesktopServices.openUrl(QtCore.QUrl.fromLocalFile(str(output_directory)))

    def closeEvent(self, event):
        self.settings.setValue("geometry", self.saveGeometry())
        self._save_settings()
        self.stop_parse()
        if self.scan_thread and self.scan_thread.isRunning():
            self.scan_thread.wait(3000)
        event.accept()


def main():
    app = QtWidgets.QApplication(sys.argv)
    window = Window()
    window.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
