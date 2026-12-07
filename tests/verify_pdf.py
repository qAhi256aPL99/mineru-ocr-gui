"""Exercise the real GUI worker, output loading and optional OOM retry."""

import argparse
import json
import os
import sys
import tempfile
import time
from pathlib import Path
from unittest.mock import patch

os.environ["QT_QPA_PLATFORM"] = "offscreen"
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from PySide6 import QtCore, QtWidgets
from ippserver.mineru_gui import Window


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("pdf")
    parser.add_argument("--tier", default="standard")
    parser.add_argument("--pages", default="3")
    parser.add_argument("--force-oom", action="store_true")
    args = parser.parse_args()
    app = QtWidgets.QApplication([])
    with tempfile.TemporaryDirectory() as temporary:
        settings = QtCore.QSettings(str(Path(temporary) / "test.ini"), QtCore.QSettings.IniFormat)
        with patch("ippserver.mineru_gui.QtCore.QSettings", return_value=settings):
            window = Window()
        window.batch_mode.setChecked(False)
        window.input.setText(args.pdf)
        window.pages.setText(args.pages)
        window.tier.setCurrentText(args.tier)
        output = window.project_root / "mineru-output" / "low-memory-test"
        window.output_directory_picker.setText(str(output))
        window.output_name.setText(f"gui-{args.tier}{'-retry' if args.force_oom else ''}.md")
        # A 1 MiB allocator budget deliberately exercises the real CUDA OOM path.
        if args.force_oom:
            window.memory_budget.value = lambda: 1
        started = time.monotonic()
        window.start_parse()
        timer = QtCore.QTimer()

        def check():
            if time.monotonic() - started > 1800:
                window.stop_parse()
                app.exit(1)
                return
            if window.process is not None:
                return
            timer.stop()
            markdown = window.result.toPlainText()
            success = window.output_path is not None and bool(markdown.strip())
            if args.force_oom:
                success = success and window.cpu_retry
            output.mkdir(parents=True, exist_ok=True)
            (output / f"gui-{args.tier}{'-retry' if args.force_oom else ''}.log").write_text(window.log.toPlainText(), encoding="utf-8")
            print(json.dumps({"success": success, "tier": window.active_tier,
                              "cpu_retry": window.cpu_retry, "seconds": round(time.monotonic() - started, 1),
                              "characters": len(markdown), "status": window.status.text()}, ensure_ascii=False), flush=True)
            window.close()
            app.exit(0 if success else 1)

        timer.timeout.connect(check)
        timer.start(1000)
        return app.exec()


if __name__ == "__main__":
    sys.exit(main())
