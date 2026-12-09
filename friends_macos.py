"""Native macOS services used by the Tk desktop pets."""

from contextlib import contextmanager
import fcntl
from pathlib import Path

from AppKit import NSEvent, NSScreen, NSSound, NSWorkspace
from CoreText import CTFontManagerRegisterFontsForURL, kCTFontManagerScopeProcess
from Foundation import NSURL
from Quartz import CoreGraphics as cg


def work_area():
    # Match Tk's top-left origin and keep pets on the primary display.
    screen = NSScreen.screens()[0]
    visible = screen.visibleFrame()
    height = screen.frame().size.height
    return (
        round(visible.origin.x),
        round(height - visible.origin.y - visible.size.height),
        round(visible.origin.x + visible.size.width),
        round(height - visible.origin.y),
    )


def user_busy():
    idle = cg.CGEventSourceSecondsSinceLastEventType(
        cg.kCGEventSourceStateCombinedSessionState, cg.kCGAnyInputEventType,
    )
    return idle < 1.8


def foreground_process():
    app = NSWorkspace.sharedWorkspace().frontmostApplication()
    return app.processIdentifier() if app else None


def foreground_fullscreen(process):
    display = cg.CGDisplayBounds(cg.CGMainDisplayID())
    windows = cg.CGWindowListCopyWindowInfo(
        cg.kCGWindowListOptionOnScreenOnly | cg.kCGWindowListExcludeDesktopElements,
        cg.kCGNullWindowID,
    )
    for window in windows or ():
        if window.get(cg.kCGWindowOwnerPID) != process or window.get(cg.kCGWindowLayer) != 0:
            continue
        bounds = window.get(cg.kCGWindowBounds)
        if bounds is None:
            continue
        x, y = bounds["X"], bounds["Y"]
        if (x <= display.origin.x + 1 and y <= display.origin.y + 1
                and x + bounds["Width"] >= display.origin.x + display.size.width - 1
                and y + bounds["Height"] >= display.origin.y + display.size.height - 1):
            return True
    return False


def double_click_time():
    return round(NSEvent.doubleClickInterval() * 1000)


def register_font(path):
    url = NSURL.fileURLWithPath_(str(path))
    registered, _ = CTFontManagerRegisterFontsForURL(url, kCTFontManagerScopeProcess, None)
    return registered


def play_song(path):
    sound = NSSound.alloc().initWithContentsOfFile_byReference_(str(path), True)
    if sound is None:
        return None
    sound.setLoops_(True)
    return sound.stop if sound.play() else None


@contextmanager
def single_instance():
    app_data = Path.home() / "Library" / "Application Support" / "MjgDesktopFriends"
    app_data.mkdir(parents=True, exist_ok=True)
    with (app_data / "friends.lock").open("a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            yield False
        else:
            yield True
