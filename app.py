import json
import subprocess
import threading
import tkinter as tk
from tkinter import filedialog, messagebox
from pathlib import Path
import ctypes
import tkinter.font as tkfont  # ← 上のimportに追加

import keyboard

# DPI awareにする（論理座標で動作）
try:
    ctypes.windll.shcore.SetProcessDpiAwareness(1)  # PROCESS_PER_MONITOR_DPI_AWARE
except Exception:
    pass  # 失敗しても続行

BASE_DIR = Path(__file__).resolve().parent
CONFIG_PATH = BASE_DIR / "config.json"
WORKER_PATH = BASE_DIR / "capture_worker.py"

worker_process = None
is_stopping = False


def load_config():
    if CONFIG_PATH.exists():
        try:
            return json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
        except Exception:
            pass
    return {
        "pdf_name": "Output_Book",
        "page_key": "Right",
        "interval_sec": "2.0",
        "save_dir": str(BASE_DIR.parent / "KindlePDF"),
        "window_title": "Kindle",
        "max_pages": "",
        "use_region": False,
        "capture_region": None,
    }


def save_config(data: dict):
    CONFIG_PATH.write_text(
        json.dumps(data, ensure_ascii=False, indent=2),
        encoding="utf-8"
    )


def choose_folder():
    folder = filedialog.askdirectory()
    if folder:
        save_dir_var.set(folder)


def format_region_text(region):
    if not region:
        return "範囲: 未設定"
    return f"範囲: x={region['x']}, y={region['y']}, w={region['width']}, h={region['height']}"


def update_region_label():
    region_label_var.set(format_region_text(selected_region))


def choose_region():
    global selected_region

    selector = tk.Toplevel(root)
    selector.attributes("-fullscreen", True)
    selector.attributes("-alpha", 0.25)
    selector.configure(bg="black")
    selector.attributes("-topmost", True)
    selector.title("範囲選択")

    canvas = tk.Canvas(selector, cursor="cross", bg="black", highlightthickness=0)
    canvas.pack(fill="both", expand=True)

    start_x = 0
    start_y = 0
    rect_id = None

    def on_press(event):
        nonlocal start_x, start_y, rect_id
        start_x = event.x
        start_y = event.y
        if rect_id is not None:
            canvas.delete(rect_id)
        rect_id = canvas.create_rectangle(
            start_x, start_y, start_x, start_y,
            outline="red", width=2
        )

    def on_drag(event):
        nonlocal rect_id
        if rect_id is not None:
            canvas.coords(rect_id, start_x, start_y, event.x, event.y)

    def on_release(event):
        global selected_region
        x1 = min(start_x, event.x)
        y1 = min(start_y, event.y)
        x2 = max(start_x, event.x)
        y2 = max(start_y, event.y)

        width = x2 - x1
        height = y2 - y1

        selector.destroy()

        if width < 10 or height < 10:
            messagebox.showwarning("範囲選択", "範囲が小さすぎます。もう一度選択してください。")
            return

        selected_region = {
            "x": int(x1),
            "y": int(y1),
            "width": int(width),
            "height": int(height),
        }
        use_region_var.set(True)
        update_region_label()

    def on_escape(event=None):
        selector.destroy()

    canvas.bind("<ButtonPress-1>", on_press)
    canvas.bind("<B1-Motion>", on_drag)
    canvas.bind("<ButtonRelease-1>", on_release)
    selector.bind("<Escape>", on_escape)

    selector.focus_force()
    selector.grab_set()


def clear_region():
    global selected_region
    selected_region = None
    use_region_var.set(False)
    update_region_label()


def collect_config():
    pdf_name = pdf_name_var.get().strip()
    page_key = page_key_var.get().strip()
    interval_sec = interval_var.get().strip()
    save_dir = save_dir_var.get().strip()
    window_title = window_title_var.get().strip()
    max_pages = max_pages_var.get().strip()
    use_region = bool(use_region_var.get())

    if not pdf_name:
        raise ValueError("PDF名を入力してください。")

    if not save_dir:
        raise ValueError("保存先フォルダを指定してください。")

    if not window_title:
        raise ValueError("対象ウィンドウ名を入力してください。")

    try:
        interval = float(interval_sec)
        if interval <= 0:
            raise ValueError
    except ValueError:
        raise ValueError("待機時間は 0 より大きい数字で入力してください。")

    if max_pages:
        try:
            pages = int(max_pages)
            if pages <= 0:
                raise ValueError
        except ValueError:
            raise ValueError("ページ数指定は 1 以上の整数で入力してください。")

    if use_region and not selected_region:
        raise ValueError("範囲指定を使う場合は、先に『範囲を選択』を押してください。")

    return {
        "pdf_name": pdf_name,
        "page_key": page_key,
        "interval_sec": interval_sec,
        "save_dir": save_dir,
        "window_title": window_title,
        "max_pages": max_pages,
        "use_region": use_region,
        "capture_region": selected_region if use_region else None,
    }


def start_capture():
    global worker_process, is_stopping

    if worker_process is not None and worker_process.poll() is None:
        messagebox.showinfo("実行中", "すでに実行中です。")
        return

    is_stopping = False

    try:
        config = collect_config()
        save_config(config)
    except ValueError as e:
        messagebox.showerror("入力エラー", str(e))
        return

    try:
        worker_process = subprocess.Popen(
            ["python", str(WORKER_PATH), "start"],
            cwd=str(BASE_DIR),
            creationflags=subprocess.CREATE_NEW_CONSOLE,
        )

        if config["max_pages"]:
            status_var.set(
                f"実行中: 本文を一回クリックしてください / {config['max_pages']}回で自動終了"
            )
        else:
            status_var.set(
                "実行中: 対象ビューア本文を一回クリックしてください / F10で停止"
            )

    except Exception as e:
        messagebox.showerror("起動エラー", str(e))


def reset_stopping_flag():
    global is_stopping
    is_stopping = False


def stop_capture(show_message=True):
    global is_stopping

    if is_stopping:
        return

    is_stopping = True

    try:
        subprocess.run(
            ["python", str(WORKER_PATH), "stop"],
            cwd=str(BASE_DIR),
            check=False,
            creationflags=subprocess.CREATE_NEW_CONSOLE,
        )
        status_var.set("停止指示を送りました。PDF化中です")
        if show_message:
            messagebox.showinfo("停止", "停止してPDF化を開始しました。")
    except Exception as e:
        if show_message:
            messagebox.showerror("停止エラー", str(e))
    finally:
        root.after(3000, reset_stopping_flag)


def on_f10_pressed():
    root.after(0, lambda: stop_capture(show_message=False))


def on_f9_pressed():
    root.after(0, start_capture)


def start_hotkey_listener():
    keyboard.add_hotkey("f10", on_f10_pressed)
    keyboard.add_hotkey("f9", on_f9_pressed)
    keyboard.wait()


config = load_config()

selected_region = config.get("capture_region")
if not isinstance(selected_region, dict):
    selected_region = None

root = tk.Tk()
root.tk.call("tk", "scaling", 1.3)
root.title("自動スクリーンショットツール")
root.geometry("1000x820")
root.resizable(False, False)


root.tk.call("tk", "scaling", 1.3)

# 👇ここ追加
default_font = tkfont.nametofont("TkDefaultFont")
default_font.configure(size=12)

text_font = tkfont.nametofont("TkTextFont")
text_font.configure(size=12)

fixed_font = tkfont.nametofont("TkFixedFont")
fixed_font.configure(size=12)
# 👆ここまで

root.title("自動スクリーンショットツール")
root.geometry("1000x820")


main = tk.Frame(root, padx=18, pady=18)
main.pack(fill="both", expand=True)

tk.Label(
    main,
    text="自動スクリーンショットツール",
    font=("", 20, "bold")
).grid(row=0, column=0, columnspan=3, sticky="w", pady=(0, 20))

tk.Label(main, text="PDF名").grid(row=1, column=0, sticky="w", pady=8)
pdf_name_var = tk.StringVar(value=config["pdf_name"])
tk.Entry(main, textvariable=pdf_name_var, width=42).grid(
    row=1, column=1, columnspan=2, sticky="we", pady=8
)

tk.Label(main, text="ページ送り方向").grid(row=2, column=0, sticky="w", pady=8)
page_key_var = tk.StringVar(value=config["page_key"])
dir_frame = tk.Frame(main)
dir_frame.grid(row=2, column=1, columnspan=2, sticky="w", pady=8)
tk.Radiobutton(dir_frame, text="左", variable=page_key_var, value="Left").pack(side="left", padx=(0, 16))
tk.Radiobutton(dir_frame, text="右", variable=page_key_var, value="Right").pack(side="left")

tk.Label(main, text="待機時間(秒)").grid(row=3, column=0, sticky="w", pady=8)
interval_var = tk.StringVar(value=config["interval_sec"])
tk.Entry(main, textvariable=interval_var, width=14).grid(row=3, column=1, sticky="w", pady=8)

tk.Label(main, text="対象ウィンドウ名").grid(row=4, column=0, sticky="w", pady=8)
window_title_var = tk.StringVar(value=config["window_title"])
tk.Entry(main, textvariable=window_title_var, width=42).grid(
    row=4, column=1, columnspan=2, sticky="we", pady=8
)

tk.Label(
    main,
    text="例: Kindle / Chrome / Edge（部分一致OK）",
    fg="gray30"
).grid(row=5, column=1, columnspan=2, sticky="w", pady=(0, 8))

tk.Label(main, text="保存先").grid(row=6, column=0, sticky="w", pady=8)
save_dir_var = tk.StringVar(value=config["save_dir"])
tk.Entry(main, textvariable=save_dir_var, width=34).grid(
    row=6, column=1, sticky="we", pady=8
)
tk.Button(main, text="選択...", command=choose_folder, width=10).grid(
    row=6, column=2, sticky="e", pady=8
)

# 範囲指定UI
use_region_var = tk.BooleanVar(value=bool(config.get("use_region", False)))
tk.Checkbutton(main, text="範囲指定を使う", variable=use_region_var).grid(
    row=7, column=0, sticky="w", pady=8
)

region_btn_frame = tk.Frame(main)
region_btn_frame.grid(row=7, column=1, columnspan=2, sticky="w", pady=8)

tk.Button(region_btn_frame, text="範囲を選択", command=choose_region, width=12).pack(side="left", padx=(0, 8))
tk.Button(region_btn_frame, text="クリア", command=clear_region, width=10).pack(side="left")

region_label_var = tk.StringVar()
update_region_label()
tk.Label(main, textvariable=region_label_var, fg="gray30").grid(
    row=8, column=1, columnspan=2, sticky="w", pady=(0, 8)
)

tk.Label(main, text="ページ数指定").grid(row=9, column=0, sticky="w", pady=8)
max_pages_var = tk.StringVar(value=config.get("max_pages", ""))
tk.Entry(main, textvariable=max_pages_var, width=14).grid(row=9, column=1, sticky="w", pady=8)
tk.Label(main, text="空欄ならF10終了 / 例: 見開き88pなら46", fg="gray30").grid(
    row=9, column=2, sticky="w", pady=8
)

info_text = (
    "使い方:\n"
    "1. 設定を入れる\n"
    "2. 必要なら範囲を選択\n"
    "3. 対象ビューアを前面化\n"
    "4. F9 または 実行を押す\n"
    "5. ページ数指定あり: 自動終了 / 空欄: F10 または 停止してPDF化 で終了\n\n"
    "Kindle以外でも、左右キーでめくれるビューアなら使えます。"
)
tk.Label(main, text=info_text, justify="left", fg="gray25").grid(
    row=10, column=0, columnspan=3, sticky="w", pady=(16, 12)
)

btn_frame = tk.Frame(main)
btn_frame.grid(row=11, column=0, columnspan=3, pady=(10, 8))

tk.Button(
    btn_frame,
    text="実行",
    command=start_capture,
    width=18,
    height=2
).pack(side="left", padx=10)

tk.Button(
    btn_frame,
    text="停止してPDF化",
    command=lambda: stop_capture(show_message=True),
    width=18,
    height=2
).pack(side="left", padx=10)

status_var = tk.StringVar(value="待機中")
tk.Label(main, textvariable=status_var, anchor="w", fg="blue").grid(
    row=12, column=0, columnspan=3, sticky="we", pady=(16, 0)
)

main.columnconfigure(1, weight=1)

threading.Thread(target=start_hotkey_listener, daemon=True).start()

root.mainloop()