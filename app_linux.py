"""Launch automatic screenshot capture on a Linux X11 desktop."""

import os
import shutil
import subprocess
import sys

from PIL import ImageGrab, features

from portable_capture import CaptureError, Window, run_app


KEYS = {"right": "Right", "left": "Left", "page_down": "Next", "page_up": "Prior"}


def x11_command(*args):
    try:
        return subprocess.run(
            args, capture_output=True, text=True, errors="replace", check=True, timeout=5,
        ).stdout
    except (OSError, subprocess.SubprocessError) as error:
        raise CaptureError(f"X11のウィンドウ操作に失敗しました ({args[0]})。") from error


class X11Desktop:
    def list_windows(self):
        session = os.environ.get("XDG_SESSION_TYPE", "").lower()
        if session == "wayland" or (session != "x11" and os.environ.get("WAYLAND_DISPLAY")):
            raise CaptureError("このLinux版はX11セッション用です。X11でログインして実行してください。")
        if not os.environ.get("DISPLAY") or not features.check_feature("xcb"):
            raise CaptureError("X11のDISPLAYと、XCB対応のPillowが必要です。")
        missing = [tool for tool in ("wmctrl", "xdotool") if shutil.which(tool) is None]
        if missing:
            raise CaptureError(f"次のコマンドをインストールしてください。 {', '.join(missing)}")
        windows = []
        for line in x11_command("wmctrl", "-lp").splitlines():
            fields = line.split(maxsplit=4)
            if len(fields) == 5:
                identifier, _, pid, _, title = fields
                windows.append(Window(int(identifier, 16), title, pid=int(pid)))
        return windows

    def activate(self, target):
        x11_command("xdotool", "windowactivate", "--sync", str(target.identifier))
        self.require_focus(target)

    @staticmethod
    def require_focus(target):
        active = x11_command("xdotool", "getactivewindow").strip()
        if active != str(target.identifier):
            raise CaptureError("対象ウィンドウが前面から外れました。")

    def capture(self, target):
        self.require_focus(target)
        geometry = dict(
            line.split("=", 1)
            for line in x11_command("xdotool", "getwindowgeometry", "--shell", str(target.identifier)).splitlines()
            if "=" in line
        )
        left, top, width, height = (int(geometry[key]) for key in ("X", "Y", "WIDTH", "HEIGHT"))
        try:
            with ImageGrab.grab(xdisplay="") as screen:
                if not (0 <= left < left + width <= screen.width and 0 <= top < top + height <= screen.height):
                    raise CaptureError("対象ウィンドウ全体が画面に入るように配置してください。")
                self.require_focus(target)
                return screen.crop((left, top, left + width, top + height))
        except OSError as error:
            raise CaptureError("X11の画面を取得できませんでした。") from error

    def turn_page(self, target, page_key):
        self.require_focus(target)
        x11_command("xdotool", "key", "--clearmodifiers", KEYS[page_key])


if __name__ == "__main__":
    if not sys.platform.startswith("linux"):
        raise SystemExit("このファイルはLinuxのX11セッション用です。")
    run_app(X11Desktop())
