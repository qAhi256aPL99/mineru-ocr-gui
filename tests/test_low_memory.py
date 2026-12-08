import os
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

os.environ["QT_QPA_PLATFORM"] = "offscreen"

from PySide6 import QtCore, QtWidgets

from ippserver.mineru_gui import Window
from mineru_worker import configure_memory


class MemoryPolicyTests(unittest.TestCase):
    def test_budget_and_cpu_vlm_without_changing_context(self):
        torch = Mock()
        torch.cuda.is_available.return_value = True
        torch.cuda.get_device_properties.return_value.total_memory = 4096 * 1024**2
        engine = Mock(return_value=None)
        engine_type = type("Engine", (), {"__init__": engine})
        module = SimpleNamespace(Engine=engine_type)
        constants = SimpleNamespace()
        modules = {"torch": torch, "mineru_llama_cpp": module,
                   "mineru.backend.analysis.pdf": SimpleNamespace(constants=constants)}
        with patch.dict("sys.modules", modules), patch.dict(os.environ, {"MINERU_GUI_MEMORY_MB": "3072", "MINERU_GUI_CPU_ONLY": "0"}):
            configure_memory()
            torch.cuda.set_per_process_memory_fraction.assert_called_once_with(0.75, 0)
            module.Engine("model", "projector")
            engine.assert_called_once_with("model", "projector", n_gpu_layers=0, n_parallel=1)
            self.assertIsInstance(module.Engine("model", "projector"), engine_type)
            self.assertEqual(constants.OCR_DET_BASE_BATCH_SIZE, 1)
            self.assertEqual(os.environ["MINERU_PROCESSING_WINDOW_SIZE"], "1")
            self.assertEqual(os.environ["GGML_VK_VISIBLE_DEVICES"], "")

    def test_cpu_retry_does_not_allocate_cuda(self):
        torch = Mock()
        with patch.dict("sys.modules", {"torch": torch,
                "mineru_llama_cpp": SimpleNamespace(Engine=type("Engine", (), {})),
                "mineru.backend.analysis.pdf": SimpleNamespace(constants=SimpleNamespace())}), \
                patch.dict(os.environ, {"MINERU_GUI_CPU_ONLY": "1"}):
            configure_memory()
            torch.cuda.set_per_process_memory_fraction.assert_not_called()
            self.assertEqual(os.environ["MINERU_DEVICE_MODE"], "cpu")


class GuiMemoryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])

    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        settings = QtCore.QSettings(str(Path(self.directory.name) / "test.ini"), QtCore.QSettings.IniFormat)
        with patch("ippserver.mineru_gui.QtCore.QSettings", return_value=settings):
            self.window = Window()

    def tearDown(self):
        self.window.process = None
        self.window.close()
        self.directory.cleanup()

    def test_split_oom_message_retries_same_file_once(self):
        self.window.current_input = Path("sample.pdf")
        self.window.process = Mock()
        self.window.process.readAllStandardOutput.side_effect = [b"CUDA out of ", b"memory", b""]
        self.window.read_process_output()
        self.window.read_process_output()
        with patch.object(self.window, "_start_parse_file") as start:
            self.window.parse_finished(1, QtCore.QProcess.NormalExit)
            start.assert_called_once_with(Path("sample.pdf"), cpu_retry=True)

    def test_process_output_and_failure_are_persisted(self):
        self.window.log_path = Path(self.directory.name) / "logs" / "mineru-gui.log"
        self.window.current_input = Path("sample.pdf")
        self.window.active_tier = "basic"
        self.window.active_pages = "1"
        self.window.process = Mock()
        self.window.process.readAllStandardOutput.side_effect = [b"worker failure\n", b""]
        self.window.parse_finished(2, QtCore.QProcess.NormalExit)
        text = self.window.log_path.read_text(encoding="utf-8")
        self.assertIn("worker failure", text)
        self.assertIn("识别失败", text)
        self.assertIn("exit_code=2", text)

    def test_log_rotates_at_size_limit(self):
        self.window.log_path = Path(self.directory.name) / "logs" / "mineru-gui.log"
        self.window.log_path.parent.mkdir(parents=True)
        self.window.log_path.write_bytes(b"x" * self.window.LOG_MAX_BYTES)
        self.window._write_log("next session")
        self.assertTrue(self.window.log_path.with_suffix(".log.1").is_file())
        self.assertIn("next session", self.window.log_path.read_text(encoding="utf-8"))

    def test_cpu_failure_and_cancel_do_not_retry(self):
        for cpu_retry, cancelled in [(True, False), (False, True)]:
            self.window.memory_error = True
            self.window.cpu_retry = cpu_retry
            self.window.batch_cancelled = cancelled
            with patch.object(self.window, "_start_parse_file") as start:
                self.window.parse_finished(1, QtCore.QProcess.NormalExit)
                start.assert_not_called()

    def test_worker_receives_budget_tier_and_exact_output(self):
        pdf = Path(self.directory.name) / "sample.pdf"
        pdf.touch()
        self.window.input.setText(str(pdf))
        self.window.output_directory_picker.setText(self.directory.name)
        self.window.output_name.setText("custom.md")
        self.window.tier.setCurrentText("advanced")
        self.window.pages.setText("1-2")
        with patch("ippserver.mineru_gui.QtCore.QProcess") as process_class:
            process = process_class.return_value
            self.window.start_parse()
            program, arguments = process.start.call_args.args
            self.assertTrue(program.endswith("python.exe"))
            self.assertIn("advanced", arguments)
            self.assertIn("1-2", arguments)
            self.assertIn(str(Path(self.directory.name) / "custom.md"), arguments)
            environment = process.setProcessEnvironment.call_args.args[0]
            self.assertEqual(environment.value("MINERU_GUI_MEMORY_MB"), "3072")
            self.assertEqual(environment.value("MINERU_GUI_CPU_ONLY"), "0")
            self.window.tier.setCurrentText("flash")
            self.window.pages.setText("all")
            self.window._start_parse_file(pdf, cpu_retry=True)
            retry_arguments = process.start.call_args.args[1]
            self.assertIn("advanced", retry_arguments)
            self.assertIn("1-2", retry_arguments)
            retry_environment = process.setProcessEnvironment.call_args.args[0]
            self.assertEqual(retry_environment.value("MINERU_GUI_CPU_ONLY"), "1")


if __name__ == "__main__":
    unittest.main()
