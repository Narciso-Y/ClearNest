from __future__ import annotations

import queue
import threading
import tkinter as tk
from datetime import datetime
from pathlib import Path
from tkinter import messagebox, ttk

from .engine import CleanResult, ScanResult, clean_results, default_targets, format_size, scan_targets


class ClearNestApp(tk.Tk):
    BG = "#f5f7fb"
    CARD = "#ffffff"
    TEXT = "#172033"
    MUTED = "#667085"
    BLUE = "#246bfd"

    def __init__(self) -> None:
        super().__init__()
        self.title("ClearNest 缓存清理")
        self.geometry("880x620")
        self.minsize(760, 520)
        self.configure(bg=self.BG)
        self.targets = default_targets()
        self.results: dict[str, ScanResult] = {}
        self.selected = {target.key: tk.BooleanVar(value=True) for target in self.targets}
        self.events: queue.Queue[tuple[str, object]] = queue.Queue()
        self.busy = False
        self._build_styles()
        self._build_ui()
        self.after(100, self._poll_events)

    def _build_styles(self) -> None:
        style = ttk.Style(self)
        style.theme_use("clam")
        style.configure("Card.TFrame", background=self.CARD)
        style.configure("Title.TLabel", background=self.BG, foreground=self.TEXT, font=("Microsoft YaHei UI", 22, "bold"))
        style.configure("Sub.TLabel", background=self.BG, foreground=self.MUTED, font=("Microsoft YaHei UI", 10))
        style.configure("Card.TLabel", background=self.CARD, foreground=self.TEXT, font=("Microsoft YaHei UI", 10))
        style.configure("Muted.TLabel", background=self.CARD, foreground=self.MUTED, font=("Microsoft YaHei UI", 9))
        style.configure("Accent.TButton", font=("Microsoft YaHei UI", 10, "bold"), foreground="white", background=self.BLUE, padding=(18, 9))
        style.map("Accent.TButton", background=[("active", "#175cd3"), ("disabled", "#98a2b3")])
        style.configure("TButton", font=("Microsoft YaHei UI", 10), padding=(16, 9))
        style.configure("TCheckbutton", background=self.CARD)

    def _build_ui(self) -> None:
        header = tk.Frame(self, bg=self.BG)
        header.pack(fill="x", padx=36, pady=(28, 18))
        ttk.Label(header, text="ClearNest", style="Title.TLabel").pack(anchor="w")
        ttk.Label(header, text="看清空间去向，再安全地清理。", style="Sub.TLabel").pack(anchor="w", pady=(3, 0))

        card = ttk.Frame(self, style="Card.TFrame", padding=22)
        card.pack(fill="both", expand=True, padx=36, pady=(0, 18))
        top = ttk.Frame(card, style="Card.TFrame")
        top.pack(fill="x")
        ttk.Label(top, text="可清理项目", style="Card.TLabel", font=("Microsoft YaHei UI", 12, "bold")).pack(side="left")
        self.summary = ttk.Label(top, text="尚未扫描", style="Muted.TLabel")
        self.summary.pack(side="right")

        self.rows = ttk.Frame(card, style="Card.TFrame")
        self.rows.pack(fill="both", expand=True, pady=(14, 10))
        self.size_labels: dict[str, ttk.Label] = {}
        for index, target in enumerate(self.targets):
            row = ttk.Frame(self.rows, style="Card.TFrame", padding=(4, 11))
            row.grid(row=index * 2, column=0, sticky="ew")
            row.columnconfigure(1, weight=1)
            check = ttk.Checkbutton(row, variable=self.selected[target.key])
            check.grid(row=0, column=0, rowspan=2, padx=(0, 10))
            ttk.Label(row, text=target.name, style="Card.TLabel", font=("Microsoft YaHei UI", 10, "bold")).grid(row=0, column=1, sticky="w")
            ttk.Label(row, text=target.description, style="Muted.TLabel").grid(row=1, column=1, sticky="w", pady=(2, 0))
            size = ttk.Label(row, text="—", style="Card.TLabel", font=("Microsoft YaHei UI", 10, "bold"))
            size.grid(row=0, column=2, rowspan=2, padx=(15, 4))
            self.size_labels[target.key] = size
            if index < len(self.targets) - 1:
                ttk.Separator(self.rows).grid(row=index * 2 + 1, column=0, sticky="ew")
        self.rows.columnconfigure(0, weight=1)

        self.progress = ttk.Progressbar(card, mode="indeterminate")
        self.progress.pack(fill="x", pady=(5, 8))
        self.status = ttk.Label(card, text="准备就绪", style="Muted.TLabel")
        self.status.pack(anchor="w")

        footer = tk.Frame(self, bg=self.BG)
        footer.pack(fill="x", padx=36, pady=(0, 28))
        self.log_button = ttk.Button(footer, text="查看日志", command=self._show_log)
        self.log_button.pack(side="left")
        self.clean_button = ttk.Button(footer, text="清理所选", style="Accent.TButton", command=self._confirm_clean, state="disabled")
        self.clean_button.pack(side="right")
        self.scan_button = ttk.Button(footer, text="开始扫描", command=self._start_scan)
        self.scan_button.pack(side="right", padx=(0, 10))

    @property
    def log_path(self) -> Path:
        return Path.home() / ".clearnest" / "clearnest.log"

    def _set_busy(self, busy: bool, text: str) -> None:
        self.busy = busy
        self.status.configure(text=text)
        self.scan_button.configure(state="disabled" if busy else "normal")
        self.clean_button.configure(state="disabled" if busy or not self.results else "normal")
        if busy:
            self.progress.start(12)
        else:
            self.progress.stop()

    def _start_scan(self) -> None:
        if self.busy:
            return
        chosen = [target for target in self.targets if self.selected[target.key].get()]
        if not chosen:
            messagebox.showinfo("请选择项目", "请至少选择一个清理项目。")
            return
        self.results.clear()
        for label in self.size_labels.values():
            label.configure(text="—")
        self._set_busy(True, "正在扫描，请稍候…")
        threading.Thread(target=self._scan_worker, args=(chosen,), daemon=True).start()

    def _scan_worker(self, targets: list) -> None:
        try:
            results = scan_targets(targets)
            self.events.put(("scan_done", results))
        except Exception as exc:  # keep worker failures visible to the user
            self.events.put(("error", str(exc)))

    def _confirm_clean(self) -> None:
        chosen = [result for key, result in self.results.items() if self.selected[key].get()]
        total = sum(result.total_size for result in chosen)
        count = sum(len(result.entries) for result in chosen)
        if not count:
            messagebox.showinfo("无需清理", "所选项目中没有可清理文件。")
            return
        if not messagebox.askyesno("确认清理", f"将永久删除 {count} 个缓存文件，预计释放 {format_size(total)}。\n\n是否继续？"):
            return
        self._set_busy(True, "正在清理…")
        threading.Thread(target=self._clean_worker, args=(chosen,), daemon=True).start()

    def _clean_worker(self, results: list[ScanResult]) -> None:
        try:
            outcome = clean_results(results)
            self._write_log(outcome)
            self.events.put(("clean_done", outcome))
        except Exception as exc:
            self.events.put(("error", str(exc)))

    def _write_log(self, result: CleanResult) -> None:
        self.log_path.parent.mkdir(parents=True, exist_ok=True)
        with self.log_path.open("a", encoding="utf-8") as log:
            log.write(f"[{datetime.now():%Y-%m-%d %H:%M:%S}] 删除 {result.deleted_files} 个文件，释放 {format_size(result.freed_bytes)}，失败 {len(result.failed)}\n")
            for path, reason in result.failed:
                log.write(f"  失败: {path} | {reason}\n")

    def _poll_events(self) -> None:
        try:
            while True:
                kind, payload = self.events.get_nowait()
                if kind == "scan_done":
                    results = payload
                    self.results = {result.target.key: result for result in results}  # type: ignore[union-attr]
                    total = 0
                    count = 0
                    inaccessible = 0
                    for result in results:  # type: ignore[union-attr]
                        self.size_labels[result.target.key].configure(text=format_size(result.total_size))
                        total += result.total_size
                        count += len(result.entries)
                        inaccessible += result.inaccessible
                    self.summary.configure(text=f"{count} 个文件 · {format_size(total)}")
                    suffix = f"，{inaccessible} 项无法访问" if inaccessible else ""
                    self._set_busy(False, f"扫描完成{suffix}")
                elif kind == "clean_done":
                    result = payload
                    self.results.clear()
                    self.summary.configure(text=f"已释放 {format_size(result.freed_bytes)}")  # type: ignore[union-attr]
                    self._set_busy(False, "清理完成")
                    messagebox.showinfo("清理完成", f"已删除 {result.deleted_files} 个文件\n释放空间 {format_size(result.freed_bytes)}\n失败 {len(result.failed)} 项")  # type: ignore[union-attr]
                elif kind == "error":
                    self._set_busy(False, "操作失败")
                    messagebox.showerror("ClearNest", str(payload))
        except queue.Empty:
            pass
        self.after(100, self._poll_events)

    def _show_log(self) -> None:
        if not self.log_path.exists():
            messagebox.showinfo("操作日志", "还没有清理记录。")
            return
        window = tk.Toplevel(self)
        window.title("ClearNest 操作日志")
        window.geometry("720x400")
        text = tk.Text(window, wrap="none", font=("Consolas", 9), padx=12, pady=12)
        text.pack(fill="both", expand=True)
        text.insert("1.0", self.log_path.read_text(encoding="utf-8"))
        text.configure(state="disabled")


def main() -> None:
    ClearNestApp().mainloop()


if __name__ == "__main__":
    main()
