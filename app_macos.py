"""Launch automatic screenshot capture on macOS."""

import sys
import time

from PIL import ImageGrab

from portable_capture import CaptureError, Window, run_app


KEY_CODES = {"right": 124, "left": 123, "page_down": 121, "page_up": 116}


class MacDesktop:
    def __init__(self):
        import ApplicationServices
        import Quartz
        from AppKit import NSRunningApplication, NSWorkspace, NSApplicationActivateIgnoringOtherApps
        from CoreFoundation import CFEqual

        self.ax = ApplicationServices
        self.cg = Quartz
        self.app_class = NSRunningApplication
        self.workspace = NSWorkspace.sharedWorkspace()
        self.activate_options = NSApplicationActivateIgnoringOtherApps
        self.elements_equal = CFEqual
        self.active_element = None
        self.app_element = None

    def list_windows(self):
        ax, cg = self.ax, self.cg
        if not ax.AXIsProcessTrustedWithOptions({ax.kAXTrustedCheckOptionPrompt: True}):
            raise CaptureError("システム設定の「アクセシビリティ」で起動元のターミナルまたはPythonを許可してください。")
        if not cg.CGPreflightScreenCaptureAccess() and not cg.CGRequestScreenCaptureAccess():
            raise CaptureError("システム設定で起動元の画面収録を許可してから、アプリを開き直してください。")
        options = cg.kCGWindowListOptionAll | cg.kCGWindowListExcludeDesktopElements
        windows = cg.CGWindowListCopyWindowInfo(options, cg.kCGNullWindowID) or []
        return [
            Window(
                int(item[cg.kCGWindowNumber]),
                str(item.get(cg.kCGWindowName) or ""),
                str(item.get(cg.kCGWindowOwnerName) or ""),
                int(item[cg.kCGWindowOwnerPID]),
            )
            for item in windows
            if item.get(cg.kCGWindowLayer) == 0
            and cg.kCGWindowNumber in item and cg.kCGWindowOwnerPID in item
        ]

    def attribute(self, element, name):
        status, value = self.ax.AXUIElementCopyAttributeValue(element, name, None)
        return value if status == self.ax.kAXErrorSuccess else None

    def activate(self, target):
        ax = self.ax
        self.app_element = ax.AXUIElementCreateApplication(target.pid)
        windows = self.attribute(self.app_element, ax.kAXWindowsAttribute) or []
        matches = [
            window for window in windows
            if target.title and self.attribute(window, ax.kAXTitleAttribute) == target.title
        ]
        if not matches and len(windows) == 1:
            matches = windows
        if len(matches) != 1:
            raise CaptureError("対象を操作できません。ビューアのウィンドウを一つにするか、タイトルを指定してください。")
        self.active_element = matches[0]
        if self.attribute(self.active_element, ax.kAXMinimizedAttribute):
            ax.AXUIElementSetAttributeValue(self.active_element, ax.kAXMinimizedAttribute, False)

        app = self.app_class.runningApplicationWithProcessIdentifier_(target.pid)
        if app is None:
            raise CaptureError("ビューアが閉じられました。")
        app.activateWithOptions_(self.activate_options)
        ax.AXUIElementSetAttributeValue(self.app_element, ax.kAXFrontmostAttribute, True)
        ax.AXUIElementSetAttributeValue(self.active_element, ax.kAXMainAttribute, True)
        ax.AXUIElementPerformAction(self.active_element, ax.kAXRaiseAction)

        deadline = time.monotonic() + 2.5
        while time.monotonic() < deadline:
            if self.has_focus(target):
                return
            time.sleep(0.05)
        raise CaptureError("対象ウィンドウを前面に出せませんでした。アクセシビリティの許可を確認してください。")

    def has_focus(self, target):
        application = self.workspace.frontmostApplication()
        if application is None or application.processIdentifier() != target.pid:
            return False
        focused = self.attribute(self.app_element, self.ax.kAXFocusedWindowAttribute)
        return focused is not None and self.elements_equal(focused, self.active_element)

    def require_focus(self, target):
        if not self.has_focus(target):
            raise CaptureError("対象ウィンドウが前面から外れました。")

    def capture(self, target):
        self.require_focus(target)
        try:
            image = ImageGrab.grab(window=target.identifier)
        except (OSError, TypeError) as error:
            raise CaptureError("画面を取得できません。画面収録の許可とPillow 12.1以上を確認してください。") from error
        if not self.has_focus(target):
            image.close()
            raise CaptureError("撮影中に対象ウィンドウが前面から外れました。")
        return image

    def turn_page(self, target, page_key):
        self.require_focus(target)
        cg = self.cg
        down = cg.CGEventCreateKeyboardEvent(None, KEY_CODES[page_key], True)
        up = cg.CGEventCreateKeyboardEvent(None, KEY_CODES[page_key], False)
        if down is None or up is None:
            raise CaptureError("ページ送り用のキーイベントを作成できませんでした。")
        cg.CGEventPostToPid(target.pid, down)
        cg.CGEventPostToPid(target.pid, up)


if __name__ == "__main__":
    if sys.platform != "darwin":
        raise SystemExit("このファイルはmacOS用です。")
    run_app(MacDesktop())
