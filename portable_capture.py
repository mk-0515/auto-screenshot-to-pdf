"""Shared UI and PDF capture loop for the macOS and Linux launchers."""

import os
import threading
import tkinter as tk
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from tempfile import TemporaryDirectory
from tkinter import filedialog, messagebox, ttk

import img2pdf
from PIL import Image, ImageTk


PAGE_KEYS = {"右矢印": "right", "左矢印": "left", "Page Down": "page_down", "Page Up": "page_up"}
PAGE_SETTLE_SECONDS = 1.0


class CaptureError(Exception):
    """An error that can be shown directly in the UI."""


@dataclass(frozen=True)
class Window:
    identifier: int
    title: str
    owner: str = ""
    pid: int = 0


@dataclass(frozen=True)
class Region:
    window_id: int
    frame_size: tuple[int, int]
    box: tuple[int, int, int, int]


def find_window(windows, keyword):
    keyword = keyword.strip().casefold()
    if not keyword:
        raise CaptureError("ビューアのウィンドウ名を入力してください。")
    candidates = [
        window for window in windows
        if window.pid != os.getpid()
        and (keyword in window.title.casefold() or keyword in window.owner.casefold())
    ]
    exact_titles = [window for window in candidates if window.title.casefold() == keyword]
    candidates = exact_titles or candidates
    if not candidates:
        raise CaptureError("対象ウィンドウが見つかりません。ビューアを開き、ウィンドウ名を確認してください。")
    if len(candidates) > 1:
        titles = "\n".join((window.title or window.owner) for window in candidates[:5])
        raise CaptureError(f"候補が複数あります。ウィンドウ名を絞ってください。\n\n{titles}")
    return candidates[0]


def crop_box(start, finish, preview_size, frame_size):
    width, height = preview_size
    frame_width, frame_height = frame_size
    left, right = sorted((start[0], finish[0]))
    top, bottom = sorted((start[1], finish[1]))
    left, right = max(0, left), min(width, right)
    top, bottom = max(0, top), min(height, bottom)
    if right - left < 3 or bottom - top < 3:
        return None
    return (
        round(left * frame_width / width),
        round(top * frame_height / height),
        round(right * frame_width / width),
        round(bottom * frame_height / height),
    )


def capture_pdf(desktop, keyword, region, page_key, page_count, destination, stop):
    if stop.is_set():
        return 0, ""
    target = find_window(desktop.list_windows(), keyword)
    if region is not None and target.identifier != region.window_id:
        raise CaptureError("対象ウィンドウが変わりました。範囲を選び直してください。")
    if stop.is_set():
        return 0, ""
    desktop.activate(target)
    if stop.wait(0.3):
        return 0, ""

    interruption = ""
    with TemporaryDirectory(prefix="screenshot-pdf-", dir=destination.parent) as directory:
        working_directory = Path(directory)
        images = []
        try:
            for page in range(1, page_count + 1):
                if stop.is_set():
                    break
                with desktop.capture(target) as frame:
                    if region is not None and frame.size != region.frame_size:
                        raise CaptureError("ウィンドウの大きさが変わりました。範囲を選び直してください。")
                    image = frame.crop(region.box) if region is not None else frame
                    try:
                        path = working_directory / f"{page:06d}.png"
                        with image.convert("RGBA") as rgba, Image.new("RGB", image.size, "white") as rgb:
                            with rgba.getchannel("A") as alpha:
                                rgb.paste(rgba, mask=alpha)
                            rgb.save(path)
                    finally:
                        if image is not frame:
                            image.close()
                images.append(str(path))
                if page == page_count or stop.is_set():
                    break
                desktop.turn_page(target, page_key)
                if stop.wait(PAGE_SETTLE_SECONDS):
                    break
        except CaptureError as error:
            if not images:
                raise
            interruption = str(error)

        if images:
            temporary_pdf = working_directory / "result.pdf"
            with temporary_pdf.open("wb") as stream:
                img2pdf.convert(images, outputstream=stream)
            temporary_pdf.replace(destination)
        return len(images), interruption


class CaptureApp:
    def __init__(self, root, desktop):
        self.root = root
        self.desktop = desktop
        self.executor = ThreadPoolExecutor(max_workers=1)
        self.region = None
        self.stop = threading.Event()
        self.busy = False
        self.capturing = False
        self.close_pending = False

        root.title("自動スクショPDF化")
        root.protocol("WM_DELETE_WINDOW", self.close)
        panel = ttk.Frame(root, padding=16)
        panel.grid(sticky="nsew")
        root.columnconfigure(0, weight=1)
        panel.columnconfigure(1, weight=1)

        self.keyword = tk.StringVar(value="Kindle")
        self.page_key = tk.StringVar(value="右矢印")
        self.page_count = tk.StringVar(value="10")
        self.region_label = tk.StringVar(value="ウィンドウ全体")
        self.status = tk.StringVar(value="ビューアを開いて、ウィンドウ名を入力してください。")
        self.add_field(panel, 0, "対象ウィンドウ名", ttk.Entry(panel, textvariable=self.keyword, width=38))
        self.add_field(panel, 1, "ページ送り", ttk.Combobox(
            panel, values=tuple(PAGE_KEYS), textvariable=self.page_key, state="readonly",
        ))
        self.add_field(panel, 2, "撮影枚数", ttk.Entry(panel, textvariable=self.page_count))
        self.add_field(panel, 3, "撮影範囲", ttk.Label(panel, textvariable=self.region_label))

        actions = ttk.Frame(panel)
        actions.grid(row=4, column=0, columnspan=2, sticky="w", pady=(10, 4))
        self.region_button = ttk.Button(actions, text="範囲を選択", command=self.select_region)
        self.clear_button = ttk.Button(actions, text="範囲を解除", command=self.clear_region)
        self.start_button = ttk.Button(actions, text="実行", command=self.start)
        self.stop_button = ttk.Button(actions, text="停止してPDF化", command=self.request_stop, state="disabled")
        for button in (self.region_button, self.clear_button, self.start_button, self.stop_button):
            button.pack(side="left", padx=(0, 6))
        ttk.Label(panel, textvariable=self.status, wraplength=460).grid(
            row=5, column=0, columnspan=2, sticky="w", pady=(6, 0),
        )
        self.keyword.trace_add("write", self.clear_region)

    @staticmethod
    def add_field(panel, row, label, field):
        ttk.Label(panel, text=label).grid(row=row, column=0, sticky="w", padx=(0, 10), pady=4)
        field.grid(row=row, column=1, sticky="ew", pady=4)

    def clear_region(self, *_):
        self.region = None
        self.region_label.set("ウィンドウ全体")

    def run_job(self, job, finished, capturing=False):
        self.busy = True
        self.capturing = capturing
        self.refresh_buttons()
        future = self.executor.submit(job)
        self.root.after(60, self.poll_job, future, finished)

    def poll_job(self, future, finished):
        if not future.done():
            self.root.after(60, self.poll_job, future, finished)
            return
        self.busy = self.capturing = False
        self.refresh_buttons()
        try:
            result = future.result()
            if not self.close_pending:
                finished(result)
        except Exception as error:
            self.status.set("処理を停止しました。")
            messagebox.showerror("処理エラー", str(error), parent=self.root)
        finally:
            if self.close_pending:
                self.close()

    def refresh_buttons(self):
        state = "disabled" if self.busy else "normal"
        for button in (self.region_button, self.clear_button, self.start_button):
            button.configure(state=state)
        self.stop_button.configure(state="normal" if self.capturing and not self.stop.is_set() else "disabled")

    def select_region(self):
        keyword = self.keyword.get()
        self.status.set("ビューアを探し、範囲選択用の画像を取得しています…")

        def preview_frame():
            window = find_window(self.desktop.list_windows(), keyword)
            self.desktop.activate(window)
            return window, self.desktop.capture(window)

        self.run_job(preview_frame, lambda result: self.show_preview(keyword, *result))

    def show_preview(self, keyword, window, frame):
        if self.keyword.get() != keyword:
            frame.close()
            self.status.set("ウィンドウ名が変わりました。範囲を選び直してください。")
            return
        frame_size = frame.size
        with frame:
            frame.thumbnail((max(1, self.root.winfo_screenwidth() - 100), max(1, self.root.winfo_screenheight() - 140)))
            width, height = frame.size
            photo = ImageTk.PhotoImage(frame, master=self.root)
        popup = tk.Toplevel(self.root)
        popup.title("ドラッグで撮影範囲を選択")
        popup.transient(self.root)
        canvas = tk.Canvas(popup, width=width, height=height, highlightthickness=0, cursor="crosshair")
        canvas.pack()
        canvas.create_image(0, 0, image=photo, anchor="nw")
        canvas.preview_image = photo
        start = (0, 0)
        outline = canvas.create_rectangle(0, 0, 0, 0, outline="#ff4141", width=2)
        self.status.set("プレビュー上で撮影範囲をドラッグしてください。")

        def begin(event):
            nonlocal start
            start = event.x, event.y
            canvas.coords(outline, *start, *start)

        def move(event):
            canvas.coords(outline, *start, event.x, event.y)

        def close_preview():
            popup.destroy()
            self.status.set("撮影できます。")

        def finish(event):
            box = crop_box(start, (event.x, event.y), (width, height), frame_size)
            if box is None:
                return
            self.region = Region(window.identifier, frame_size, box)
            self.region_label.set(f"{box[2] - box[0]} × {box[3] - box[1]} px")
            close_preview()

        canvas.bind("<Button-1>", begin)
        canvas.bind("<B1-Motion>", move)
        canvas.bind("<ButtonRelease-1>", finish)
        popup.protocol("WM_DELETE_WINDOW", close_preview)
        popup.bind("<Escape>", lambda _: close_preview())
        popup.wait_visibility()
        popup.grab_set()
        popup.lift()
        popup.focus_force()

    def start(self):
        keyword = self.keyword.get().strip()
        try:
            count = int(self.page_count.get())
        except ValueError:
            count = 0
        if not keyword or count < 1:
            messagebox.showerror("入力エラー", "対象ウィンドウ名と、1以上の撮影枚数を指定してください。", parent=self.root)
            return
        filename = filedialog.asksaveasfilename(
            parent=self.root, defaultextension=".pdf", filetypes=[("PDF", "*.pdf")],
            initialfile=f"スクショ_{datetime.now():%Y%m%d_%H%M%S}.pdf",
        )
        if not filename:
            return
        destination = Path(filename)
        region = self.region
        key = PAGE_KEYS[self.page_key.get()]
        self.stop.clear()
        self.status.set("撮影中です。完了後にPDFを保存します。")
        self.run_job(
            lambda: capture_pdf(self.desktop, keyword, region, key, count, destination, self.stop),
            lambda result: self.capture_finished(destination, *result),
            capturing=True,
        )

    def capture_finished(self, destination, page_count, interruption):
        self.status.set(f"{page_count}枚を保存しました。 {destination.name}" if page_count else "撮影を停止しました。")
        if interruption:
            messagebox.showwarning("撮影を中断しました", f"{interruption}\n\n撮影済みの{page_count}枚をPDFに保存しました。", parent=self.root)

    def request_stop(self):
        self.stop.set()
        self.status.set("撮影を停止してPDFを作成しています…")
        self.refresh_buttons()

    def close(self):
        if self.busy:
            self.close_pending = True
            if self.capturing:
                self.request_stop()
            return
        self.executor.shutdown(wait=False)
        self.root.destroy()


def run_app(desktop):
    root = tk.Tk()
    CaptureApp(root, desktop)
    root.mainloop()
