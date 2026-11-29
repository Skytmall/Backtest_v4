"""Lightweight Tkinter front end for the existing DevTool services."""

from __future__ import annotations

import inspect
import json
import logging
import tkinter as tk

from concurrent.futures import Future, ThreadPoolExecutor
from tkinter import filedialog, messagebox, ttk
from typing import Any

from development.debug.discovery import discover_functions
from development.debug.executor import (
    ExecutionResult,
    execute_commands,
    execute_with_arguments,
    load_commands,
    parse_commands,
)


class DevToolApp:
    """Dynamic function runner backed by the existing DevTool modules."""

    def __init__(self, root: tk.Tk, functions: dict[str, Any] | None = None, logger: logging.Logger | None = None):
        self.root = root
        self.logger = logger or logging.getLogger("Backtest_v4")
        self.functions = functions or discover_functions()
        self.session: dict[str, Any] = {}
        self.executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="devtool")
        self.argument_entries: dict[str, ttk.Entry] = {}
        self.history: list[ExecutionResult] = []
        self.selected_history_indices: set[int] = set()
        self.visible_history_indices: list[int] = []
        self.visible_function_names: list[str] = []
        self._ignore_next_function_selection = False
        self._build_widgets()
        self._populate_functions()
        self.root.protocol("WM_DELETE_WINDOW", self.close)

    def _build_widgets(self) -> None:
        self.root.title("Backtest_v4 DevTool")
        self.root.geometry("1100x720")
        self.root.minsize(860, 560)

        outer = ttk.PanedWindow(self.root, orient=tk.HORIZONTAL)
        outer.pack(fill=tk.BOTH, expand=True, padx=8, pady=8)

        left = ttk.Frame(outer, padding=6)
        right_panel = ttk.Frame(outer, padding=6)
        outer.add(left, weight=1)
        outer.add(right_panel, weight=4)

        right_canvas = tk.Canvas(right_panel, highlightthickness=0)
        right_scrollbar = ttk.Scrollbar(right_panel, orient=tk.VERTICAL, command=right_canvas.yview)
        right_canvas.configure(yscrollcommand=right_scrollbar.set)
        right_canvas.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        right_scrollbar.pack(side=tk.RIGHT, fill=tk.Y)
        right = ttk.Frame(right_canvas, padding=6)
        right_window = right_canvas.create_window((0, 0), window=right, anchor=tk.NW)
        right.bind("<Configure>", lambda _event: right_canvas.configure(scrollregion=right_canvas.bbox("all")))
        right_canvas.bind("<Configure>", lambda event: right_canvas.itemconfigure(right_window, width=event.width))
        right.bind("<Enter>", lambda _event: right_canvas.bind_all("<MouseWheel>", lambda event: right_canvas.yview_scroll(-int(event.delta / 120), "units")))
        right.bind("<Leave>", lambda _event: right_canvas.unbind_all("<MouseWheel>"))

        notebook = ttk.Notebook(right)
        notebook.pack(fill=tk.BOTH, expand=True)
        runner_tab = ttk.Frame(notebook, padding=6)
        results_tab = ttk.Frame(notebook, padding=6)
        notebook.add(runner_tab, text="Runner")
        notebook.add(results_tab, text="Results & search")

        function_search_frame = ttk.Frame(left)
        function_search_frame.pack(fill=tk.X)
        ttk.Label(function_search_frame, text="Search def").pack(side=tk.LEFT)
        self.function_search_entry = ttk.Entry(function_search_frame)
        self.function_search_entry.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(6, 0))
        self.function_search_entry.bind("<KeyRelease>", self._filter_functions)

        ttk.Label(left, text="@debug functions").pack(anchor=tk.W, pady=(6, 0))
        list_frame = ttk.Frame(left)
        list_frame.pack(fill=tk.BOTH, expand=True, pady=(4, 0))
        self.function_list = tk.Listbox(list_frame, exportselection=False)
        scrollbar = ttk.Scrollbar(list_frame, orient=tk.VERTICAL, command=self.function_list.yview)
        self.function_list.configure(yscrollcommand=scrollbar.set)
        self.function_list.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        scrollbar.pack(side=tk.RIGHT, fill=tk.Y)
        self.function_list.bind("<<ListboxSelect>>", self._on_function_selected)

        self.function_name = ttk.Label(runner_tab, text="Select a function", font=("TkDefaultFont", 11, "bold"))
        self.function_name.pack(anchor=tk.W)
        self.docstring = tk.Text(runner_tab, height=3, wrap=tk.WORD, state=tk.DISABLED)
        self.docstring.pack(fill=tk.X, pady=(4, 8))

        ttk.Label(runner_tab, text="Parameters").pack(anchor=tk.W)
        self.arguments_frame = ttk.Frame(runner_tab)
        self.arguments_frame.pack(fill=tk.X, pady=(4, 8))

        buttons = ttk.Frame(runner_tab)
        buttons.pack(fill=tk.X, pady=(0, 8))
        self.execute_button = ttk.Button(buttons, text="Execute parameters", command=self.execute_selected)
        self.execute_button.pack(side=tk.LEFT)
        self.json_execute_button = ttk.Button(buttons, text="Execute JSON", command=self.execute_json_input)
        self.json_execute_button.pack(side=tk.LEFT, padx=6)
        ttk.Button(buttons, text="Load JSON file", command=self.import_json).pack(side=tk.LEFT)
        ttk.Button(buttons, text="Clear result", command=self.clear_result).pack(side=tk.LEFT)
        ttk.Button(buttons, text="Copy result", command=self.copy_result).pack(side=tk.LEFT, padx=6)
        self.status = ttk.Label(buttons, text="Ready")
        self.status.pack(side=tk.RIGHT)

        ttk.Label(runner_tab, text="JSON command input").pack(anchor=tk.W)
        self.json_input = tk.Text(runner_tab, height=14, wrap=tk.NONE)
        self.json_input.pack(fill=tk.BOTH, expand=True, pady=(4, 8))
        self.json_input.insert(
            "1.0",
            '{\n  "commands": [\n    {\n      "function": "backend.storage.market_database.create_package",\n      "arguments": {"filename": "Demo.db"}\n    }\n  ]\n}',
        )
        self.json_input.bind("<Control-Return>", self.execute_json_input)

        search_frame = ttk.Frame(results_tab)
        search_frame.pack(fill=tk.X, pady=(0, 8))
        ttk.Label(search_frame, text="Search result keyword:").pack(side=tk.LEFT)
        self.result_search_entry = ttk.Entry(search_frame)
        self.result_search_entry.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=6)
        self.result_search_entry.bind("<Return>", self.search_results)
        ttk.Button(search_frame, text="Search", command=self.search_results).pack(side=tk.LEFT)

        ttk.Label(results_tab, text="Keyword matches (associated def)").pack(anchor=tk.W)
        self.search_matches = ttk.Treeview(
            results_tab,
            columns=("function", "result", "snippet"),
            show="headings",
            height=5,
        )
        for column, heading, width in (
            ("function", "def", 300),
            ("result", "Result", 80),
            ("snippet", "Match", 420),
        ):
            self.search_matches.heading(column, text=heading)
            self.search_matches.column(column, width=width, anchor=tk.W)
        self.search_matches.pack(fill=tk.X, pady=(4, 8))
        self.search_matches.bind("<<TreeviewSelect>>", self._show_search_match)

        ttk.Label(results_tab, text="Current result").pack(anchor=tk.W)
        self.result_text = tk.Text(results_tab, height=8, wrap=tk.WORD, state=tk.DISABLED)
        self.result_text.pack(fill=tk.BOTH, expand=True)

        history_header = ttk.Frame(results_tab)
        history_header.pack(fill=tk.X, pady=(8, 2))
        ttk.Label(history_header, text="Execution history").pack(side=tk.LEFT)
        ttk.Button(
            history_header,
            text="Copy history",
            command=self.copy_history,
        ).pack(side=tk.LEFT, padx=6)
        self.history_view = ttk.Treeview(
            results_tab,
            columns=("selected", "function", "status", "elapsed"),
            show="headings",
            height=6,
        )
        for column, heading, width in (
            ("selected", "Show", 55),
            ("function", "Function", 420),
            ("status", "Status", 90),
            ("elapsed", "Seconds", 90),
        ):
            self.history_view.heading(column, text=heading)
            self.history_view.column(
                column,
                width=width,
                anchor=tk.CENTER if column == "selected" else tk.W,
            )
        self.history_view.pack(fill=tk.X)
        self.history_view.bind("<Button-1>", self._toggle_history_selection)
        self.history_view.bind("<<TreeviewSelect>>", self._show_history_item)

        ttk.Label(results_tab, text="Selected history").pack(anchor=tk.W, pady=(8, 2))
        self.history_text = tk.Text(results_tab, height=6, wrap=tk.WORD, state=tk.DISABLED)
        self.history_text.pack(fill=tk.X)

    def _populate_functions(self) -> None:
        self._filter_functions()

    def _filter_functions(self, _event: tk.Event | None = None) -> None:
        query = self.function_search_entry.get().strip().casefold()
        current_name = self._selected_name()
        self.visible_function_names = [
            name
            for name in sorted(self.functions)
            if not query or query in name.casefold()
        ]

        self.function_list.delete(0, tk.END)
        for name in self.visible_function_names:
            self.function_list.insert(tk.END, name)

        if not self.visible_function_names:
            self.argument_entries.clear()
            return

        if current_name in self.visible_function_names:
            index = self.visible_function_names.index(current_name)
        else:
            index = 0
        self.function_list.selection_set(index)
        self.function_list.see(index)
        self._on_function_selected()

    def _selected_name(self) -> str | None:
        selection = self.function_list.curselection()
        return self.function_list.get(selection[0]) if selection else None

    def _on_function_selected(self, _event: tk.Event | None = None) -> None:
        if _event is not None and self._ignore_next_function_selection:
            self._ignore_next_function_selection = False
            return
        name = self._selected_name()
        if not name:
            return
        function = self.functions[name]
        self.function_name.configure(text=name)
        self._set_text(self.docstring, inspect.getdoc(function) or "(No docstring)")
        for widget in self.arguments_frame.winfo_children():
            widget.destroy()
        self.argument_entries.clear()
        for row, (parameter_name, parameter) in enumerate(inspect.signature(function).parameters.items()):
            ttk.Label(self.arguments_frame, text=parameter_name).grid(row=row, column=0, sticky=tk.W, padx=(0, 8), pady=2)
            entry = ttk.Entry(self.arguments_frame)
            entry.grid(row=row, column=1, sticky=tk.EW, pady=2)
            annotation = getattr(parameter.annotation, "__name__", parameter.annotation)
            default = "required" if parameter.default is inspect.Parameter.empty else repr(parameter.default)
            ttk.Label(self.arguments_frame, text=f"type: {annotation} | default: {default}").grid(row=row, column=2, sticky=tk.W, padx=8, pady=2)
            self.argument_entries[parameter_name] = entry
        self.arguments_frame.columnconfigure(1, weight=1)

    def _submit(self, callback: Any, *args: Any) -> None:
        self.execute_button.configure(state=tk.DISABLED)
        self.json_execute_button.configure(state=tk.DISABLED)
        self.status.configure(text="Running...")
        self._set_text(self.result_text, "Running...")
        future = self.executor.submit(callback, *args)
        self._poll_future(future)

    def _poll_future(self, future: Future[Any]) -> None:
        if not future.done():
            self.root.after(50, self._poll_future, future)
            return
        self.execute_button.configure(state=tk.NORMAL)
        self.json_execute_button.configure(state=tk.NORMAL)
        try:
            value = future.result()
        except Exception as error:
            self.status.configure(text="Failed")
            self._set_text(self.result_text, str(error))
            self.logger.exception("DevTool worker failed")
            return
        if isinstance(value, list):
            for result in value:
                self._record_result(result, show=False)
            self._set_text(
                self.result_text,
                json.dumps(
                    [self._result_payload(result) for result in value],
                    ensure_ascii=False,
                    indent=2,
                    default=str,
                ),
            )
            self.status.configure(text=f"Batch complete ({len(value)} commands)")
        else:
            self._record_result(value)
            self.status.configure(text="Completed" if value.ok else "Failed")

    def execute_selected(self) -> None:
        name = self._selected_name()
        if not name:
            return
        function = self.functions[name]
        try:
            values = self._collect_arguments(function)
        except (AttributeError, RuntimeError) as error:
            self.status.configure(text="Invalid parameters")
            self._set_text(self.result_text, str(error))
            return
        self.logger.debug("GUI arguments for %s: %s", name, values)
        self._submit(execute_with_arguments, function, values, self.session)

    def _collect_arguments(self, function: Any) -> dict[str, str]:
        """Read the current widgets by the function's actual parameter names."""

        values: dict[str, str] = {}
        for parameter_name in inspect.signature(function).parameters:
            entry = self.argument_entries.get(parameter_name)
            if entry is None:
                raise RuntimeError(f"GUI field is missing for parameter: {parameter_name}")
            values[parameter_name] = entry.get().strip()
        return values

    def import_json(self) -> None:
        filename = filedialog.askopenfilename(title="Import DevTool commands", filetypes=(("JSON files", "*.json"), ("All files", "*.*")))
        if not filename:
            return
        try:
            commands = load_commands(filename)
        except Exception as error:
            messagebox.showerror("Invalid command file", str(error), parent=self.root)
            return
        if not commands:
            self.status.configure(text="No commands")
            self._set_text(self.result_text, "The JSON command list is empty.")
            return
        self._load_command_into_parameters(commands[0])
        self._submit(execute_commands, self.functions, commands, self.session)

    def execute_json_input(self) -> None:
        """Parse and execute commands entered in the JSON editor."""

        try:
            raw_json = self.json_input.get("1.0", tk.END).lstrip("\ufeff")
            payload = json.loads(raw_json)
            commands = parse_commands(payload)
        except (json.JSONDecodeError, TypeError, ValueError) as error:
            self.status.configure(text="Invalid JSON")
            self._set_text(self.result_text, f"Invalid JSON command:\n{error}")
            return
        if not commands:
            self.status.configure(text="No commands")
            self._set_text(self.result_text, "The JSON command list is empty.")
            return
        self._load_command_into_parameters(commands[0])
        self._submit(execute_commands, self.functions, commands, self.session)

    def _load_command_into_parameters(self, command: dict[str, Any]) -> None:
        """Select a command's function and copy its arguments into the form."""

        function_name = command["function"]
        if function_name not in self.functions:
            return

        self.function_search_entry.delete(0, tk.END)
        self.function_search_entry.insert(0, function_name)
        self._filter_functions()

        function_names = self.function_list.get(0, tk.END)
        try:
            matching = function_names.index(function_name)
        except ValueError:
            self.status.configure(text=f"Function not found: {function_name}")
            return
        self.function_list.selection_clear(0, tk.END)
        self.function_list.selection_set(matching)
        self.function_list.see(matching)
        self._ignore_next_function_selection = True
        self._on_function_selected()

        arguments = command.get("arguments", {})
        for parameter_name, value in arguments.items():
            entry = self.argument_entries.get(parameter_name)
            if entry is None:
                continue
            entry.delete(0, tk.END)
            if value is not None:
                entry.insert(0, value if isinstance(value, str) else json.dumps(value, ensure_ascii=False, default=str))

    @staticmethod
    def _result_payload(result: ExecutionResult) -> dict[str, Any]:
        return {
            "function": result.function_name,
            "ok": result.ok,
            "result": result.value if result.ok else None,
            "elapsed": result.elapsed,
            "error": result.error,
            "traceback": result.traceback_text,
        }

    def _record_result(self, result: ExecutionResult, *, show: bool = True) -> None:
        index = len(self.history)
        self.history.append(result)
        self.selected_history_indices.add(index)
        self._refresh_result_view()
        if show:
            output = result.value if result.ok else f"{result.error}\n\n{result.traceback_text}"
            self._set_text(self.result_text, json.dumps(output, ensure_ascii=False, indent=2, default=str) if not isinstance(output, str) else output)

    def _show_history_item(self, _event: tk.Event | None = None) -> None:
        selection = self.history_view.selection()
        if not selection:
            return
        index = int(selection[0])
        if index < len(self.history):
            result = self.history[index]
            output = result.value if result.ok else f"{result.error}\n\n{result.traceback_text}"
            self._set_text(self.history_text, json.dumps(output, ensure_ascii=False, indent=2, default=str) if not isinstance(output, str) else output)

    def _toggle_history_selection(self, event: tk.Event) -> str | None:
        if self.history_view.identify_region(event.x, event.y) != "cell":
            return None

        if self.history_view.identify_column(event.x) != "#1":
            return None

        item = self.history_view.identify_row(event.y)
        if not item:
            return None

        index = int(item)
        if index in self.selected_history_indices:
            self.selected_history_indices.remove(index)
        else:
            self.selected_history_indices.add(index)

        self._refresh_result_view()
        return "break"

    def _refresh_result_view(self) -> None:
        self.visible_history_indices = [
            index
            for index in range(len(self.history))
            if index in self.selected_history_indices
        ]

        for item in self.history_view.get_children():
            self.history_view.delete(item)

        for index, result in enumerate(self.history):
            checkbox = "☑" if index in self.selected_history_indices else "☐"
            self.history_view.insert(
                "",
                tk.END,
                iid=str(index),
                values=(checkbox, result.function_name, "OK" if result.ok else "ERROR", f"{result.elapsed:.4f}"),
            )

        payloads = [self._result_payload(self.history[index]) for index in self.visible_history_indices]
        self._set_text(
            self.history_text,
            json.dumps(payloads, ensure_ascii=False, indent=2, default=str),
        )
        self.search_results()

    def search_results(self, _event: tk.Event | None = None) -> None:
        query = self.result_search_entry.get().strip()

        for item in self.search_matches.get_children():
            self.search_matches.delete(item)

        if not query:
            return

        folded_query = query.casefold()
        for index in self.visible_history_indices:
            result = self.history[index]
            searchable = result.value if result.ok else {
                "error": result.error,
                "traceback": result.traceback_text,
            }
            searchable_text = json.dumps(
                searchable,
                ensure_ascii=False,
                indent=2,
                default=str,
            )
            if folded_query not in searchable_text.casefold():
                continue

            match_position = searchable_text.casefold().find(folded_query)
            start = max(0, match_position - 30)
            end = min(len(searchable_text), match_position + len(query) + 30)
            snippet = searchable_text[start:end].replace("\n", " ").strip()
            self.search_matches.insert(
                "",
                tk.END,
                iid=str(index),
                values=(result.function_name, f"#{index + 1}", snippet),
            )

    def _show_search_match(self, _event: tk.Event | None = None) -> None:
        selection = self.search_matches.selection()
        if not selection:
            return

        index = int(selection[0])
        if index >= len(self.history):
            return

        self.history_view.selection_set(str(index))
        self.history_view.see(str(index))
        self._show_history_item()

    @staticmethod
    def _set_text(widget: tk.Text, value: str) -> None:
        widget.configure(state=tk.NORMAL)
        widget.delete("1.0", tk.END)
        widget.insert("1.0", value)
        widget.configure(state=tk.DISABLED)

    def clear_result(self) -> None:
        self._set_text(self.result_text, "")

    def copy_result(self) -> None:
        """Copy the current result or error text to the system clipboard."""

        value = self.result_text.get("1.0", tk.END).rstrip("\n")
        self.root.clipboard_clear()
        self.root.clipboard_append(value)
        self.root.update()
        self.status.configure(text="Result copied")

    def copy_history(self) -> None:
        """Copy the complete execution history to the system clipboard."""

        value = json.dumps(
            [self._result_payload(self.history[index]) for index in self.visible_history_indices],
            ensure_ascii=False,
            indent=2,
            default=str,
        )
        self.root.clipboard_clear()
        self.root.clipboard_append(value)
        self.root.update()
        self.status.configure(text="History copied")

    def close(self) -> None:
        self.executor.shutdown(wait=False, cancel_futures=True)
        self.root.destroy()


def launch(logger: logging.Logger | None = None) -> None:
    """Create and run the GUI event loop."""

    root = tk.Tk()
    DevToolApp(root, logger=logger)
    root.mainloop()
