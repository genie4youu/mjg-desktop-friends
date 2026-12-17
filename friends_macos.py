"""Native macOS services used by the Tk desktop pets."""

from contextlib import contextmanager
import ctypes
import fcntl
from pathlib import Path
import tkinter  # noqa: F401 - loads the Tk classes extended below

from AppKit import (
    NSApp, NSEvent, NSScreen, NSSound, NSWindowCollectionBehaviorCanJoinAllSpaces,
    NSWindowCollectionBehaviorFullScreenAuxiliary, NSWindowCollectionBehaviorIgnoresCycle, NSWorkspace,
)
from CoreText import CTFontManagerRegisterFontsForURL, kCTFontManagerScopeProcess
from Foundation import NSURL
import objc
from Quartz import CoreGraphics as cg

# Shows the desktop through overlay windows. No sprite uses this color, and it nearly
# matches the bubble outline so that antialiased outline pixels blend in.
KEY = "#d3a098"


def c_function(library, name, result, *arguments):
    return ctypes.CFUNCTYPE(result, *arguments)((name, ctypes.CDLL(library)))


POINTER, SIZE = ctypes.c_void_p, ctypes.c_size_t
GRAPHICS = "/System/Library/Frameworks/CoreGraphics.framework/CoreGraphics"
OBJC = "/usr/lib/libobjc.dylib"
create_color_space = c_function(GRAPHICS, "CGColorSpaceCreateWithName", POINTER, POINTER)
srgb = ctypes.c_void_p.in_dll(ctypes.CDLL(GRAPHICS), "kCGColorSpaceSRGB")
release_color_space = c_function(GRAPHICS, "CGColorSpaceRelease", None, POINTER)
create_context = c_function(GRAPHICS, "CGBitmapContextCreate", POINTER,
                            POINTER, SIZE, SIZE, SIZE, SIZE, POINTER, ctypes.c_uint32)
scale_context = c_function(GRAPHICS, "CGContextScaleCTM", None, POINTER, ctypes.c_double, ctypes.c_double)
set_interpolation = c_function(GRAPHICS, "CGContextSetInterpolationQuality", None, POINTER, ctypes.c_int)
release_context = c_function(GRAPHICS, "CGContextRelease", None, POINTER)
selector = c_function(OBJC, "sel_registerName", POINTER, ctypes.c_char_p)
get_pointer = c_function(OBJC, "objc_msgSend", POINTER, POINTER, POINTER)
set_pointer = c_function(OBJC, "objc_msgSend", None, POINTER, POINTER, POINTER)

TkApplication, TkWindow, TkView = map(objc.lookUpClass, ("TKApplication", "TKWindow", "TKContentView"))
tk_update_layer = TkView.instanceMethodForSelector_(b"updateLayer")


class TKContentView(objc.Category(TkView)):
    """Tk 9.0 draws into an opaque bitmap, which turns transparent backgrounds black.

    Let Tk paint overlay backgrounds with KEY, then drop that color when the bitmap is shown.
    """

    def resetTkLayerBitmapContext(self):
        view, scale, size = objc.pyobjc_id(self), self.layer().contentsScale(), self.frame().size
        # Tk colors are sRGB, so KEY keeps its exact value on every display.
        colors = create_color_space(srgb)
        context = create_context(None, int(scale * size.width), int(scale * size.height), 8, 0, colors,
                                 cg.kCGBitmapByteOrder32Big | cg.kCGImageAlphaNoneSkipLast)
        release_color_space(colors)
        if context:
            scale_context(context, scale, scale)
            set_interpolation(context, cg.kCGInterpolationNone)  # Keep KEY out of scaled sprite edges.
        # The view owns the new context and Tk releases it with the window.
        old = get_pointer(view, selector(b"tkLayerBitmapContext"))
        set_pointer(view, selector(b"setTkLayerBitmapContext:"), context)
        if old:
            release_context(old)

    def updateLayer(self):
        tk_update_layer(self)
        image = self.layer().contents()
        if image is not None and not self.window().isOpaque():
            red, green, blue = bytes.fromhex(KEY[1:])
            self.layer().setContents_(
                cg.CGImageCreateWithMaskingColors(image, (red, red, green, green, blue, blue)))


class TKWindow(objc.Category(TkWindow)):
    def setIgnoresMouseEvents_(self, ignores):
        # Tk always sets this to False, which also makes transparent areas catch clicks.
        if ignores:
            objc.super(TkWindow, self).setIgnoresMouseEvents_(ignores)

    def setCollectionBehavior_(self, behavior):
        if not self.isOpaque():  # Pets follow the user to every Space.
            behavior = (NSWindowCollectionBehaviorCanJoinAllSpaces | NSWindowCollectionBehaviorIgnoresCycle
                        | NSWindowCollectionBehaviorFullScreenAuxiliary)
        objc.super(TkWindow, self).setCollectionBehavior_(behavior)


class TKApplication(objc.Category(TkApplication)):
    def activateIgnoringOtherApps_(self, _ignore):
        """Tk does this for every window it shows. Pets and bubbles must not take over the keyboard."""


def activate():
    objc.super(TkApplication, NSApp()).activateIgnoringOtherApps_(True)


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
