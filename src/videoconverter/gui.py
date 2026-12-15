"""Minimal Tkinter front-end for batch conversion. Conversion runs in a worker thread."""

from __future__ import annotations

import queue
import threading
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

from videoconverter import __version__
from videoconverter.batch import JobResult, JobStatus, convert_batch
from videoconverter.models import Mode, Quality

QUALITY_LABELS = {
    "High (large files)": Quality.HIGH,
    "Balanced": Quality.BALANCED,
    "Small files": Quality.SMALL,
}
DEFAULT_QUALITY = "Balanced"


class App(ttk.Frame):
    POLL_MS = 100

    def __init__(self, master: tk.Tk) -> None:
        super().__init__(master, padding=12)
        self._events: queue.Queue[tuple[str, object, object]] = queue.Queue()
        self._cancel = threading.Event()
        self._sources: list[Path] = []
        self._total = 0

        self.dest_mode = tk.StringVar(value="same")
        self.folder_var = tk.StringVar()
        self.fast_var = tk.BooleanVar(value=True)
        self.quality_var = tk.StringVar(value=DEFAULT_QUALITY)
        self.status_var = tk.StringVar(value="Add .mov files to begin.")

        self._build()
        self._update_folder_widgets()
        self.pack(fill="both", expand=True)
        self.after(self.POLL_MS, self._poll)

    # ---- layout ---------------------------------------------------------------------------
    def _build(self) -> None:
        self.columnconfigure(0, weight=1)
        self.rowconfigure(0, weight=1)

        # file list
        list_frame = ttk.Frame(self)
        list_frame.grid(row=0, column=0, sticky="nsew")
        list_frame.columnconfigure(0, weight=1)
        list_frame.rowconfigure(0, weight=1)
        self.tree = ttk.Treeview(
            list_frame, columns=("file", "status", "details"), show="headings",
            height=8, selectmode="extended",
        )
        for column, title, width, stretch in (
            ("file", "File", 220, False), ("status", "Status", 90, False),
            ("details", "Result", 240, True),
        ):
            self.tree.heading(column, text=title, anchor="w")
            self.tree.column(column, width=width, stretch=stretch, anchor="w")
        scroll = ttk.Scrollbar(list_frame, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=scroll.set)
        self.tree.grid(row=0, column=0, sticky="nsew")
        scroll.grid(row=0, column=1, sticky="ns")

        list_buttons = ttk.Frame(self)
        list_buttons.grid(row=1, column=0, sticky="w", pady=(6, 10))
        self.add_btn = ttk.Button(list_buttons, text="Add files…", command=self._add_files)
        self.remove_btn = ttk.Button(list_buttons, text="Remove selected", command=self._remove)
        self.clear_btn = ttk.Button(list_buttons, text="Clear list", command=self._clear)
        for btn in (self.add_btn, self.remove_btn, self.clear_btn):
            btn.pack(side="left", padx=(0, 6))

        # options
        options = ttk.LabelFrame(self, text="Options", padding=8)
        options.grid(row=2, column=0, sticky="ew")
        options.columnconfigure(2, weight=1)

        ttk.Label(options, text="Save to").grid(row=0, column=0, sticky="w")
        self.same_radio = ttk.Radiobutton(
            options, text="Same folder as each video", value="same",
            variable=self.dest_mode, command=self._update_folder_widgets,
        )
        self.same_radio.grid(row=0, column=1, columnspan=3, sticky="w", padx=8)
        self.custom_radio = ttk.Radiobutton(
            options, text="This folder:", value="custom",
            variable=self.dest_mode, command=self._update_folder_widgets,
        )
        self.custom_radio.grid(row=1, column=1, sticky="w", padx=8)
        self.folder_entry = ttk.Entry(options, textvariable=self.folder_var)
        self.folder_entry.grid(row=1, column=2, sticky="ew")
        self.folder_btn = ttk.Button(options, text="Browse…", command=self._pick_folder)
        self.folder_btn.grid(row=1, column=3, padx=(6, 0))

        self.fast_check = ttk.Checkbutton(
            options, text="Fast mode: don't re-encode when not needed", variable=self.fast_var
        )
        self.fast_check.grid(row=2, column=0, columnspan=4, sticky="w", pady=(8, 0))
        ttk.Label(options, text="Quality when re-encoding").grid(
            row=3, column=0, columnspan=2, sticky="w", pady=(6, 0)
        )
        self.quality_box = ttk.Combobox(
            options, textvariable=self.quality_var, values=list(QUALITY_LABELS),
            state="readonly", width=20,
        )
        self.quality_box.grid(row=3, column=2, sticky="w", pady=(6, 0))

        # progress + actions
        self.progress = ttk.Progressbar(self, maximum=100)
        self.progress.grid(row=3, column=0, sticky="ew", pady=(12, 2))
        ttk.Label(self, textvariable=self.status_var).grid(row=4, column=0, sticky="w")

        actions = ttk.Frame(self)
        actions.grid(row=5, column=0, sticky="e", pady=(8, 0))
        self.cancel_btn = ttk.Button(actions, text="Cancel", command=self._cancel_run, state="disabled")
        self.cancel_btn.pack(side="left", padx=(0, 8))
        self.start_btn = ttk.Button(actions, text="Convert", command=self._start)
        self.start_btn.pack(side="left")

    # ---- file list ------------------------------------------------------------------------
    def _add_files(self) -> None:
        paths = filedialog.askopenfilenames(
            title="Select videos", filetypes=[("QuickTime video", "*.mov")]
        )
        known = {p.resolve() for p in self._sources}
        for raw in paths:
            path = Path(raw)
            if path.suffix.lower() == ".mov" and path.resolve() not in known:
                self._sources.append(path)
                known.add(path.resolve())
        self._refresh_tree()
        self.status_var.set(f"{len(self._sources)} file(s) ready." if self._sources else "")

    def _remove(self) -> None:
        drop = {int(iid) for iid in self.tree.selection()}
        self._sources = [p for i, p in enumerate(self._sources) if i not in drop]
        self._refresh_tree()

    def _clear(self) -> None:
        self._sources.clear()
        self._refresh_tree()
        self.progress["value"] = 0
        self.status_var.set("Add .mov files to begin.")

    def _refresh_tree(self) -> None:
        self.tree.delete(*self.tree.get_children())
        for index, path in enumerate(self._sources):
            self.tree.insert("", "end", iid=str(index), values=(path.name, "Waiting", str(path.parent)))

    def _pick_folder(self) -> None:
        folder = filedialog.askdirectory(title="Choose output folder")
        if folder:
            self.folder_var.set(folder)

    def _update_folder_widgets(self) -> None:
        state = "normal" if self.dest_mode.get() == "custom" else "disabled"
        self.folder_entry.config(state=state)
        self.folder_btn.config(state=state)

    # ---- running --------------------------------------------------------------------------
    def _start(self) -> None:
        if not self._sources:
            messagebox.showwarning("No files", "Add at least one .mov file first.")
            return
        output_dir: Path | None = None
        if self.dest_mode.get() == "custom":
            folder = self.folder_var.get().strip()
            if not folder:
                messagebox.showwarning("No folder", "Choose an output folder.")
                return
            output_dir = Path(folder)

        sources = list(self._sources)
        mode = Mode.FAST if self.fast_var.get() else Mode.REENCODE
        quality = QUALITY_LABELS[self.quality_var.get()]

        self._total = len(sources)
        self._cancel.clear()
        self._set_running(True)
        self.progress["value"] = 0
        self.status_var.set("Starting…")
        for index in range(self._total):
            self.tree.item(str(index), values=(sources[index].name, "Waiting", str(sources[index].parent)))

        threading.Thread(
            target=self._work, args=(sources, output_dir, mode, quality), daemon=True
        ).start()

    def _work(self, sources: list[Path], output_dir: Path | None, mode: Mode, quality: Quality) -> None:
        try:
            results = convert_batch(
                sources,
                output_dir,
                quality,
                mode=mode,
                on_file_start=lambda i, _p: self._events.put(("start", i, None)),
                on_file_progress=lambda i, f: self._events.put(("progress", i, f)),
                on_file_done=lambda i, job: self._events.put(("done", i, job)),
                cancel_event=self._cancel,
            )
            self._events.put(("finished", results, None))
        except Exception as exc:  # noqa: BLE001 - last resort so the UI never hangs
            self._events.put(("fatal", str(exc), None))

    def _cancel_run(self) -> None:
        self._cancel.set()
        self.status_var.set("Cancelling…")

    # ---- worker thread -> UI --------------------------------------------------------------
    def _poll(self) -> None:
        try:
            while True:
                self._handle(*self._events.get_nowait())
        except queue.Empty:
            pass
        self.after(self.POLL_MS, self._poll)

    def _set_row(self, index: int, status: str, details: str | None = None) -> None:
        iid = str(index)
        self.tree.set(iid, "status", status)
        if details is not None:
            self.tree.set(iid, "details", details)

    def _handle(self, kind: str, a: object, b: object) -> None:
        if kind == "start":
            index = int(a)  # type: ignore[call-overload]
            self._set_row(index, "Converting…")
            self.status_var.set(f"Converting file {index + 1} of {self._total}…")
        elif kind == "progress":
            index, fraction = int(a), float(b)  # type: ignore[call-overload, arg-type]
            self._set_row(index, f"{fraction * 100:.0f}%")
            self.progress["value"] = (index + fraction) / self._total * 100
        elif kind == "done":
            index, job = int(a), b  # type: ignore[call-overload]
            assert isinstance(job, JobResult)
            label = {JobStatus.DONE: "Done", JobStatus.FAILED: "Failed",
                     JobStatus.CANCELLED: "Cancelled"}[job.status]
            self._set_row(index, label, job.summary)
            self.progress["value"] = (index + 1) / self._total * 100
        elif kind == "finished":
            self._finish(a)  # type: ignore[arg-type]
        elif kind == "fatal":
            self._set_running(False)
            self.status_var.set("Conversion failed.")
            messagebox.showerror("Conversion failed", str(a))

    def _finish(self, results: list[JobResult]) -> None:
        self._set_running(False)
        done = sum(r.status is JobStatus.DONE for r in results)
        failed = sum(r.status is JobStatus.FAILED for r in results)
        for index in range(len(results), self._total):  # never started because of Cancel
            self._set_row(index, "Cancelled")
        if self._cancel.is_set():
            self.status_var.set(f"Cancelled. {done} converted.")
            return
        self.status_var.set(f"Finished: {done} converted, {failed} failed.")
        if failed:
            messagebox.showwarning(
                "Finished with errors",
                f"{done} converted, {failed} failed.\nSee the Result column for details.",
            )
        else:
            messagebox.showinfo("Finished", f"{done} file(s) converted.")

    def _set_running(self, running: bool) -> None:
        idle = "disabled" if running else "normal"
        for widget in (self.start_btn, self.add_btn, self.remove_btn, self.clear_btn,
                       self.same_radio, self.custom_radio, self.fast_check):
            widget.config(state=idle)
        self.quality_box.config(state="disabled" if running else "readonly")
        self.cancel_btn.config(state="normal" if running else "disabled")
        if not running:
            self._update_folder_widgets()
        else:
            self.folder_entry.config(state="disabled")
            self.folder_btn.config(state="disabled")


def run() -> None:
    root = tk.Tk()
    root.title(f"Video Converter {__version__}")
    root.minsize(620, 480)
    App(root)
    root.mainloop()
