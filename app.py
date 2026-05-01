import threading
import tkinter as tk
from tkinter import filedialog, colorchooser
from pathlib import Path

import customtkinter as ctk
from tkinterdnd2 import TkinterDnD, DND_FILES

from processor import run_conversion, get_output_path

VIDEO_EXTENSIONS = (
    ('影片檔案', '*.mp4 *.mov *.avi *.mkv *.wmv *.m4v *.flv'),
    ('所有檔案', '*.*'),
)

DEFAULT_BG_COLOR = '#000000'


class FileRow(ctk.CTkFrame):
    def __init__(self, master, filename: str, **kwargs):
        super().__init__(master, **kwargs)
        self.grid_columnconfigure(1, weight=1)

        self.label = ctk.CTkLabel(self, text=filename, anchor='w', width=200)
        self.label.grid(row=0, column=0, padx=(8, 4), pady=4, sticky='w')

        self.progress = ctk.CTkProgressBar(self)
        self.progress.set(0)
        self.progress.grid(row=0, column=1, padx=(4, 4), pady=4, sticky='ew')

        self.status = ctk.CTkLabel(self, text='等待中', width=60, anchor='e')
        self.status.grid(row=0, column=2, padx=(4, 8), pady=4, sticky='e')

    def set_progress(self, value: float):
        self.progress.set(value)

    def set_status(self, text: str):
        self.status.configure(text=text)


class App(ctk.CTk, TkinterDnD.DnDWrapper):
    def __init__(self):
        super().__init__()
        self.TkdndVersion = TkinterDnD._require(self)
        self.title('影片 1:1 Resize 工具')
        self.geometry('640x520')
        self.resizable(True, True)
        self.minsize(500, 400)

        self._bg_color = DEFAULT_BG_COLOR
        self._selected_files: list[str] = []
        self._stop_flag = False
        self._running = False

        self._build_ui()
        self._try_enable_dnd()

    def _build_ui(self):
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(2, weight=1)

        # Title
        ctk.CTkLabel(
            self, text='影片 1:1 Resize 工具',
            font=ctk.CTkFont(size=20, weight='bold')
        ).grid(row=0, column=0, pady=(16, 0))

        # Drop / select area
        self._drop_frame = ctk.CTkFrame(self, height=80, corner_radius=10, border_width=2)
        self._drop_frame.grid(row=1, column=0, padx=16, pady=(12, 0), sticky='ew')
        self._drop_frame.grid_propagate(False)
        self._drop_frame.grid_columnconfigure(0, weight=1)
        self._drop_frame.grid_rowconfigure(0, weight=1)

        self._drop_label = ctk.CTkLabel(
            self._drop_frame,
            text='拖曳影片到這裡，或點擊選擇檔案',
            font=ctk.CTkFont(size=13),
            cursor='hand2'
        )
        self._drop_label.grid(row=0, column=0)
        self._drop_label.bind('<Button-1>', lambda e: self._pick_files())
        self._drop_frame.bind('<Button-1>', lambda e: self._pick_files())

        # File list
        self._file_list_frame = ctk.CTkScrollableFrame(self, label_text='已選擇的檔案')
        self._file_list_frame.grid(row=2, column=0, padx=16, pady=(8, 0), sticky='nsew')
        self._file_list_frame.grid_columnconfigure(0, weight=1)

        # Color + controls row
        ctrl_frame = ctk.CTkFrame(self, fg_color='transparent')
        ctrl_frame.grid(row=3, column=0, padx=16, pady=(10, 0), sticky='ew')
        ctrl_frame.grid_columnconfigure(1, weight=1)

        ctk.CTkLabel(ctrl_frame, text='背景顏色：').grid(row=0, column=0, padx=(0, 6))

        self._color_swatch = ctk.CTkLabel(
            ctrl_frame, text='  ', width=28, height=28,
            corner_radius=4, fg_color=self._bg_color
        )
        self._color_swatch.grid(row=0, column=1, sticky='w')

        ctk.CTkButton(
            ctrl_frame, text='選擇顏色', width=90,
            command=self._pick_color
        ).grid(row=0, column=2, padx=(6, 12))

        self._clear_btn = ctk.CTkButton(
            ctrl_frame, text='清除佇列', width=90,
            fg_color='gray35', hover_color='gray25',
            command=self._clear_queue
        )
        self._clear_btn.grid(row=0, column=3, padx=(0, 8))

        self._action_btn = ctk.CTkButton(
            ctrl_frame, text='開始轉換', width=110,
            command=self._toggle_conversion
        )
        self._action_btn.grid(row=0, column=4)

        # Status bar
        self._status_label = ctk.CTkLabel(
            self, text='尚未選擇檔案', anchor='w',
            font=ctk.CTkFont(size=12)
        )
        self._status_label.grid(row=4, column=0, padx=16, pady=(6, 12), sticky='ew')

        self._file_rows: dict[str, FileRow] = {}

    def _try_enable_dnd(self):
        try:
            from tkinterdnd2 import DND_FILES
            self._drop_frame.drop_target_register(DND_FILES)
            self._drop_frame.dnd_bind('<<Drop>>', self._on_drop)
            self._drop_label.drop_target_register(DND_FILES)
            self._drop_label.dnd_bind('<<Drop>>', self._on_drop)
        except Exception:
            pass

    def _on_drop(self, event):
        raw = event.data
        paths = self.tk.splitlist(raw)
        self._add_files(list(paths))

    def _pick_files(self):
        paths = filedialog.askopenfilenames(filetypes=VIDEO_EXTENSIONS)
        if paths:
            self._add_files(list(paths))

    def _add_files(self, paths: list[str]):
        for p in paths:
            if p not in self._selected_files:
                self._selected_files.append(p)
                row = FileRow(self._file_list_frame, Path(p).name)
                row.grid(sticky='ew', pady=2)
                self._file_list_frame.grid_columnconfigure(0, weight=1)
                self._file_rows[p] = row
        count = len(self._selected_files)
        self._status_label.configure(text=f'已選擇 {count} 個檔案')

    def _clear_queue(self):
        if self._running:
            return
        for row in self._file_rows.values():
            row.destroy()
        self._selected_files.clear()
        self._file_rows.clear()
        self._status_label.configure(text='佇列已清除')

    def _pick_color(self):
        result = colorchooser.askcolor(color=self._bg_color, title='選擇背景顏色')
        if result and result[1]:
            self._bg_color = result[1]
            self._color_swatch.configure(fg_color=self._bg_color)

    def _toggle_conversion(self):
        if self._running:
            self._stop_flag = True
            self._action_btn.configure(text='停止中…', state='disabled')
        else:
            if not self._selected_files:
                self._status_label.configure(text='請先選擇影片檔案')
                return
            self._start_conversion()

    def _start_conversion(self):
        self._running = True
        self._stop_flag = False
        self._action_btn.configure(text='停止')
        self._clear_btn.configure(state='disabled')
        total = len(self._selected_files)
        completed = 0

        def worker():
            nonlocal completed
            for path in self._selected_files:
                if self._stop_flag:
                    break
                row = self._file_rows.get(path)
                output = get_output_path(path)
                name = Path(path).name

                self.after(0, lambda r=row: r.set_status('轉換中'))

                def make_progress_cb(r):
                    def cb(value):
                        self.after(0, lambda: r.set_progress(value))
                    return cb

                ok = run_conversion(
                    path, output, self._bg_color,
                    progress_callback=make_progress_cb(row),
                    stop_flag=lambda: self._stop_flag
                )

                if ok:
                    completed += 1
                    self.after(0, lambda r=row: r.set_status('完成'))
                    self.after(0, lambda n=name, c=completed, t=total:
                        self._status_label.configure(
                            text=f'{c} / {t} 完成　最新：{n}_1x1 已儲存'
                        )
                    )
                else:
                    self.after(0, lambda r=row: r.set_status('失敗' if not self._stop_flag else '已停止'))

            self.after(0, self._on_done, completed, total)

        threading.Thread(target=worker, daemon=True).start()

    def _on_done(self, completed: int, total: int):
        self._running = False
        self._stop_flag = False
        self._action_btn.configure(text='開始轉換', state='normal')
        self._clear_btn.configure(state='normal')
        if completed == total:
            self._status_label.configure(text=f'全部完成！共轉換 {completed} 個檔案')
        else:
            self._status_label.configure(text=f'已停止。完成 {completed} / {total} 個')
