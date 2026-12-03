import json
import sys
import time
import subprocess
from pathlib import Path
import ctypes

import pyautogui
import pygetwindow as gw

# DPI awareにする（論理座標で動作）
try:
    ctypes.windll.shcore.SetProcessDpiAwareness(1)  # PROCESS_PER_MONITOR_DPI_AWARE
except Exception:
    pass  # 失敗しても続行

BASE_DIR = Path(__file__).resolve().parent
CONFIG_PATH = BASE_DIR / "config.json"
PDF_SCRIPT = BASE_DIR / "screens_to_pdf.py"
STATE_PATH = BASE_DIR / "capture_state.json"


def load_config():
    return json.loads(CONFIG_PATH.read_text(encoding="utf-8"))


def save_state(state: dict):
    STATE_PATH.write_text(
        json.dumps(state, ensure_ascii=False, indent=2),
        encoding="utf-8"
    )


def load_state():
    if not STATE_PATH.exists():
        return None
    try:
        return json.loads(STATE_PATH.read_text(encoding="utf-8"))
    except Exception:
        return None


def activate_target_window(window_title: str):
    windows = gw.getWindowsWithTitle(window_title)
    if not windows:
        print(f"[ERROR] ウィンドウが見つかりません: {window_title}")
        return False

    target = windows[0]
    try:
        if target.isMinimized:
            target.restore()
        target.activate()
        time.sleep(0.5)
        return True
    except Exception as e:
        print(f"[ERROR] ウィンドウ操作失敗: {e}")
        return False


def make_timestamp():
    return time.strftime("%Y%m%d%H%M%S")


def screenshots_dir():
    path = Path.home() / "Pictures" / "Screenshots"
    path.mkdir(parents=True, exist_ok=True)
    return path


def get_capture_region_from_config(config: dict):
    use_region = bool(config.get("use_region", False))
    capture_region = config.get("capture_region")

    if not use_region or not capture_region:
        return None

    try:
        x = int(capture_region["x"])
        y = int(capture_region["y"])
        width = int(capture_region["width"])
        height = int(capture_region["height"])

        if width <= 0 or height <= 0:
            return None

        return (x, y, width, height)
    except Exception:
        print("[WARN] capture_region の読み込みに失敗したため全画面で撮影します")
        return None


def save_image(config: dict):
    filename = f"Screenshot_{make_timestamp()}.png"
    path = screenshots_dir() / filename

    region = get_capture_region_from_config(config)

    if region:
        img = pyautogui.screenshot(region=region)
        print(f"[INFO] region capture: x={region[0]}, y={region[1]}, w={region[2]}, h={region[3]}")
    else:
        img = pyautogui.screenshot()
        print("[INFO] full screen capture")

    img.save(path)
    print(f"[INFO] saved: {path}")
    return path


def finalize_pdf():
    final_state = load_state()
    start_timestamp = ""
    if final_state and final_state.get("start_timestamp"):
        start_timestamp = final_state["start_timestamp"]

    save_state({
        "running": False,
        "start_timestamp": start_timestamp,
    })

    if start_timestamp:
        print("[INFO] 停止しました。PDF化します")
        subprocess.run(
            ["python", str(PDF_SCRIPT), start_timestamp],
            cwd=str(BASE_DIR),
            check=False
        )
        print("[INFO] PDF化終了")

    save_state({
        "running": False,
        "start_timestamp": "",
    })


def run_start():
    config = load_config()

    if not activate_target_window(config["window_title"]):
        return

    state = {
        "running": True,
        "start_timestamp": make_timestamp(),
    }
    save_state(state)

    page_key = config["page_key"]
    interval_sec = float(config["interval_sec"])
    max_pages_raw = str(config.get("max_pages", "")).strip()
    max_pages = int(max_pages_raw) if max_pages_raw else None

    region = get_capture_region_from_config(config)

    print("[INFO] 開始しました")
    if region:
        print(f"[INFO] 範囲指定あり: x={region[0]}, y={region[1]}, w={region[2]}, h={region[3]}")
    else:
        print("[INFO] 範囲指定なし: 全画面撮影")
    print("[INFO] 対象ビューア本文を一回クリックしてから使うと安定します")

    capture_count = 0

    while True:
        state = load_state()
        if not state or not state.get("running"):
            break

        if not activate_target_window(config["window_title"]):
            break

        save_image(config)
        capture_count += 1
        print(f"[INFO] captured {capture_count}" + (f"/{max_pages}" if max_pages else ""))

        if max_pages is not None and capture_count >= max_pages:
            print("[INFO] 指定ページ数に達したので自動終了します")
            break

        time.sleep(0.3)

        if not activate_target_window(config["window_title"]):
            break

        pyautogui.press(page_key.lower())
        time.sleep(interval_sec)

    finalize_pdf()


def run_stop():
    state = load_state()
    if not state:
        save_state({
            "running": False,
            "start_timestamp": "",
        })
        print("[INFO] 状態ファイルがなかったので停止状態を作成しました")
        return

    state["running"] = False
    save_state(state)
    print("[INFO] 停止フラグを設定しました")


def main():
    if len(sys.argv) < 2:
        print("Usage: python capture_worker.py [start|stop]")
        return

    command = sys.argv[1].strip().lower()

    if command == "start":
        run_start()
    elif command == "stop":
        run_stop()
    else:
        print(f"Unknown command: {command}")


if __name__ == "__main__":
    main()