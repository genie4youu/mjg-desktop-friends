"""MJG desktop pets for Windows and macOS."""

import argparse
from contextlib import contextmanager
import ctypes
from importlib import import_module
import math
import os
from pathlib import Path
import random
import sys
import time
import tkinter as tk
from tkinter import font as tkfont
import traceback

from friends_dialogue import BREAK_COUNT, EXCHANGES, NAMES, PLAY_REACTIONS, USER_LINES

IS_MACOS = sys.platform == "darwin"
if IS_MACOS:
    # The macOS builder includes this module explicitly so the Windows bundle stays independent.
    friends_macos = import_module("friends_macos")
elif sys.platform == "win32":
    import winsound

BASE = Path(__file__).resolve().parent
KEY = friends_macos.KEY if IS_MACOS else "#ff00fe"
PICKER_FONT = "Apple SD Gothic Neo" if IS_MACOS else "맑은 고딕"
WIDTH, HEIGHT = 158, 128
HEADROOM = 36
WINDOW_HEIGHT = HEIGHT + HEADROOM
BALL_SIZE = 30
GRAVITY = 2200
HOP_SPEED = 130
ICON = BASE / "art" / "friends.ico"
BUBBLE_FONT = BASE / "fonts" / "Gaegu-Bold.ttf"
LOG_PATH = Path(os.environ.get("LOCALAPPDATA") or Path.home()) / "MjgDesktopFriends" / "friends_error.log"
if IS_MACOS:
    LOG_PATH = Path.home() / "Library" / "Logs" / "MjgDesktopFriends" / "friends_error.log"
PROP_IMAGES = ("weed", "hole", "ball", "monster_1", "monster_2", "monster_3")
POSES = (
    "idle", "happy", "eat", "sleep", "stand", "walk_a", "walk_b", "wave",
    "stretch", "rest", "weed", "signature", "action",
    "hop_squash", "hop_stretch", "land",
)
INTERVALS = {"user": (600, 900), "weed": (180, 420), "chat": (1200, 2100),
             "monster": (7200, 10800)}
FIGHTERS = {"chiikawa", "hachiware", "usagi", "rakko"}
MONSTER_COUNT = 3
SPECIAL_ENCOUNTERS = ("stars", "anoko", "goblins", "beetle", "siren")
STAR_CELL = 64
ANOKO_WIDTH, ANOKO_HEIGHT = 352, 300
ANOKO_POSES = ("idle", "walk", "frog", "windup", "sweep", "recoil", "paw", "grin", "retreat")
GOBLIN_CELL = 116
GOBLIN_ENTRANCE = 2.5
GOBLIN_TEARFUL, GOBLIN_CRYING = 4, 5
BEETLE_WIDTH, BEETLE_HEIGHT = 352, 276
BEETLE_POSES = ("small", "hop", "grow", "giant", "wings_up", "wings_down")
BEETLE_TAKEOFF, BEETLE_FLIGHT_TIME = 3.15, 2.2
SIREN_CELL = 252
SIREN_POSES = ("sing", "chorus", "red_eyes", "mermaid", "leaves", "notes")
SIREN_RED_EYES, SIREN_CHASE, SIREN_END = 2.55, 3.4, 8.2
GWL_STYLE, GWL_EXSTYLE = -16, -20
WS_CAPTION, WS_EX_TOPMOST = 0x00C00000, 0x00000008
DWMWA_EXTENDED_FRAME_BOUNDS = 9
GA_ROOT = 2
HWND_TOPMOST = ctypes.c_void_p(-1)
SWP_NOSIZE, SWP_NOMOVE, SWP_NOACTIVATE, SWP_NOOWNERZORDER = 0x1, 0x2, 0x10, 0x200
SHORT_CHAT = {
    "chiikawa": ("wave", "응…!"),
    "hachiware": ("wave", "같이 여기 앉아 있을래?"),
    "kurimanju": ("signature", "하아… 여기 자리 났어."),
    "usagi": ("signature", "야하!"),
    "rakko": ("happy", "잠깐 쉬고 가자."),
    "kani": ("signature", "나 여기 앉아도 돼?"),
    "momonga": ("signature", "앉기 전에 이쪽 볼부터 봐라!"),
}


class Rect(ctypes.Structure):
    _fields_ = [(name, ctypes.c_long) for name in ("left", "top", "right", "bottom")]


class LastInput(ctypes.Structure):
    _fields_ = [("size", ctypes.c_uint), ("tick", ctypes.c_uint)]


def work_area():
    if IS_MACOS:
        return friends_macos.work_area()
    rect = Rect()
    ctypes.windll.user32.SystemParametersInfoW(0x30, 0, ctypes.byref(rect), 0)
    return rect.left, rect.top, rect.right, rect.bottom


def user_busy():
    if IS_MACOS:
        return friends_macos.user_busy()
    info = LastInput(ctypes.sizeof(LastInput), 0)
    api = ctypes.windll.user32
    if api.GetLastInputInfo(ctypes.byref(info)):
        idle_ms = (ctypes.windll.kernel32.GetTickCount() - info.tick) & 0xFFFFFFFF
        return idle_ms < 1800
    return False


def log_error(details):
    LOG_PATH.parent.mkdir(parents=True, exist_ok=True)
    with LOG_PATH.open("a", encoding="utf-8") as log:
        log.write(details)


def foreground_window():
    if IS_MACOS:
        process = friends_macos.foreground_process()
        return process, process
    api = ctypes.windll.user32
    api.GetForegroundWindow.restype = ctypes.c_void_p
    handle = ctypes.c_void_p(api.GetForegroundWindow())
    process = ctypes.c_ulong()
    if handle.value:
        api.GetWindowThreadProcessId(handle, ctypes.byref(process))
    return handle.value, process.value


def foreground_fullscreen(handle):
    if IS_MACOS:
        return friends_macos.foreground_fullscreen(handle)
    if not handle:
        return False
    handle = ctypes.c_void_p(handle)
    api = ctypes.windll.user32
    desktop_class = ctypes.create_unicode_buffer(64)
    api.GetClassNameW(handle, desktop_class, len(desktop_class))
    if desktop_class.value in {"Progman", "WorkerW", "Shell_TrayWnd", "Shell_SecondaryTrayWnd"}:
        return False
    style = api.GetWindowLongW(handle, GWL_STYLE)
    if (style & WS_CAPTION) == WS_CAPTION and api.IsZoomed(handle):
        return False
    # GetWindowRect includes invisible resize borders. Use the visible frame.
    rect = Rect()
    result = ctypes.windll.dwmapi.DwmGetWindowAttribute(
        handle, DWMWA_EXTENDED_FRAME_BOUNDS, ctypes.byref(rect), ctypes.sizeof(rect),
    )
    if result != 0 and not api.GetWindowRect(handle, ctypes.byref(rect)):
        return False
    return (rect.left <= 0 and rect.top <= 0 and rect.right >= api.GetSystemMetrics(0)
            and rect.bottom >= api.GetSystemMetrics(1))


def keep_overlay_on_top(window, raise_above=False):
    if IS_MACOS:
        return  # Aqua keeps the window above other apps via its topmost attribute.
    api = ctypes.windll.user32
    api.GetAncestor.restype = ctypes.c_void_p
    handle = ctypes.c_void_p(api.GetAncestor(ctypes.c_void_p(window.winfo_id()), GA_ROOT))
    if handle.value and (raise_above or not api.GetWindowLongW(handle, GWL_EXSTYLE) & WS_EX_TOPMOST):
        flags = SWP_NOSIZE | SWP_NOMOVE | SWP_NOACTIVATE | SWP_NOOWNERZORDER
        api.SetWindowPos(handle, HWND_TOPMOST, 0, 0, 0, 0, flags)


def overlay(root):
    window = tk.Toplevel(root)
    window.withdraw()
    if IS_MACOS:
        # overrideredirect would cancel -topmost in Aqua Tk.
        window.attributes("-stylemask", "")
        window.attributes("-transparent", True)
    else:
        window.overrideredirect(True)
        window.attributes("-transparentcolor", KEY)
    window.attributes("-topmost", True)
    window.configure(bg=KEY)
    return window


def locate(window, width, height, x, y):
    window.geometry(f"{width}x{height}+{round(x)}+{round(y)}")


def canvas_for(window, width, height):
    canvas = tk.Canvas(window, width=width, height=height, background=KEY,
                       highlightthickness=0, borderwidth=0)
    canvas.pack()
    return canvas


def atlas_frames(master, name, width, height, columns, count):
    atlas = tk.PhotoImage(master=master, file=str(BASE / "friends_frames" / f"{name}.png"))
    frames = []
    for index in range(count):
        row, col = divmod(index, columns)
        x, y = col * width, row * height
        frame = tk.PhotoImage(master=master, width=width, height=height)
        frame.tk.call(frame, "copy", atlas, "-from", x, y, x + width, y + height)
        frames.append(frame)
    return frames


def choose_friends(root, selected=()):
    picker = tk.Toplevel(root)
    picker.withdraw()
    picker.title("MJG 데스크톱 친구들")
    picker.resizable(False, False)
    picker.configure(background="#fff8f3", padx=20, pady=16)
    picker.option_add("*Font", (PICKER_FONT, 10))
    choices = {key: tk.BooleanVar(picker, key in selected) for key in NAMES}
    result = ()
    previews = []
    columns = 4

    def update_button(*_):
        start.configure(state="normal" if any(choice.get() for choice in choices.values()) else "disabled")

    def select_all(value):
        for choice in choices.values():
            choice.set(value)

    def accept():
        nonlocal result
        result = tuple(key for key, choice in choices.items() if choice.get())
        if result:
            picker.destroy()

    tk.Label(picker, text="함께할 친구를 골라줘", background="#fff8f3", foreground="#46372e",
             font=(PICKER_FONT, 15, "bold")).grid(row=0, column=0, columnspan=columns, pady=(0, 12))
    for index, (key, name) in enumerate(NAMES.items()):
        atlas = tk.PhotoImage(master=picker, file=str(BASE / "friends_frames" / f"{key}.png"))
        preview = tk.PhotoImage(master=picker, width=WIDTH, height=HEIGHT)
        preview.tk.call(preview, "copy", atlas, "-from", 0, 0, WIDTH, HEIGHT)
        previews.append(preview.subsample(2, 2))
        card = tk.Checkbutton(
            picker, text=name, image=previews[-1], compound="top", variable=choices[key],
            background="#fffdfb", activebackground="#f7e6e2", selectcolor="#f4dce4",
            anchor="center", padx=8, pady=3, cursor="hand2",
        )
        row, col = divmod(index, columns)
        card.grid(row=row + 1, column=col, sticky="nsew", padx=3, pady=3)
    actions = tk.Frame(picker, background="#fff8f3")
    actions.grid(row=1 + math.ceil(len(NAMES) / columns), column=0, columnspan=columns,
                 sticky="ew", pady=(12, 0))
    tk.Button(actions, text="모두 선택", command=lambda: select_all(True)).pack(side="left")
    tk.Button(actions, text="선택 해제", command=lambda: select_all(False)).pack(side="left", padx=4)
    start = tk.Button(actions, text="켜기" if not selected else "적용", width=8, command=accept,
                      background="#efd6dd", activebackground="#eac7d3")
    start.pack(side="right")
    for choice in choices.values():
        choice.trace_add("write", update_button)
    update_button()
    picker.bind("<Return>", lambda _: accept())
    picker.bind("<Escape>", lambda _: picker.destroy())
    picker.update_idletasks()
    left, top, right, bottom = work_area()
    x = max(left, (left + right - picker.winfo_reqwidth()) // 2)
    y = max(top, (top + bottom - picker.winfo_reqheight()) // 2)
    picker.geometry(f"+{x}+{y}")
    if IS_MACOS:
        friends_macos.activate()
    picker.deiconify()
    picker.wait_visibility()
    picker.grab_set()
    picker.focus_set()
    root.wait_window(picker)
    return result


class Pet:
    def __init__(self, app, key, x):
        self.app = app
        self.key = key
        self.x = self.target = x
        self.lift = self.vx = self.vy = 0.0
        self.falling = False
        self.facing = 1
        self.pose = "idle"
        self.until = 0
        self.pose_at = 0
        self.roam_at = time.monotonic() + random.uniform(8, 28)
        self.hop_elapsed = 0
        self.hop_pose = None
        self.press = None
        self.dragging = False
        self.samples = []
        self.last_x = self.last_y = self.last_image = None
        self.window = overlay(app.root)
        self.canvas = canvas_for(self.window, WIDTH, WINDOW_HEIGHT)
        self.item = self.canvas.create_image(0, HEADROOM, anchor="nw")
        self.effect_items = [self.canvas.create_image(0, 0, state="hidden", anchor="s") for _ in range(2)]
        self.effects = None
        self.sprite_y = HEADROOM
        self.frames = self.load_atlas()
        self.canvas.bind("<ButtonPress-1>", self.start_drag)
        self.canvas.bind("<B1-Motion>", self.drag)
        self.canvas.bind("<ButtonRelease-1>", self.release)
        self.canvas.bind("<Double-Button-1>", self.snack)
        if IS_MACOS:
            self.canvas.bind("<<ContextMenu>>", lambda event: app.menu(self, event))
            self.canvas.bind("<Control-Button-1>", lambda event: app.menu(self, event))
        else:
            self.canvas.bind("<Button-3>", lambda event: app.menu(self, event))
        self.draw(time.monotonic())
        self.window.deiconify()

    def load_atlas(self):
        frames = {}
        for name, frame in zip(POSES, atlas_frames(self.window, self.key, WIDTH, HEIGHT, 4, len(POSES))):
            frames[name, 1] = frame
            frames[name, -1] = frame.subsample(-1, 1) if name in {
                "walk_a", "walk_b", "action",
            } else frame
        return frames

    def available(self, now):
        return not self.falling and self.press is None and now >= self.until and self.pose != "sleep"

    def act(self, pose, now, duration=0):
        self.target = self.x
        self.hop_elapsed = 0
        self.hop_pose = None
        self.lift = 0
        self.pose, self.pose_at, self.until = pose, now, now + duration if duration else 0

    def pat(self):
        now = time.monotonic()
        self.act("happy", now, 1.6)
        self.draw(now)
        # Give the second click time to turn a pat into a snack.
        interval = (friends_macos.double_click_time() if IS_MACOS
                    else ctypes.windll.user32.GetDoubleClickTime())
        delay = min(1200, interval) + 30
        self.app.root.after(delay, self.pat_line)

    def pat_line(self):
        if self.pose == "happy":
            self.app.react_to_play(self, "pat", time.monotonic())

    def toggle_sleep(self):
        if self.pose == "sleep":
            self.pat()
        else:
            now = time.monotonic()
            self.act("sleep", now)
            self.draw(now)
            self.app.react_to_play(self, "sleep", now)

    def start_drag(self, event):
        if self.app.in_scene(self):
            return
        now = time.monotonic()
        x, y = event.x_root, event.y_root
        self.press = (x, y, self.x, self.lift)
        self.samples = [(now, x, y)]
        self.dragging = False
        self.falling = False
        self.target = self.x

    def drag(self, event):
        if self.press is None:
            return
        origin_x, origin_y, start_x, start_lift = self.press
        dx, dy = event.x_root - origin_x, event.y_root - origin_y
        if not self.dragging and abs(dx) + abs(dy) <= 5:
            return
        now = time.monotonic()
        if not self.dragging:
            self.act("hop_stretch", now)
            self.dragging = True
            if self.app.bubble.pet is self:
                self.app.bubble.hide()
        self.x = self.target = self.app.clamp(start_x + dx)
        self.lift = max(0, min(self.max_lift, start_lift - dy))
        self.samples = (self.samples + [(now, event.x_root, event.y_root)])[-6:]
        self.draw(now)

    @property
    def max_lift(self):
        return max(0, self.app.bottom - self.app.top - WINDOW_HEIGHT)

    def release(self, event):
        if self.press is None:
            return
        now = time.monotonic()
        was_dragged = self.dragging
        self.press = None
        self.dragging = False
        if not was_dragged and self.lift < 1:
            self.pat()
            return
        recent = [(t, x, y) for t, x, y in self.samples if now - t <= 0.15]
        t0, x0, y0 = recent[0] if recent else (now, event.x_root, event.y_root)
        duration = max(0.022, now - t0)
        self.vx = max(-2300, min(2300, (event.x_root - x0) / duration))
        self.vy = max(-2300, min(2300, (y0 - event.y_root) / duration))
        self.falling = True
        self.pose = "hop_stretch"
        self.hop_pose = None
        self.app.trace(f"throw: {self.key}")

    def snack(self, _event=None):
        if not self.app.in_scene(self) and not self.dragging and not self.falling:
            self.press = None
            now = time.monotonic()
            self.act("eat", now, 2.8)
            self.draw(now)
            self.app.react_to_play(self, "snack", now)
        return "break"

    def fall(self, now, elapsed):
        self.vy -= GRAVITY * elapsed
        self.x += self.vx * elapsed
        self.lift += self.vy * elapsed
        clamped = self.app.clamp(self.x)
        if self.x != clamped:
            self.x, self.vx = clamped, self.vx * -0.55
        if self.lift > self.max_lift:
            self.lift, self.vy = self.max_lift, -abs(self.vy) * 0.3
        if self.lift > 0:
            return
        self.lift = 0
        if self.vy < -380:
            self.vy *= -0.38
            self.vx *= 0.70
            self.app.trace(f"bounce: {self.key}")
        else:
            self.falling = False
            self.vx = self.vy = 0.0
            self.act("land", now, 0.28)
            self.app.trace(f"land: {self.key}")
            self.app.react_to_play(self, "land", now)

    def hop(self, elapsed, speed):
        distance = self.target - self.x
        if abs(distance) <= 2 and self.hop_pose is None:
            self.x = self.target
            return
        if self.hop_pose is None:
            self.hop_elapsed = 0
            self.hop_pose = "hop_squash"
        if abs(distance) > 2:
            self.facing = 1 if distance > 0 else -1
        dt = min(elapsed, 0.075)
        self.hop_elapsed += dt
        glides = self.key == "momonga"
        step_count, phase = divmod(self.hop_elapsed / (0.75 if glides else 0.55), 1)
        if phase < 0.12 or phase >= 0.88:
            self.lift = 0
            self.hop_pose = "hop_squash"
            if abs(distance) <= 2:
                self.x = self.target
                self.hop_pose = None
            return
        arc = (phase - 0.12) / 0.76
        self.lift = math.sin(math.pi * arc) * (30 if self.key in {"usagi", "momonga"} else 24)
        if glides and 0.22 < arc < 0.82:
            self.hop_pose = "stretch"
        elif arc < 0.14:
            self.hop_pose = "hop_stretch"
        else:
            self.hop_pose = "walk_a" if (int(step_count) + (arc > 0.57)) % 2 == 0 else "walk_b"
        if abs(distance) > 2:
            self.x += math.copysign(min(abs(distance), dt * speed), distance)

    def update(self, now, elapsed, ball=None):
        if self.press is not None:
            return False
        if self.falling:
            self.fall(now, min(0.065, elapsed))
            self.draw(now)
            return self.falling
        if self.until and now >= self.until and self.pose != "sleep":
            if self.pose in {"eat", "land"}:
                self.act("happy", now, 1.25)
            else:
                self.act("idle", now)
        if ball is not None:
            self.target = self.app.clamp(ball.x + (BALL_SIZE - WIDTH) / 2)
        elif (self.available(now) and not self.app.in_scene(self) and not self.app.quiet.get()
              and now >= self.roam_at):
            self.roam_at = now + random.uniform(25, 72)
            self.target = self.app.clamp(self.x + random.choice((-1, 1)) * random.uniform(65, 260))
        scene = self.app.scene
        rushing = (scene and scene["kind"] in {"beetle", "siren"} and scene["phase"] < 0
                   and self in scene["pets"])
        self.hop(elapsed, HOP_SPEED * (1.6 if ball or rushing else 1))
        if ball is not None:
            ball.try_kick(self, now)
        self.draw(now)
        return self.hop_pose is not None

    def draw(self, now):
        pose = self.hop_pose or self.pose
        if self.last_image != (pose, self.facing):
            self.canvas.itemconfigure(self.item, image=self.frames[pose, self.facing])
            self.last_image = (pose, self.facing)
        self.draw_effects(now)
        x = round(self.x)
        y = self.app.bottom - WINDOW_HEIGHT - round(min(self.lift, self.max_lift))
        if (x, y) != (self.last_x, self.last_y):
            locate(self.window, WIDTH, WINDOW_HEIGHT, x, y)
            self.last_x, self.last_y = x, y

    def draw_effects(self, now):
        age = now - self.pose_at
        effects = ()
        sprite_y = HEADROOM
        if self.pose == "happy" and age < 1.6:
            lift = round(age * 24)
            effects = (("heart", 104, 65 - lift), ("heart_small", 58, 74 - lift))
        elif self.pose == "sleep":
            bob = int(age / 0.72) % 2 * 5
            effects = (("z_small", 112, 63 - bob), ("z_big", 130, 51 - bob))
        elif self.pose == "eat" and age < 2.2:
            phase = int(age * 8) % 6
            effects = (("crumb", 94 + phase * 2, 103 + phase * 3),
                       ("crumb", 65 - phase * 2, 99 + phase * 2))
            sprite_y += phase % 2
        if sprite_y != self.sprite_y:
            self.canvas.coords(self.item, 0, sprite_y)
            self.sprite_y = sprite_y
        if effects == self.effects:
            return
        self.effects = effects
        for index, item in enumerate(self.effect_items):
            if index >= len(effects):
                self.canvas.itemconfigure(item, state="hidden")
            else:
                key, x, y = effects[index]
                self.canvas.itemconfigure(item, state="normal", image=self.app.effects[key])
                self.canvas.coords(item, x, y)


class Bubble:
    def __init__(self, app):
        self.app = app
        self.window = overlay(app.root)
        self.canvas = canvas_for(self.window, 1, 1)
        # Load the included typeface for this process only.
        if IS_MACOS:
            family = "Gaegu" if friends_macos.register_font(BUBBLE_FONT) else PICKER_FONT
        else:
            private_font = ctypes.windll.gdi32.AddFontResourceExW(str(BUBBLE_FONT), 0x10, None)
            family = "Gaegu" if private_font else "휴먼편지체"
        self.font = tkfont.Font(root=app.root, family=family, size=15, weight="bold")
        self.pet = None
        self.until = 0
        self.position = None

    def show(self, pet, line, now, duration):
        self.pet, self.until = pet, now + duration
        self.canvas.delete("all")
        text = self.canvas.create_text(14, 9, text=line, width=246, anchor="nw",
                                       justify="left", font=self.font, fill="#54362e")
        _, _, right, bottom = self.canvas.bbox(text)
        self.width, self.height = max(56, right + 14), max(43, bottom + 20)
        self.canvas.configure(width=self.width, height=self.height)
        w, h, r = self.width - 2, self.height - 10, 10
        fill, outline = "#fff7ed", "#d2a095"
        self.canvas.create_polygon(
            r, 2, w - r, 2, w, 2, w, r, w, h - r, w, h, w - r, h,
            r, h, 2, h, 2, h - r, 2, r, 2, 2, r, 2,
            smooth=True, splinesteps=16, fill=fill, outline=outline, width=1,
            tags="body",
        )
        center = self.width / 2
        self.canvas.create_polygon(center - 7, h - 1, center + 7, h - 1, center, h + 8,
                                   fill=fill, outline=outline, tags="tail")
        self.canvas.create_line(center - 6, h - 1, center + 6, h - 1, fill=fill)
        self.canvas.tag_raise(text)
        self.position = None
        self.follow()
        self.window.deiconify()
        self.window.lift()

    def follow(self):
        x = max(self.app.left, min(self.app.right - self.width,
                                   self.pet.x + (WIDTH - self.width) / 2))
        y = max(self.app.top, self.app.bottom - HEIGHT - self.height - 1)
        position = round(x), round(y)
        if position != self.position:
            locate(self.window, self.width, self.height, *position)
            self.position = position

    def hide(self):
        self.pet = None
        self.window.withdraw()

    def update(self, now):
        if self.pet is not None:
            if now >= self.until:
                self.hide()
            else:
                self.follow()


class Prop:
    """Planted grass, its empty patch, and replaceable monster art."""

    def __init__(self, app, kind, x, monster=None):
        self.app, self.x = app, x
        self.window = overlay(app.root)
        self.canvas = canvas_for(self.window, 86, 88)
        self.image = app.props["weed"] if kind == "weed" else self.monster_image(monster)
        self.item = self.canvas.create_image(43, 85, anchor="s", image=self.image)
        self.place()
        self.window.deiconify()

    def monster_image(self, index):
        replacement = BASE / "art" / "monsters" / f"{index + 1}.png"
        if replacement.is_file():
            image = tk.PhotoImage(master=self.window, file=str(replacement))
            scale = max(1, math.ceil(max(image.width() / 82, image.height() / 83)))
            return image.subsample(scale, scale) if scale > 1 else image
        return self.app.props[f"monster_{index + 1}"]

    def pull(self):
        self.image = self.app.props["hole"]
        self.canvas.itemconfigure(self.item, image=self.image)

    def place(self, lift=0):
        locate(self.window, 86, 88, self.x - 43, self.app.bottom - 88 - lift)

    def close(self):
        self.window.destroy()


class StarTrio:
    def __init__(self, app, center):
        self.app, self.center = app, center
        self.stars = []
        for frames in app.star_frames:
            window = overlay(app.root)
            canvas = canvas_for(window, STAR_CELL, STAR_CELL)
            item = canvas.create_image(0, 0, anchor="nw", image=frames[0])
            self.stars.append({"window": window, "canvas": canvas, "item": item, "frames": frames,
                               "face": 0, "position": None, "visible": False})
        self.enter(0)

    def place(self, index, offset, lift, face):
        star = self.stars[index]
        x = self.center + (index - 1) * 58 + offset - STAR_CELL / 2
        x = max(self.app.left, min(x, self.app.right - STAR_CELL))
        y = self.app.bottom - STAR_CELL - 6 - lift
        if y < self.app.top:
            if star["visible"]:
                star["window"].withdraw()
                star["visible"] = False
            return
        position = round(x), round(y)
        if position != star["position"]:
            locate(star["window"], STAR_CELL, STAR_CELL, *position)
            star["position"] = position
        if face != star["face"]:
            star["canvas"].itemconfigure(star["item"], image=star["frames"][face])
            star["face"] = face
        if not star["visible"]:
            star["window"].deiconify()
            star["visible"] = True

    def enter(self, age):
        for index in range(3):
            progress = min(1, max(0, (age - 0.22 * index) / 1.7))
            lift = 185 * (1 - progress) ** 2
            offset = (index - 1) * 23 * (1 - progress)
            self.place(index, offset, lift, 2 if progress > 0.8 and progress < 1 else 0)

    def animate(self, age):
        ascent = (self.app.bottom - self.app.top) * 0.24
        for index in range(3):
            launch = age - (5.5 + 0.42 * index)
            if launch >= 0:
                exit_face = (3, 3, 2)[index]
                self.place(index, launch ** 2 * (index - 1) * 13, launch ** 2 * ascent, exit_face)
                continue
            face = 0
            if index == 0:
                lift = 7 + 5 * math.sin(age * 5)
                offset = 7 * math.sin(age * 3)
                if int(age * 10) % 22 in (9, 10):
                    face = 1
                elif age > 4.2:
                    face = 3
            elif index == 1:
                lift = 24 * abs(math.sin(age * 7))
                offset = 10 * math.sin(age * 7)
                if 1.3 < age < 2.0 or 4.4 < age < 5.3:
                    face = 1
            else:
                delay = max(0, age - 1.15)
                lift = 15 * abs(math.sin(delay * 11)) if 0 < delay < 1.2 else 0
                offset = -6 * math.sin(delay * 11) if 0 < delay < 1.2 else 0
                if delay < 0.65:
                    face = 1
                elif delay < 1.1:
                    face = 2
                    offset += math.sin(age * 42) * 3
                elif age > 4.6:
                    face = 3
            if age < 0.24:
                face = 2
            self.place(index, offset, lift, face)

    def close(self):
        for star in self.stars:
            star["window"].destroy()


class GoblinQuartet:
    def __init__(self, app, center):
        self.frames = app.goblin_frames
        self.width = app.right - app.left
        self.height = GOBLIN_CELL + 24
        self.spacing = min(81, max(0, (self.width - GOBLIN_CELL) / 3))
        margin = (3 * self.spacing + GOBLIN_CELL) / 2
        self.center = max(margin, min(self.width - margin, center - app.left))
        self.window = overlay(app.root)
        self.canvas = canvas_for(self.window, self.width, self.height)
        self.items = [self.canvas.create_image(0, 0, anchor="nw", image=self.frames[0])
                      for _ in range(4)]
        self.faces = [0] * 4
        self.enter(0)
        locate(self.window, self.width, self.height, app.left, app.bottom - self.height)
        self.window.deiconify()

    def place(self, index, shift, lift, face):
        item = self.items[index]
        left = self.center + (index - 1.5) * self.spacing - GOBLIN_CELL / 2
        self.canvas.coords(item, round(left + shift), round(self.height - GOBLIN_CELL - lift))
        if face != self.faces[index]:
            self.canvas.itemconfigure(item, image=self.frames[face])
            self.faces[index] = face

    def enter(self, age):
        distance = self.width - self.center + 2 * self.spacing + GOBLIN_CELL
        for index in range(4):
            elapsed = max(0, age - 0.21 * index)
            progress = min(1, elapsed / (GOBLIN_ENTRANCE - 0.63))
            lift = 9 * abs(math.sin(elapsed * 12)) * (1 - progress)
            self.place(index, distance * (1 - progress) ** 2, lift, 0)

    def animate(self, age):
        for index in range(4):
            run = age - (5.7 + 0.19 * (3 - index))
            cries = index in (1, 3)
            if run >= 0:
                speed = (self.width - self.center + 2 * self.spacing + GOBLIN_CELL) / 2.6
                face = GOBLIN_CRYING if cries else 3
                self.place(index, run * speed, 13 * abs(math.sin(run * 12)), face)
                continue
            face = (1, 0, 2, 0)[index] if age >= 0.45 + 0.16 * index else 0
            surprise = age - 3.9 - 0.12 * index
            lift = 2 * abs(math.sin(age * 5 - index * 0.8))
            if surprise > 0:
                face = 3
                lift += 17 * math.sin(math.pi * min(surprise / 0.5, 1))
                if cries and surprise >= 0.35:
                    face = GOBLIN_TEARFUL if surprise < 0.85 else GOBLIN_CRYING
            self.place(index, 0, lift, face)

    def close(self):
        self.window.destroy()


class Anoko:
    def __init__(self, app, center):
        self.app, self.center = app, center
        self.window = overlay(app.root)
        self.canvas = canvas_for(self.window, ANOKO_WIDTH, ANOKO_HEIGHT)
        self.item = self.canvas.create_image(0, 0, anchor="nw", image=app.anoko_frames["idle"])
        self.pose = "idle"
        self.position = None
        self.approach(0)
        self.window.deiconify()

    def place(self, center, pose, lift=0):
        if pose != self.pose:
            self.canvas.itemconfigure(self.item, image=self.app.anoko_frames[pose])
            self.pose = pose
        x = max(self.app.left, round(center - ANOKO_WIDTH / 2))
        y = max(self.app.top, round(self.app.bottom - ANOKO_HEIGHT - lift))
        position = x, y
        if position != self.position:
            locate(self.window, ANOKO_WIDTH, ANOKO_HEIGHT, *position)
            self.position = position

    def approach(self, elapsed):
        elapsed = min(elapsed, 3.05)
        gap = min(245, max(0, self.app.right - self.center - ANOKO_WIDTH / 2))
        stride = elapsed / 3.05
        pose = "walk" if stride < 1 and int(elapsed * 3.5) % 2 else "idle"
        self.place(self.center + gap * (1 - stride), pose,
                   abs(math.sin(elapsed * 6)) * 4 if stride < 1 else 0)

    def close(self):
        self.window.destroy()


class Beetle:
    def __init__(self, app, center):
        self.app, self.center = app, center
        self.window = overlay(app.root)
        self.canvas = canvas_for(self.window, BEETLE_WIDTH, BEETLE_HEIGHT)
        self.item = self.canvas.create_image(0, 0, anchor="nw", image=app.beetle_frames["small"])
        self.pose = "small"
        self.position = None
        self.image_offset = (0, 0)
        self.place("small")
        self.window.deiconify()

    def place(self, pose, offset=0, lift=0):
        if pose != self.pose:
            self.canvas.itemconfigure(self.item, image=self.app.beetle_frames[pose])
            self.pose = pose
        x = round(self.center - BEETLE_WIDTH / 2 + offset)
        y = round(self.app.bottom - BEETLE_HEIGHT - lift)
        # Once the flight reaches an edge, slide the sprite out inside the canvas.
        position = max(self.app.left, x), max(self.app.top, y)
        image_offset = x - position[0], y - position[1]
        if image_offset != self.image_offset:
            self.canvas.coords(self.item, *image_offset)
            self.image_offset = image_offset
        if position != self.position:
            locate(self.window, BEETLE_WIDTH, BEETLE_HEIGHT, *position)
            self.position = position

    def approach(self, age):
        hop = math.sin(math.pi * ((age % 0.78) / 0.78))
        self.place("hop" if hop > 0.55 else "small", lift=8 * hop)

    def animate(self, age):
        if age < 0.85:
            self.approach(age)
        elif age < 1.34:
            self.place("grow", offset=3 * math.sin(age * 52))
        elif age < BEETLE_TAKEOFF:
            self.place("giant")
        else:
            elapsed = age - BEETLE_TAKEOFF
            progress = min(1, elapsed / BEETLE_FLIGHT_TIME)
            travel = progress ** 1.55
            leftward = self.center - self.app.left + BEETLE_WIDTH / 2
            upward = self.app.bottom - self.app.top + 8
            pose = "wings_down" if int(elapsed * 12) % 2 else "wings_up"
            self.place(pose, offset=-leftward * travel, lift=upward * travel)

    def close(self):
        self.window.destroy()


class SirenEncounter:
    def __init__(self, app):
        self.frames = app.siren_frames
        self.width = app.right - app.left
        self.height = SIREN_CELL + 114
        self.center = max(116, self.width * 0.27)
        self.leaves_x = max(self.center + 138, self.width - 78)
        self.leaves_x = min(self.width - 62, self.leaves_x)
        self.window = overlay(app.root)
        self.canvas = canvas_for(self.window, self.width, self.height)
        self.items = {
            actor: self.canvas.create_image(0, 0, anchor="nw", state="hidden")
            for actor in ("left_mermaid", "siren", "right_mermaid", "leaves", "notes")
        }
        self.poses = {}
        locate(self.window, self.width, self.height, app.left, app.bottom - self.height)
        self.sing(0)
        self.window.deiconify()
        self.stop_playback = None
        if not app.quiet.get():
            song = BASE / "friends_frames" / "siren_song.wav"
            try:
                if IS_MACOS:
                    self.stop_playback = friends_macos.play_song(song)
                else:
                    winsound.PlaySound(str(song), winsound.SND_FILENAME | winsound.SND_LOOP |
                                       winsound.SND_ASYNC | winsound.SND_NODEFAULT)
                    self.stop_playback = lambda: winsound.PlaySound(None, 0)
            except RuntimeError:
                pass  # The visual scene still works without an audio device.

    def place(self, actor, pose, center, lift=0):
        item = self.items[actor]
        self.canvas.coords(item, round(center - SIREN_CELL / 2), round(self.height - SIREN_CELL - lift))
        if self.poses.get(actor) != pose:
            self.canvas.itemconfigure(item, image=self.frames[pose], state="normal")
            self.poses[actor] = pose

    def place_group(self, center, pose, age, lift=0):
        self.place("siren", pose, center, lift + 3 * math.sin(age * 3))
        sway = 2 * math.sin(age * 4)
        self.place("left_mermaid", "mermaid", center - 111 - sway)
        self.place("right_mermaid", "mermaid_reverse", center + 111 + sway)

    def sing(self, age):
        pose = "chorus" if int(age * 3) % 2 else "sing"
        self.place_group(self.center, pose, age)
        drift = (age % 1.8) / 1.8
        self.place("notes", "notes", self.center + 25 + 27 * drift, 200 + 29 * drift)

    def stop_song(self):
        if "notes" in self.poses:
            self.canvas.itemconfigure(self.items["notes"], state="hidden")
            self.poses.pop("notes")
        if self.stop_playback is not None:
            stop, self.stop_playback = self.stop_playback, None
            try:
                stop()
            except RuntimeError:
                pass

    def animate(self, age, song_age):
        if age < SIREN_RED_EYES:
            self.sing(song_age)
        else:
            self.stop_song()
            chase = max(0, (age - SIREN_CHASE) / (SIREN_END - SIREN_CHASE))
            center = self.center + (self.width + 147 - self.center) * min(1, chase) ** 1.2
            self.place_group(center, "red_eyes", age, 11 * abs(math.sin(chase * 28)))
        if age >= 0.38:
            entry = min(1, (age - 0.38) / 1.1)
            retreat = min(1, max(0, (age - SIREN_CHASE) / 2.6))
            center = self.leaves_x + (self.width + 65 - self.leaves_x) * ((1 - entry) ** 2 + retreat ** 1.18)
            self.place("leaves", "leaves", center, 2 * abs(math.sin(age * 8)) * retreat)

    def close(self):
        self.stop_song()
        self.window.destroy()


class Ball:
    def __init__(self, app, pet, now):
        self.app = app
        self.born = now
        self.kicked_at = now
        self.floor = app.bottom - BALL_SIZE
        self.x = self.clamp(pet.x + WIDTH / 2 + pet.facing * 90)
        self.y = max(app.top, self.floor - 190)
        self.vx, self.vy = pet.facing * 145, -180
        self.last_position = None
        self.window = overlay(app.root)
        self.canvas = canvas_for(self.window, BALL_SIZE, BALL_SIZE)
        self.canvas.create_image(BALL_SIZE / 2, BALL_SIZE / 2, image=app.props["ball"])
        self.canvas.bind("<Button-1>", self.kick_from_mouse)
        self.draw()
        self.window.deiconify()

    def clamp(self, x):
        return max(self.app.left, min(self.app.right - BALL_SIZE, x))

    def kick_from_mouse(self, event):
        direction = 1 if event.x < BALL_SIZE / 2 else -1
        self.kick(direction, time.monotonic())

    def kick(self, direction, now):
        self.vx = direction * random.uniform(460, 730)
        self.vy = -random.uniform(490, 710)
        self.kicked_at = now

    def try_kick(self, pet, now):
        offset = self.x + BALL_SIZE / 2 - (pet.x + WIDTH / 2)
        if abs(offset) < 45 and self.y > self.floor - 45 and now - self.kicked_at >= 0.6:
            self.kick(1 if offset >= 0 else -1, now)
            self.app.trace(f"ball kick: {pet.key}")
            self.app.react_to_play(pet, "ball", now)

    def update(self, elapsed):
        self.floor = self.app.bottom - BALL_SIZE
        dt = min(elapsed, 0.065)
        self.vy += 1800 * dt
        self.x += self.vx * dt
        self.y += self.vy * dt
        clamped = self.clamp(self.x)
        if self.x != clamped:
            self.x, self.vx = clamped, self.vx * -0.70
        if self.y < self.app.top:
            self.y, self.vy = self.app.top, abs(self.vy) * 0.55
        if self.y >= self.floor:
            self.y = self.floor
            self.vy = self.vy * -0.55 if self.vy > 180 else 0
            self.vx *= max(0, 1 - 1.5 * dt)
        self.draw()

    def draw(self):
        position = round(self.x), round(self.y)
        if position != self.last_position:
            locate(self.window, BALL_SIZE, BALL_SIZE, *position)
            self.last_position = position


class Friends:
    def __init__(self, root, options, selected):
        self.options = options
        self.root = root
        self.root.report_callback_exception = self.report_error
        self.quiet = tk.BooleanVar(self.root, False)
        self.left, self.top, self.right, self.bottom = work_area()
        self.fullscreen = False
        self.effects = {
            key: tk.PhotoImage(master=self.root, file=str(BASE / "frames" / f"{filename}.png"))
            for key, filename in (("heart", "fx_heart"), ("z_small", "fx_z_small"),
                                  ("z_big", "fx_z_big"), ("crumb", "fx_crumb"))
        }
        self.props = {name: tk.PhotoImage(master=self.root, file=str(BASE / "friends_frames" / f"{name}.png"))
                      for name in PROP_IMAGES}
        stars = atlas_frames(root, "three_stars", STAR_CELL, STAR_CELL, 4, 12)
        self.star_frames = [stars[index:index + 4] for index in range(0, 12, 4)]
        self.anoko_frames = dict(zip(
            ANOKO_POSES, atlas_frames(root, "anoko", ANOKO_WIDTH, ANOKO_HEIGHT, 3, len(ANOKO_POSES)),
        ))
        self.goblin_frames = atlas_frames(root, "goblins", GOBLIN_CELL, GOBLIN_CELL, 2, 6)
        self.beetle_frames = dict(zip(
            BEETLE_POSES, atlas_frames(root, "beetle", BEETLE_WIDTH, BEETLE_HEIGHT, 2, len(BEETLE_POSES)),
        ))
        self.siren_frames = dict(zip(
            SIREN_POSES, atlas_frames(root, "siren", SIREN_CELL, SIREN_CELL, 2, len(SIREN_POSES)),
        ))
        self.siren_frames["mermaid_reverse"] = self.siren_frames["mermaid"].subsample(-1, 1)
        self.effects["heart_small"] = self.effects["heart"].subsample(2, 2)
        self.ball = self.ball_chaser = None
        self.pets = {}
        self.set_cast(selected)
        self.bubble = Bubble(self)
        self.scene = None
        self.start = self.last = time.monotonic()
        self.due = {kind: self.start + random.uniform(*intervals) for kind, intervals in INTERVALS.items()}
        self.queue = [kind for kind in ("weed", "chat", "user", "monster", *SPECIAL_ENCOUNTERS)
                      if self.supports_event(kind)] if options.demo else []
        self.demo_at = self.start + 0.8
        self.next_area = self.start + 15
        self.next_fullscreen = self.start
        self.last_foreground = None
        self.last_speaker = None
        self.user_count = 0
        self.used_lines = {}
        self.last_reaction_at = -math.inf
        self.last_reactions = {}
        self.used_exchanges = set()
        self.last_exchange = None
        self.monster_sequence = list(range(MONSTER_COUNT + len(SPECIAL_ENCOUNTERS)))
        random.shuffle(self.monster_sequence)
        self.last_monster = None
        self.trace("cast: " + ", ".join(self.pets))
        self.root.after(100, self.tick)

    def set_cast(self, selected):
        for key in tuple(self.pets):
            if key not in selected:
                self.pets.pop(key).window.destroy()
        for index, key in enumerate(selected, start=1):
            if key not in self.pets:
                x = self.left + (self.right - self.left) * index / (len(selected) + 1) - WIDTH / 2
                self.pets[key] = Pet(self, key, self.clamp(x))
                if self.fullscreen:
                    self.pets[key].window.withdraw()

    def change_cast(self):
        was_quiet = self.quiet.get()
        self.quiet.set(True)
        self.toggle_quiet()
        try:
            selected = choose_friends(self.root, self.pets)
            if selected:
                self.set_cast(selected)
        finally:
            self.quiet.set(was_quiet)

    def supports_event(self, kind):
        if kind == "chat":
            return len(self.pets) >= 2
        if kind in {"monster", "anoko", "goblins", "beetle"}:
            return len(self.pets) >= 2 and bool(FIGHTERS.intersection(self.pets))
        return True

    def report_error(self, *error):
        details = "".join(traceback.format_exception(*error))
        log_error(details)
        self.root.destroy()
        raise SystemExit(1)

    def clamp(self, x):
        return max(self.left, min(self.right - WIDTH, x))

    def trace(self, message):
        if self.options.trace:
            print(message, flush=True)

    def in_scene(self, pet):
        return self.scene is not None and pet in self.scene["pets"]

    def toss_ball(self, pet):
        if self.ball or self.scene or self.fullscreen:
            return
        now = time.monotonic()
        if pet.pose == "sleep":
            pet.act("idle", now)
        self.bubble.hide()
        self.ball = Ball(self, pet, now)
        self.trace("ball start")

    def clear_ball(self):
        if self.ball:
            self.ball.window.destroy()
            self.ball = None
        if self.ball_chaser:
            self.ball_chaser.target = self.ball_chaser.x
            self.ball_chaser = None

    def update_ball(self, now, elapsed):
        ball = self.ball
        if ball is None:
            return
        if now - ball.born >= 25:
            self.clear_ball()
            return
        ball.update(elapsed)
        available = [pet for pet in self.pets.values() if pet.available(now)]
        chaser = min(available, key=lambda pet: abs(pet.x + WIDTH / 2 - ball.x), default=None)
        if self.ball_chaser and self.ball_chaser is not chaser:
            self.ball_chaser.target = self.ball_chaser.x
        self.ball_chaser = chaser

    def schedule(self, kind, now):
        self.due[kind] = now + random.uniform(*INTERVALS[kind])

    def say(self, pet, pose, line, now, duration=5):
        pet.act(pose, now, duration)
        self.bubble.show(pet, line, now, duration)
        self.trace(f"say {pet.key}: {line}")

    def react_to_play(self, pet, trigger, now):
        if (self.pets.get(pet.key) is not pet or self.fullscreen
                or self.scene or self.bubble.pet or now - self.last_reaction_at < 18):
            return
        options = PLAY_REACTIONS[pet.key][trigger]
        key = (pet.key, trigger)
        unused = [option for option in options if option != self.last_reactions.get(key)]
        line = random.choice(unused or options)
        self.last_reaction_at = now
        self.last_reactions[key] = line
        self.bubble.show(pet, line, now, 3.7)
        self.trace(f"reaction {pet.key}/{trigger}: {line}")

    def user_line(self, available, now):
        choices = [pet for pet in available if pet.key != self.last_speaker] or available
        pet = random.choice(choices)
        key = pet.key
        self.last_speaker = key
        self.user_count += 1
        reminder = self.user_count % 3 == 0
        split = BREAK_COUNT[key]
        lines = USER_LINES[key][:split] if reminder else USER_LINES[key][split:]
        previous = self.used_lines.get((key, reminder))
        pose, line = random.choice([line for line in lines if line != previous] or lines)
        self.used_lines[key, reminder] = (pose, line)
        self.say(pet, pose, line, now)

    def gather(self, pets, x, now, spacing=96):
        center = self.clamp(x - WIDTH / 2)
        step = min(spacing, max(0, (self.right - self.left - WIDTH) / 3))
        ordered = sorted(pets, key=lambda pet: pet.x)
        first_x = max(self.left, min(self.right - WIDTH - step * (len(pets) - 1),
                                     center - step * (len(pets) - 1) / 2))
        for index, pet in enumerate(ordered):
            pet.act("idle", now)
            pet.target = first_x + step * index

    def start_event(self, kind, now, include_specials=False, speaker=None):
        available = [pet for pet in self.pets.values() if pet.available(now)]
        if (not self.supports_event(kind) or self.scene or self.bubble.pet or self.ball
                or self.fullscreen or not available):
            return False
        prop = None
        exchange = None
        scheduled_kind = kind
        monster_index = None
        center = self.left + (self.right - self.left) * random.uniform(0.25, 0.75)
        pets = sorted(available, key=lambda pet: abs(pet.x + WIDTH / 2 - center))
        if kind == "user":
            if speaker is not None and speaker not in available:
                return False
            self.user_line([speaker] if speaker is not None else available, now)
        elif kind == "chat":
            eligible = {pet.key for pet in available}
            exchanges = [item for item in EXCHANGES if all(beat[0] in eligible for beat in item)]
            if len(eligible) < 2:
                return False
            if exchanges:
                eligible_unused = [item for item in exchanges if item not in self.used_exchanges]
                if not eligible_unused:
                    self.used_exchanges.difference_update(exchanges)
                    eligible_unused = exchanges
                choices = [item for item in eligible_unused if item != self.last_exchange]
                exchange = random.choice(choices or eligible_unused)
                self.used_exchanges.add(exchange)
            else:
                pair = sorted(available, key=lambda pet: pet.x)
                nearest = min(zip(pair, pair[1:]), key=lambda neighbors: neighbors[1].x - neighbors[0].x)
                exchange = tuple((pet.key, *SHORT_CHAT[pet.key]) for pet in nearest)
            self.last_exchange = exchange
            pets = [self.pets[key] for key in dict.fromkeys(beat[0] for beat in exchange)]
            center = sum(p.x + WIDTH / 2 for p in pets) / len(pets)
        elif kind == "weed":
            pets = pets[:2] if len(pets) > 1 and random.random() < 0.35 else pets[:1]
            center = self.clamp(pets[0].x + random.choice((-1, 1)) * 150) + WIDTH / 2
            prop = Prop(self, kind, center)
        elif kind in {"monster", "anoko", "goblins", "beetle"}:
            fighters = [pet for pet in pets if pet.key in FIGHTERS]
            if not fighters or len(pets) < 2:
                return False
            if kind == "monster" and include_specials:
                if not self.monster_sequence:
                    self.monster_sequence = list(range(MONSTER_COUNT + len(SPECIAL_ENCOUNTERS)))
                    random.shuffle(self.monster_sequence)
                    if self.monster_sequence[-1] == self.last_monster:
                        self.monster_sequence.reverse()
                self.last_monster = self.monster_sequence.pop()
                monster_index = self.last_monster
                if monster_index >= MONSTER_COUNT:
                    kind = SPECIAL_ENCOUNTERS[monster_index - MONSTER_COUNT]
            elif kind == "monster":
                monster_index = random.randrange(MONSTER_COUNT)
            if kind in {"anoko", "goblins"}:
                center = self.left + (self.right - self.left) * (0.69 if kind == "goblins" else 0.63)
                fighters.sort(key=lambda pet: abs(pet.x + WIDTH / 2 - center))
                pets = fighters[:2]
                nearby = [pet for pet in available if pet not in pets]
                if nearby:
                    pets.append(min(nearby, key=lambda pet: abs(pet.x + WIDTH / 2 - center)))
                prop = GoblinQuartet(self, center) if kind == "goblins" else Anoko(self, center)
            elif kind == "monster":
                prop = Prop(self, kind, center, monster_index)
            elif kind == "beetle":
                center = self.left + (self.right - self.left) * 0.54
                prop = Beetle(self, center)
        if kind == "stars":
            pets = pets[:2]
            prop = StarTrio(self, center)
        elif kind == "siren":
            prop = SirenEncounter(self)
            center = self.left + prop.center
        if kind != "user":
            gathering_center = center
            spacing = 96
            if kind == "stars":
                spacing = 248
                if len(pets) == 1:
                    direction = 1 if center < (self.left + self.right) / 2 else -1
                    gathering_center += 125 * direction
            elif kind == "anoko":
                gathering_center -= 205
                spacing = 80
            elif kind == "goblins":
                gathering_center = self.left + prop.center - 255
                spacing = 70
            elif kind == "siren":
                spacing = min(64, max(26, (self.right - center - 220) / max(1, len(pets) - 1)))
                gathering_center = center + 148 + spacing * (len(pets) - 1) / 2
            if kind == "beetle":
                # Leave space for the small beetle between two groups of friends.
                ordered = sorted(pets, key=lambda pet: pet.x)
                split = (len(ordered) + 1) // 2
                step = min(68, max(12, (self.right - self.left - WIDTH - 110) / (2 * split)))
                for direction, group in ((-1, reversed(ordered[:split])), (1, ordered[split:])):
                    for index, pet in enumerate(group):
                        pet.act("idle", now)
                        offset = direction * (52 + step * index)
                        pet.target = self.clamp(center + offset - WIDTH / 2)
            else:
                self.gather(pets, gathering_center, now, spacing)
            self.scene = {"kind": kind, "pets": pets, "prop": prop, "center": center,
                          "phase": -1, "start": now, "exchange": exchange, "beat_at": now,
                          "monster_index": monster_index}
        if scheduled_kind in INTERVALS:
            self.schedule(scheduled_kind, now)
        self.trace(f"event start: {kind}")
        return True

    def end_scene(self, now):
        scene, self.scene = self.scene, None
        if scene["prop"]:
            scene["prop"].close()
        self.bubble.hide()
        for pet in scene["pets"]:
            pet.act("idle", now)
            pet.roam_at = now + random.uniform(8, 20)
        self.trace(f"event end: {scene['kind']}")

    def step_scene(self, now):
        scene = self.scene
        if scene["phase"] < 0:
            elapsed = now - scene["start"]
            gathering = any(abs(pet.x - pet.target) > 2 for pet in scene["pets"])
            if scene["kind"] == "stars":
                scene["prop"].enter(elapsed)
                gathering = gathering or elapsed < 2.15
            elif scene["kind"] == "anoko":
                scene["prop"].approach(elapsed)
                gathering = gathering or elapsed < 3.05
            elif scene["kind"] == "goblins":
                scene["prop"].enter(elapsed)
                gathering = gathering or elapsed < GOBLIN_ENTRANCE
            elif scene["kind"] == "beetle":
                scene["prop"].approach(elapsed)
                gathering = gathering or elapsed < 1.15
            elif scene["kind"] == "siren":
                scene["prop"].sing(elapsed)
                gathering = gathering or elapsed < 1.7
            if gathering and (elapsed < 5 or scene["kind"] == "siren"):
                return
            scene["phase"], scene["beat_at"] = 0, now
            scene["next_beat"] = 0
        age = now - scene["beat_at"]
        kind, pets, prop = scene["kind"], scene["pets"], scene["prop"]
        if kind == "chat":
            exchange = scene["exchange"]
            if age < scene["next_beat"]:
                return
            if scene["phase"] == len(exchange):
                self.end_scene(now)
                return
            key, pose, line = exchange[scene["phase"]]
            speaker = self.pets[key]
            if line:
                self.say(speaker, pose, line, now, 4.4)
            else:
                speaker.act(pose, now, 1.3)
            scene["phase"] += 1
            scene["next_beat"] = age + (4.7 if line else 1.5)
        elif kind == "weed":
            if scene["phase"] == 0:
                prop.pull()
                for pet in pets:
                    pet.act("weed", now, 3.5)
                if len(pets) == 2 and any(pet.key == "hachiware" for pet in pets):
                    self.say(self.pets["hachiware"], "weed", "앗, 아직 셋 안 했는데!", now, 3.2)
                elif any(pet.key == "momonga" for pet in pets):
                    self.say(self.pets["momonga"], "weed", "이걸 내가 뽑았다! 뿌리 끝까지 봐라!", now, 3.2)
                scene["phase"] = 1
            if age >= 4:
                self.end_scene(now)
        elif kind == "stars":
            self.step_stars(scene, age, now)
        elif kind == "anoko":
            self.step_anoko(scene, age, now)
        elif kind == "goblins":
            self.step_goblins(scene, age, now)
        elif kind == "beetle":
            self.step_beetle(scene, age, now)
        elif kind == "siren":
            self.step_siren(scene, age, now)
        else:
            self.step_monster(scene, age, now)

    def step_siren(self, scene, age, now):
        scene["prop"].animate(age, now - scene["start"])
        if scene["phase"] == 0:
            for pet in scene["pets"]:
                pet.facing = -1
                pet.act("stand", now, 3)
            scene["phase"] = 1
        if scene["phase"] == 1 and age >= SIREN_RED_EYES:
            for pet in scene["pets"]:
                pet.facing = 1
                pet.act("stand", now, 6)
            scene["phase"] = 2
        if age >= SIREN_END:
            self.end_scene(now)

    def step_beetle(self, scene, age, now):
        pets, center = scene["pets"], scene["center"]
        if scene["phase"] == 0:
            speaker = next((pet for pet in pets if pet.key == "hachiware"), pets[0])
            lines = {"chiikawa": "…와!", "hachiware": "와, 엄청 작아! 귀여워!", "usagi": "야하!",
                     "rakko": "손바닥에 쏙 들어가겠군.", "kurimanju": "어이구, 조그맣네.",
                     "kani": "쪼그만 발 좀 봐!", "momonga": "뭐야, 쪼그맣잖아!"}
            target = speaker.target
            self.say(speaker, "happy", lines[speaker.key], now, 0.9)
            speaker.target = target
            scene["phase"] = 1
        if scene["phase"] == 1 and age >= 0.85:
            self.bubble.hide()
            for pet in pets:
                direction = -1 if pet.target + WIDTH / 2 < center else 1
                target = pet.target
                pet.act("stand", now, 2.5)
                pet.target = self.clamp(target + direction * 100)
            scene["phase"] = 2
        if scene["phase"] == 2 and age >= 1.72:
            for pet in pets:
                pet.facing = 1 if pet.x + WIDTH / 2 < center else -1
                pet.act("action" if pet.key in FIGHTERS else "stand", now, 3.8)
            speaker = next((pet for pet in pets if pet.key == "rakko"),
                           next(pet for pet in pets if pet.key in FIGHTERS))
            lines = {"chiikawa": "…읏!", "hachiware": "으앗, 커졌어! 조심해!",
                     "usagi": "하아?!", "rakko": "물러서. 다들 준비해."}
            self.say(speaker, "action", lines[speaker.key], now, 1.55)
            scene["phase"] = 3
        scene["prop"].animate(age)
        if age >= BEETLE_TAKEOFF + BEETLE_FLIGHT_TIME:
            self.end_scene(now)

    def step_goblins(self, scene, age, now):
        scene["prop"].animate(age)
        pets = scene["pets"]
        if scene["phase"] == 0:
            for pet in pets:
                pet.facing = 1
                pet.act("stand", now, 4)
            speaker = next((pet for pet in pets if pet.key == "hachiware"), pets[0])
            lines = {"chiikawa": "…응?", "hachiware": "앗, 버섯 하나를 넷이서 지키고 있어!",
                     "usagi": "하아?", "rakko": "뒤에 셋 더 있다. 천천히 다가가."}
            self.say(speaker, "stand", lines[speaker.key], now, 3.2)
            scene["phase"] = 1
        if scene["phase"] == 1 and age >= 3.85:
            for pet in pets:
                pet.act("action" if pet.key in FIGHTERS else "stand", now, 1.7)
            scene["phase"] = 2
        if scene["phase"] == 2 and age >= 5.6:
            for pet in pets:
                pet.act("happy", now, 3.4)
            scene["phase"] = 3
        if age >= 9:
            self.end_scene(now)

    def step_stars(self, scene, age, now):
        scene["prop"].animate(age)
        if scene["phase"] == 0 and age >= 2.65:
            pet = scene["pets"][0]
            lines = {"chiikawa": "…응?", "hachiware": "어… 저 별은 이를 꽉 물고 뛰고 있어!",
                     "kurimanju": "하아… 셋이 나란히 왔군.", "usagi": "야하!",
                     "rakko": "잠깐, 하나가 아직 뒤에 있다.", "kani": "셋이서 같이 가나 봐.",
                     "momonga": "셋이나 왔냐! 그래도 내 포즈부터 봐라!"}
            self.say(pet, "wave", lines[pet.key], now, 3.0)
            scene["phase"] = 1
        if age >= 9.4:
            self.end_scene(now)

    def step_monster(self, scene, age, now):
        pets, prop = scene["pets"], scene["prop"]
        monster_index = scene["monster_index"]
        if scene["phase"] == 0:
            for pet in pets:
                pet.facing = 1 if pet.x + WIDTH / 2 <= scene["center"] else -1
                pet.act("action", now, 14)
            speaker = next((pet for pet in pets if pet.key == "rakko"), None)
            if speaker:
                self.say(speaker, "action", "좋아, 다 같이 간다.", now, 2.8)
            scene["phase"] = 1
        if age >= 3 and scene["phase"] == 1:
            for pet in pets:
                pet.act("action", now, 11)
            scene["phase"] = 2
        if age >= 6 and scene["phase"] == 2:
            for pet in pets:
                pet.act("happy", now, 7)
            speaker = next((pet for pet in pets if pet.key in {"hachiware", "kani", "rakko", "momonga"}), None)
            if speaker:
                lines = {"hachiware": "와, 같이 하니까 됐다!", "kani": "저쪽으로 갔어. 이제 괜찮겠다.",
                         "rakko": "잘했다. 이제 돌아가자.",
                         "momonga": "다 봤지? 몬스터가 아니라 내 표정 말이다!"}
                self.say(speaker, "happy", lines[speaker.key], now, 4.2)
            scene["phase"] = 3
        if age < 6:
            phase = max(0, age - 2.6)
            strike = (int(phase * 2.0) + monster_index) % 2
            for pet in pets:
                if pet.key in FIGHTERS and 2.7 <= age <= 5.8:
                    pet.act("action" if strike else "stand", now, 0.4)
            prop.x = scene["center"] + math.sin(age * 6) * (4 if age < 2.7 else 14)
            prop.place(lift=round(abs(math.sin(age * 7)) * (9 + 4 * monster_index)))
        elif age < 12:
            speed = (self.right - scene["center"] + 52) / 6
            prop.x = scene["center"] + speed * (age - 6)
            prop.place(lift=round(abs(math.sin(age * 8)) * 19))
        if age >= 12:
            self.end_scene(now)

    def step_anoko(self, scene, age, now):
        prop, pets, center = scene["prop"], scene["pets"], scene["center"]
        if age >= 0.56 and scene["phase"] == 0:
            speaker = next((pet for pet in pets if pet.key == "hachiware"), pets[0])
            lines = {"chiikawa": "…응?", "hachiware": "어? 저기, 발 앞에 개구리가 있어!",
                     "usagi": "하아?", "rakko": "잠깐. 발 앞을 가리키고 있다."}
            self.say(speaker, "stand", lines[speaker.key], now, 2.45)
            scene["phase"] = 1

        if age >= 3.36 and scene["phase"] == 1:
            closest = max(pets, key=lambda pet: pet.x)
            for pet in pets:
                pet.facing = 1
                pet.act("action" if pet.key in FIGHTERS else "stand", now, 2.0)
            closest.target = self.clamp(closest.x - 46)
            scene["phase"] = 2

        if age >= 5.05 and scene["phase"] == 2:
            for pet in pets:
                pet.act("action" if pet.key in FIGHTERS else "wave", now, 1.8)
            speaker = next((pet for pet in pets if pet.key == "usagi"), pets[0])
            lines = {"chiikawa": "으… 읏!", "hachiware": "지금이야, 같이 뒤로!",
                     "usagi": "하앗!", "rakko": "지금이다. 같이 물러나."}
            self.say(speaker, "action", lines[speaker.key], now, 1.7)
            scene["phase"] = 3

        if age < 0.48:
            prop.place(center, "idle")
        elif age < 2.65:
            prop.place(center, "frog")
        elif age < 3.29:
            prop.place(center + min(10, (age - 2.65) * 19), "windup")
        elif age < 3.81:
            speed = math.sin(math.pi * (age - 3.29) / 0.52)
            prop.place(center - 31 * speed, "sweep", 4 * speed)
        elif age < 5.05:
            prop.place(center, "idle")
        elif age < 6.08:
            prop.place(center + min(1, (age - 5.05) / 0.7) * 29, "recoil")
        elif age < 7.35:
            prop.place(center + 29, "paw")
        elif age < 8.25:
            prop.place(center + 29, "grin", abs(math.sin((age - 7.35) * 12)) * 2)
        elif age < 13.8:
            retreat = (age - 8.25) / 5.55
            distance = self.right - center + ANOKO_WIDTH / 2
            prop.place(center + 29 + distance * retreat, "retreat",
                       abs(math.sin(retreat * 34)) * 3)
        else:
            self.end_scene(now)

    def refresh_area(self, now):
        self.left, self.top, self.right, self.bottom = work_area()
        self.next_area = now + 15
        for pet in self.pets.values():
            pet.x, pet.target = self.clamp(pet.x), self.clamp(pet.target)

    def check_fullscreen(self, now):
        self.next_fullscreen = now + 0.8
        foreground, process = foreground_window()
        other_app = foreground and process != os.getpid()
        fullscreen = bool(other_app and not self.options.demo and foreground_fullscreen(foreground))
        visibility_changed = fullscreen != self.fullscreen
        foreground_changed = foreground != self.last_foreground
        self.fullscreen, self.last_foreground = fullscreen, foreground
        if visibility_changed:
            if fullscreen:
                if self.scene:
                    self.end_scene(now)
                self.bubble.hide()
                self.clear_ball()
            for pet in self.pets.values():
                if fullscreen:
                    if pet.press is not None:
                        pet.press = None
                        pet.dragging = False
                        pet.act("idle", now)
                    pet.window.withdraw()
                else:
                    pet.window.deiconify()
        if other_app and not fullscreen:
            for pet in self.pets.values():
                keep_overlay_on_top(pet.window, raise_above=visibility_changed or foreground_changed)

    def tick(self):
        now = time.monotonic()
        elapsed, self.last = min(0.25, now - self.last), now
        if self.options.seconds is not None and now - self.start >= self.options.seconds:
            self.trace("exit")
            self.root.destroy()
            return
        if now >= self.next_area:
            self.refresh_area(now)
        if now >= self.next_fullscreen:
            self.check_fullscreen(now)
        if self.fullscreen:
            self.root.after(330, self.tick)
            return
        self.bubble.update(now)
        if self.scene:
            self.step_scene(now)
        elif self.queue and now >= self.demo_at and not self.bubble.pet:
            if self.start_event(self.queue[0], now):
                self.queue.pop(0)
                self.demo_at = now + 2
        elif not self.quiet.get() and not self.options.demo and not self.bubble.pet and not self.ball:
            for kind in ("monster", "user", "weed", "chat"):
                if now >= self.due[kind]:
                    event = "stars" if kind == "monster" and not self.supports_event(kind) else kind
                    if not self.supports_event(event):
                        continue
                    if kind == "user" and user_busy():
                        self.due[kind] = now + 4
                        continue
                    if self.start_event(event, now, include_specials=True):
                        if event != kind:
                            self.schedule(kind, now)
                        break
                    self.due[kind] = now + 8
        self.update_ball(now, elapsed)
        moving = [pet.update(now, elapsed, self.ball if pet is self.ball_chaser else None)
                  for pet in self.pets.values()]
        if self.ball or any(pet.falling for pet in self.pets.values()):
            delay = 33
        elif self.scene or any(moving) or any(pet.pose in {"happy", "eat", "land"} for pet in self.pets.values()):
            delay = 75
        else:
            delay = 240
        self.root.after(delay, self.tick)

    def menu(self, pet, event):
        menu = tk.Menu(self.root, tearoff=False)
        menu.add_command(label=NAMES[pet.key], state="disabled")
        busy = "disabled" if self.in_scene(pet) or pet.falling or pet.dragging else "normal"
        menu.add_command(label="쓰다듬기", state=busy, command=pet.pat)
        menu.add_command(label="간식 주기", state=busy, command=pet.snack)
        menu.add_command(label="공 던져주기", command=lambda: self.toss_ball(pet),
                         state="disabled" if self.ball or self.scene else "normal")
        menu.add_command(label="깨우기" if pet.pose == "sleep" else "재우기", state=busy,
                         command=pet.toggle_sleep)
        menu.add_separator()
        preview = tk.Menu(menu, tearoff=False)
        preview.add_command(label="나에게 한마디", state="normal" if pet.available(time.monotonic()) else "disabled",
                            command=lambda: self.start_event("user", time.monotonic(), speaker=pet))
        preview.add_command(label="친구끼리 대화", state="normal" if self.supports_event("chat") else "disabled",
                            command=lambda: self.start_event("chat", time.monotonic()))
        preview.add_command(label="잡초 뽑기", command=lambda: self.start_event("weed", time.monotonic()))
        encounters = tk.Menu(preview, tearoff=False)
        encounters.add_command(label="일반 몬스터", state="normal" if self.supports_event("monster") else "disabled",
                               command=lambda: self.start_event("monster", time.monotonic()))
        encounters.add_command(label="별똥별 셋", command=lambda: self.start_event("stars", time.monotonic()))
        encounters.add_command(label="아노코", state="normal" if self.supports_event("anoko") else "disabled",
                               command=lambda: self.start_event("anoko", time.monotonic()))
        encounters.add_command(label="고블린 넷", state="normal" if self.supports_event("goblins") else "disabled",
                               command=lambda: self.start_event("goblins", time.monotonic()))
        encounters.add_command(label="풍뎅이", state="normal" if self.supports_event("beetle") else "disabled",
                               command=lambda: self.start_event("beetle", time.monotonic()))
        encounters.add_command(label="세이렌", command=lambda: self.start_event("siren", time.monotonic()))
        preview.add_cascade(label="토벌", menu=encounters)
        menu.add_cascade(label="장면 미리보기", menu=preview,
                         state="disabled" if self.scene or self.bubble.pet or self.ball else "normal")
        menu.add_checkbutton(label="얌전 모드", variable=self.quiet, command=self.toggle_quiet)
        menu.add_command(label="캐릭터 선택…", command=self.change_cast)
        menu.add_command(label="모두 종료", command=self.root.destroy)
        try:
            menu.tk_popup(event.x_root, event.y_root)
        finally:
            menu.grab_release()

    def toggle_quiet(self):
        if self.quiet.get():
            now = time.monotonic()
            if self.scene:
                self.end_scene(now)
            self.bubble.hide()
            self.clear_ball()
            for pet in self.pets.values():
                pet.target = pet.x


@contextmanager
def single_instance():
    if IS_MACOS:
        with friends_macos.single_instance() as acquired:
            yield acquired
        return

    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.CreateMutexW.restype = ctypes.c_void_p
    mutex = kernel.CreateMutexW(None, False, "Local\\desk-pet-chiikawa-friends")
    last_error = ctypes.get_last_error()
    if not mutex:
        raise ctypes.WinError(last_error)
    try:
        yield last_error != 183
    finally:
        kernel.CloseHandle(ctypes.c_void_p(mutex))


def create_root():
    root = tk.Tk()
    root.withdraw()
    if IS_MACOS:
        if root.tk.call("tk", "windowingsystem") != "aqua":
            root.destroy()
            raise RuntimeError("macOS requires an Aqua build of Tk, such as the python.org installer.")
    else:
        root.iconbitmap(default=str(ICON))
    return root


def main():
    parser = argparse.ArgumentParser(description="MJG 데스크톱 친구들")
    parser.add_argument("--demo", action="store_true", help="바탕화면 장면을 순서대로 미리보기")
    parser.add_argument("--seconds", type=float, help="지정한 시간 뒤 종료")
    parser.add_argument("--trace", action="store_true", help="장면 전환을 콘솔에 출력")
    parser.add_argument("--verify-package", action="store_true", help=argparse.SUPPRESS)
    parser.add_argument("--characters", nargs="+", choices=tuple(NAMES),
                        help="선택창을 건너뛰고 지정한 친구만 켜기")
    options = parser.parse_args()
    if sys.platform == "win32":
        ctypes.windll.user32.SetProcessDPIAware()
    elif not IS_MACOS:
        parser.error("이 앱은 Windows 또는 macOS에서 실행할 수 있어요.")
    try:
        if options.verify_package:
            root = create_root()
            try:
                for key in NAMES:
                    atlas_frames(root, key, WIDTH, HEIGHT, 4, len(POSES))
                Friends(root, options, ())
                if not (BASE / "friends_frames" / "siren_song.wav").is_file():
                    raise FileNotFoundError("siren_song.wav")
            finally:
                root.destroy()
            return

        with single_instance() as acquired:
            if not acquired:
                return
            root = create_root()
            if options.characters:
                selected = tuple(dict.fromkeys(options.characters))
            else:
                selected = tuple(NAMES) if options.demo else choose_friends(root)
            if selected:
                Friends(root, options, selected).root.mainloop()
            else:
                root.destroy()
    except Exception:
        log_error(traceback.format_exc())
        raise


if __name__ == "__main__":
    main()
