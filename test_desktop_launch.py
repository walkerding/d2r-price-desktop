"""Exercise the source launcher from the same working directory as run.bat."""
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


class LauncherTests(unittest.TestCase):
    def test_real_launch(self):
        program = """
import runpy
from PySide6.QtWidgets import QApplication
from PySide6.QtCore import QTimer
app = QApplication([])
def verify():
    ok = any(w.isVisible() and type(w).__name__ == 'MainWindow'
             for w in app.topLevelWidgets())
    app.exit(0 if ok else 8)
QTimer.singleShot(300, verify)
runpy.run_path('launcher.pyw', run_name='__main__')
"""
        with tempfile.TemporaryDirectory() as temp:
            run = subprocess.run([sys.executable, "-B", "-c", program],
                                 cwd=Path(__file__).resolve().parent,
                                 env=dict(os.environ, D2R_PRICE_DISABLE_STARTUP_VERIFY="1",
                                          D2R_PRICE_USER_DATA=temp, QT_QPA_PLATFORM="offscreen"),
                                 timeout=45, capture_output=True)
            self.assertEqual(run.returncode, 0, run.stderr)
