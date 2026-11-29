"""
Self Checker GUI

提供基礎自檢工具的圖形操作介面。
"""

from __future__ import annotations

import json
import queue
import subprocess
import sys
import threading
import tkinter as tk
from pathlib import Path

from tkinter import ttk, filedialog
from tkinter.scrolledtext import ScrolledText

if __package__ in (None, ""):
    sys.path.insert(
        0, str(Path(__file__).resolve().parents[2])
    )

from development.management.self_checker import (
    ROOT,
    run_self_check,
)


VERSION = "1.0.0"


class SelfCheckerGUI:

    def __init__(self, root):

        self.root = root

        root.title(f"Self Checker {VERSION}")
        root.geometry("850x600")
        root.minsize(650, 450)

        self.path = tk.StringVar()
        self.test_target = tk.StringVar()
        self.check_packages = tk.BooleanVar(value=False)
        self.status = tk.StringVar(value="Ready")

        self.messages = queue.Queue()

        self._build_gui()

    # ==============================================
    # GUI
    # ==============================================

    def _build_gui(self):

        frame = ttk.Frame(self.root, padding=12)
        frame.pack(fill="both", expand=True)

        ttk.Label(
            frame,
            text="Project Self Checker",
            font=("Segoe UI", 18, "bold"),
        ).pack(anchor="w", pady=(0, 12))

        settings = ttk.LabelFrame(
            frame,
            text="Check Settings",
            padding=10,
        )

        settings.pack(fill="x")

        path_frame = ttk.Frame(settings)
        path_frame.pack(fill="x")

        ttk.Label(
            path_frame,
            text="Path:",
        ).pack(side="left", padx=(0, 8))

        ttk.Entry(
            path_frame,
            textvariable=self.path,
        ).pack(side="left", fill="x", expand=True)

        ttk.Button(
            path_frame,
            text="File",
            command=self._select_file,
        ).pack(side="left", padx=4)

        ttk.Button(
            path_frame,
            text="Folder",
            command=self._select_folder,
        ).pack(side="left")

        ttk.Label(
            settings,
            text="Leave path empty to check the entire project.",
        ).pack(anchor="w", pady=6)

        ttk.Checkbutton(
            settings,
            text="Check package conflicts",
            variable=self.check_packages,
        ).pack(anchor="w")

        test_frame = ttk.Frame(settings)
        test_frame.pack(fill="x", pady=(8, 0))

        ttk.Label(
            test_frame,
            text="Test Target:",
        ).pack(side="left", padx=(0, 8))

        ttk.Entry(
            test_frame,
            textvariable=self.test_target,
        ).pack(side="left", fill="x", expand=True)

        toolbar = ttk.Frame(frame)
        toolbar.pack(fill="x", pady=10)

        self.run_button = ttk.Button(
            toolbar,
            text="Run Check",
            command=self._start_check,
        )

        self.run_button.pack(side="left")

        self.test_button = ttk.Button(
            toolbar,
            text="Run Tests",
            command=self._start_tests,
        )

        self.test_button.pack(side="left", padx=4)

        ttk.Button(
            toolbar,
            text="Copy Result",
            command=self._copy_result,
        ).pack(side="left", padx=6)

        ttk.Button(
            toolbar,
            text="Clear",
            command=self._clear_result,
        ).pack(side="left")

        ttk.Label(
            toolbar,
            textvariable=self.status,
        ).pack(side="right")

        self.output = ScrolledText(
            frame,
            font=("Consolas", 11),
            wrap="word",
        )

        self.output.pack(fill="both", expand=True)

        self.output.tag_configure(
            "passed", foreground="#228833"
        )

        self.output.tag_configure(
            "failed", foreground="#CC3333"
        )

        self.output.tag_configure(
            "warning", foreground="#BB8800"
        )

    # ==============================================
    # File selection
    # ==============================================

    def _select_file(self):

        path = filedialog.askopenfilename(
            initialdir=str(ROOT),
            filetypes=[("Python files", "*.py")],
        )

        if path:
            self.path.set(path)

    def _select_folder(self):

        path = filedialog.askdirectory(
            initialdir=str(ROOT)
        )

        if path:
            self.path.set(path)

    # ==============================================
    # Execution
    # ==============================================

    def _start_check(self):

        path = self.path.get().strip() or None
        packages = self.check_packages.get()

        self.run_button.config(state="disabled")
        self.test_button.config(state="disabled")
        self.status.set("Running...")

        self._clear_result()

        threading.Thread(
            target=self._execute_check,
            args=(path, packages),
            daemon=True,
        ).start()

        self.root.after(100, self._poll_result)

    def _execute_check(self, path, packages):

        try:

            result = run_self_check(
                path=path,
                check_packages=packages,
            )

        except Exception as error:

            result = {
                "status": "failed",
                "error": str(error),
            }

        self.messages.put(result)

    def _start_tests(self):

        target = self.test_target.get().strip()

        self.run_button.config(state="disabled")
        self.test_button.config(state="disabled")
        self.status.set("Testing...")

        self._clear_result()

        threading.Thread(
            target=self._execute_tests,
            args=(target,),
            daemon=True,
        ).start()

        self.root.after(100, self._poll_result)

    def _execute_tests(self, target):

        command = [
            sys.executable,
            "-m",
            "unittest",
        ]

        if target:
            command.extend(["-v", target])
        else:
            command.extend([
                "discover",
                "-s", "tests",
                "-t", ".",
                "-v",
            ])

        try:

            process = subprocess.run(
                command,
                cwd=str(ROOT),
                capture_output=True,
                text=True,
                errors="replace",
            )

            output = process.stdout + process.stderr

            if process.returncode == 5:
                status = "warning"
            elif process.returncode != 0:
                status = "failed"
            elif "Ran 0 tests" in output:
                status = "warning"
            else:
                status = "passed"

            result = {
                "status": status,
                "mode": "unittest",
                "returncode": process.returncode,
                "output": output,
            }

        except Exception as error:

            result = {
                "status": "failed",
                "mode": "unittest",
                "output": str(error),
            }

        self.messages.put(result)

    def _poll_result(self):

        try:
            result = self.messages.get_nowait()

        except queue.Empty:
            self.root.after(100, self._poll_result)
            return

        self._display_result(result)

        self.run_button.config(state="normal")
        self.test_button.config(state="normal")

    # ==============================================
    # Output
    # ==============================================

    def _display_result(self, result):

        status = result.get("status", "unknown")

        self.status.set(status.upper())

        self.output.insert(
            "end",
            f"STATUS: {status.upper()}\n",
            status,
        )

        if result.get("mode") == "unittest":

            self.output.insert(
                "end",
                "\n" + result.get("output", ""),
            )

            return

        syntax = result.get("checks", {}).get(
            "syntax", {}
        )

        if syntax:

            self.output.insert(
                "end",
                f"Files checked: {syntax['files_checked']}\n"
                f"Passed: {syntax['passed']}\n"
                f"Failed: {syntax['failed']}\n"
                f"Time: {result['elapsed_seconds']} s\n",
            )

        self.output.insert(
            "end",
            "\n" + "=" * 50 + "\n\n",
        )

        self.output.insert(
            "end",
            json.dumps(
                result,
                ensure_ascii=False,
                indent=2,
            ),
        )

    def _copy_result(self):

        self.root.clipboard_clear()

        self.root.clipboard_append(
            self.output.get("1.0", "end-1c")
        )

    def _clear_result(self):

        self.output.delete("1.0", "end")


def main():

    root = tk.Tk()

    SelfCheckerGUI(root)

    root.mainloop()


if __name__ == "__main__":
    main()
