# -*- coding: utf-8 -*-
"""
Core automation engine for HSR Relic Cleaner.
Pure foreground OCR + simulated mouse/keyboard input; never reads/writes game memory.
"""

from __future__ import annotations

import ctypes
import difflib
import json
import re
import shutil
import sys
import threading
import time
from pathlib import Path
from typing import Callable, Dict, List, Optional, Set, Tuple

import mss
import numpy as np
import win32api
import win32clipboard
import win32con
import win32gui
from PIL import Image
from pynput import keyboard
from rapidocr_onnxruntime import RapidOCR

ctypes.windll.user32.SetProcessDPIAware()

UI = {
    # Backpack -> Relics baseline
    "bag_filter_btn": (0.079, 0.917),
    "bag_salvage_btn": (0.665, 0.917),
    # Salvage page
    "salvage_filter_btn": (0.283, 0.911),
    "salvage_quick_sel": (0.687, 0.911),
    "salvage_do_btn": (0.861, 0.912),
    "page_close_x": (0.968, 0.062),
    # Saved presets page (我的筛选方案)
    "presets_left_scroll": (0.130, 0.500),
    "presets_apply_btn": (0.888, 0.912),
    # Right-hand filter drawer
    "set_entry": (0.850, 0.211),
    "rarity_5": (0.948, 0.328),
    "main_entry": (0.850, 0.440),
    "sub_entry": (0.850, 0.567),
    "toggle_lock": (0.788, 0.691),
    "reset_btn": (0.736, 0.917),
    "preset_list_btn": (0.819, 0.918),
    "save_preset_btn": (0.935, 0.918),
    "tab_attr": (0.785, 0.098),
    "tab_status": (0.915, 0.097),
    "modal_clear": (0.401, 0.749),
    "modal_confirm": (0.618, 0.749),
    "modal_close": (0.782, 0.251),
    "tab_cavern": (0.453, 0.324),
    "tab_planar": (0.581, 0.324),
    "sub_include": (0.445, 0.306),
    "sub_minus": (0.552, 0.357),
    "sub_plus": (0.609, 0.357),
    "scroll_center": (0.500, 0.500),
}

PART_TABS = {
    "头部": (0.3339, 0.325),
    "手部": (0.4005, 0.325),
    "身体": (0.4669, 0.325),
    "脚部": (0.5328, 0.325),
    "位面球": (0.5995, 0.325),
    "连结绳": (0.6660, 0.325),
}
PART_ORDER = ["头部", "手部", "身体", "脚部", "位面球", "连结绳"]

MAIN_STAT_ALIASES: Dict[str, Set[str]] = {
    "生命值": {"生命值"},
    "生命%": {"生命值", "生命值百分比"},
    "攻击力": {"攻击力"},
    "攻击%": {"攻击力", "攻击力百分比"},
    "防御%": {"防御力", "防御力百分比"},
    "速度": {"速度"},
    "暴击率": {"暴击率"},
    "暴击伤害": {"暴击伤害"},
    "治疗量": {"治疗量加成", "治疗量"},
    "效果命中": {"效果命中"},
    "击破特攻": {"击破特攻"},
    "充能效率": {"能量恢复效率", "充能效率"},
    "冰增伤": {"冰属性伤害提高", "冰属性伤害加成", "冰增伤"},
    "火增伤": {"火属性伤害提高", "火属性伤害加成", "火增伤"},
    "物理增伤": {"物理属性伤害提高", "物理属性伤害加成", "物理增伤"},
    "雷增伤": {"雷属性伤害提高", "雷属性伤害加成", "雷增伤"},
    "风增伤": {"风属性伤害提高", "风属性伤害加成", "风增伤"},
    "量子增伤": {"量子属性伤害提高", "量子属性伤害加成", "量子增伤"},
    "虚数增伤": {"虚数属性伤害提高", "虚数属性伤害加成", "虚数增伤"},
}

SUB_STAT_ALIASES: Dict[str, Set[str]] = {
    "生命%": {"生命值百分比"},
    "攻击%": {"攻击力百分比"},
    "防御%": {"防御力百分比"},
    "速度": {"速度"},
    "暴击率": {"暴击率"},
    "暴击伤害": {"暴击伤害"},
    "击破特攻": {"击破特攻"},
    "效果命中": {"效果命中"},
}


class AbortError(Exception):
    pass


def get_app_dir() -> Path:
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent


def get_bundled_resource(name: str) -> Path:
    if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
        return Path(sys._MEIPASS) / name
    return Path(__file__).resolve().parent / name


def ensure_default_plans_file() -> Path:
    external = get_app_dir() / "plans.json"
    if not external.exists():
        bundled = get_bundled_resource("plans.json")
        if bundled.exists():
            shutil.copyfile(bundled, external)
    return external


def load_plans_file(path: Path) -> dict:
    data = json.loads(path.read_text(encoding="utf-8"))
    if "plans" not in data or not isinstance(data["plans"], dict) or not data["plans"]:
        raise ValueError("配置文件缺少有效的 plans 字段。")
    return data


def is_admin() -> bool:
    try:
        return bool(ctypes.windll.shell32.IsUserAnAdmin())
    except Exception:
        return False


def find_hsr_window() -> Optional[Tuple[int, Tuple[int, int, int, int]]]:
    hwnd = win32gui.FindWindow("UnityWndClass", "崩坏：星穹铁道")
    if not hwnd:
        found = []

        def cb(h, _):
            if win32gui.IsWindowVisible(h) and "星穹铁道" in win32gui.GetWindowText(h):
                l, t, r, b = win32gui.GetClientRect(h)
                if r - l > 640 and b - t > 360:
                    found.append(h)

        win32gui.EnumWindows(cb, None)
        if not found:
            return None
        hwnd = found[0]

    l, t, r, b = win32gui.GetClientRect(hwnd)
    x0, y0 = win32gui.ClientToScreen(hwnd, (l, t))
    x1, y1 = win32gui.ClientToScreen(hwnd, (r, b))
    if x1 - x0 <= 0 or y1 - y0 <= 0:
        return None
    return hwnd, (x0, y0, x1 - x0, y1 - y0)


def focus_hsr_window(hwnd: int) -> bool:
    """Automatically brings the Star Rail window to the foreground."""
    try:
        if win32gui.IsIconic(hwnd):
            win32gui.ShowWindow(hwnd, win32con.SW_RESTORE)
            time.sleep(0.15)
        # Tap Alt once to allow SetForegroundWindow across processes on Windows
        win32api.keybd_event(win32con.VK_MENU, 0, 0, 0)
        time.sleep(0.02)
        win32api.keybd_event(win32con.VK_MENU, 0, win32con.KEYEVENTF_KEYUP, 0)
        time.sleep(0.03)
        win32gui.SetForegroundWindow(hwnd)
        win32gui.BringWindowToTop(hwnd)
        for _ in range(15):
            if win32gui.GetForegroundWindow() == hwnd:
                return True
            time.sleep(0.05)
        return win32gui.GetForegroundWindow() == hwnd
    except Exception:
        return win32gui.GetForegroundWindow() == hwnd


def normalize_set_name(s: str) -> str:
    return re.sub(r"[\s@·・•\-_的]+", "", s).strip()


def match_set_name(ocr_text: str, candidates: Set[str]) -> Optional[str]:
    norm_ocr = normalize_set_name(ocr_text)
    if len(norm_ocr) < 3:
        return None
    best_name = None
    best_score = 0.0
    for c in candidates:
        norm_c = normalize_set_name(c)
        if norm_ocr == norm_c:
            return c
        score = difflib.SequenceMatcher(None, norm_ocr, norm_c).ratio()
        if score > best_score:
            best_score = score
            best_name = c
    if best_score >= 0.78:
        return best_name
    return None


def match_stat_name(ocr_text: str, targets: Set[str], alias_map: Dict[str, Set[str]]) -> Optional[str]:
    cleaned = re.sub(r"[\s·•]+", "", ocr_text)
    for t in targets:
        if cleaned in alias_map.get(t, {t}):
            return t
    return None


class StopController:
    def __init__(self, on_stop: Optional[Callable[[], None]] = None) -> None:
        self._stop = threading.Event()
        self._on_stop = on_stop
        self._listener = keyboard.Listener(on_press=self._on_press)
        self._listener.daemon = True
        self._listener.start()

    def _on_press(self, key) -> None:
        if key in (keyboard.Key.esc, keyboard.Key.f12):
            self.trigger()

    def trigger(self) -> None:
        if not self._stop.is_set():
            self._stop.set()
            if self._on_stop:
                self._on_stop()

    def is_stopped(self) -> bool:
        return self._stop.is_set()

    def check(self) -> None:
        if self._stop.is_set():
            raise AbortError("已中止（Esc / F12 或点击停止）。")

    def close(self) -> None:
        self._listener.stop()


class HSRAutomator:
    def __init__(
        self,
        hwnd: int,
        rect: Tuple[int, int, int, int],
        stopper: StopController,
        speed: float = 1.0,
        log_fn: Callable[[str], None] = print,
        confirm_fn: Optional[Callable[[str], str]] = None,
    ) -> None:
        self.hwnd = hwnd
        self.x0, self.y0, self.w, self.h = rect
        self.stopper = stopper
        self.speed = max(0.5, min(2.0, speed))
        self.log = log_fn
        self.confirm_fn = confirm_fn
        self.ocr = RapidOCR()
        self.sct = mss.mss()
        self._last_pos: Optional[Tuple[int, int]] = None
        self.preset_full = False

    def sleep(self, sec: float) -> None:
        end = time.perf_counter() + sec / self.speed
        while time.perf_counter() < end:
            self.stopper.check()
            time.sleep(0.015)

    def ensure_foreground(self) -> None:
        self.stopper.check()
        fg = win32gui.GetForegroundWindow()
        if fg != self.hwnd:
            raise AbortError("游戏窗口失去焦点，已自动停止以防误点。")

    def to_px(self, nx: float, ny: float) -> Tuple[int, int]:
        return int(self.x0 + nx * self.w), int(self.y0 + ny * self.h)

    def click(self, nx: float, ny: float, wait: float = 0.16) -> None:
        self.ensure_foreground()
        px, py = self.to_px(nx, ny)
        win32api.SetCursorPos((px, py))
        time.sleep(0.025)
        win32api.mouse_event(win32con.MOUSEEVENTF_LEFTDOWN, 0, 0, 0, 0)
        time.sleep(0.035)
        win32api.mouse_event(win32con.MOUSEEVENTF_LEFTUP, 0, 0, 0, 0)
        self.sleep(wait)

    def scroll(self, nx: float, ny: float, ticks: int, wait: float = 0.16, fast: bool = False) -> None:
        self.ensure_foreground()
        px, py = self.to_px(nx, ny)
        win32api.SetCursorPos((px, py))
        time.sleep(0.015)
        step = -120 if ticks < 0 else 120
        interval = 0.005 if fast else 0.012
        for _ in range(abs(ticks)):
            self.stopper.check()
            win32api.mouse_event(win32con.MOUSEEVENTF_WHEEL, 0, 0, step, 0)
            time.sleep(interval)
        self.sleep(wait)

    def send_key(self, vk: int, ctrl: bool = False) -> None:
        self.ensure_foreground()
        if ctrl:
            win32api.keybd_event(win32con.VK_CONTROL, 0, 0, 0)
            time.sleep(0.02)
        win32api.keybd_event(vk, 0, 0, 0)
        time.sleep(0.03)
        win32api.keybd_event(vk, 0, win32con.KEYEVENTF_KEYUP, 0)
        if ctrl:
            time.sleep(0.02)
            win32api.keybd_event(win32con.VK_CONTROL, 0, win32con.KEYEVENTF_KEYUP, 0)
        time.sleep(0.03)

    def type_ascii(self, text: str) -> None:
        for ch in text.upper():
            self.stopper.check()
            self.send_key(ord(ch))

    def paste_text(self, text: str) -> None:
        """Pastes arbitrary Unicode/Chinese text via clipboard Ctrl+V, preserving previous clipboard."""
        prev_clip = None
        try:
            win32clipboard.OpenClipboard()
            if win32clipboard.IsClipboardFormatAvailable(win32con.CF_UNICODETEXT):
                prev_clip = win32clipboard.GetClipboardData(win32con.CF_UNICODETEXT)
            win32clipboard.EmptyClipboard()
            win32clipboard.SetClipboardText(text, win32con.CF_UNICODETEXT)
            win32clipboard.CloseClipboard()
            self.send_key(ord("V"), ctrl=True)
            time.sleep(0.08)
        except Exception:
            try:
                win32clipboard.CloseClipboard()
            except Exception:
                pass
            self.type_ascii(text)
            return
        finally:
            if prev_clip is not None:
                try:
                    win32clipboard.OpenClipboard()
                    win32clipboard.EmptyClipboard()
                    win32clipboard.SetClipboardText(prev_clip, win32con.CF_UNICODETEXT)
                    win32clipboard.CloseClipboard()
                except Exception:
                    try:
                        win32clipboard.CloseClipboard()
                    except Exception:
                        pass

    def grab_crop(self, x1: float, y1: float, x2: float, y2: float) -> np.ndarray:
        self.ensure_foreground()
        left = int(self.x0 + x1 * self.w)
        top = int(self.y0 + y1 * self.h)
        width = int((x2 - x1) * self.w)
        height = int((y2 - y1) * self.h)
        shot = self.sct.grab({"left": left, "top": top, "width": width, "height": height})
        img = Image.frombytes("RGB", shot.size, shot.rgb)
        return np.array(img)

    def ocr_region(self, x1: float, y1: float, x2: float, y2: float) -> List[Tuple[float, float, str]]:
        arr = self.grab_crop(x1, y1, x2, y2)
        res, _ = self.ocr(arr)
        out: List[Tuple[float, float, str]] = []
        if not res:
            return out
        cw = x2 - x1
        ch = y2 - y1
        ah, aw = arr.shape[:2]
        for box, txt, score in res:
            if score < 0.65:
                continue
            cx = x1 + (sum(pt[0] for pt in box) / 4.0 / aw) * cw
            cy = y1 + (sum(pt[1] for pt in box) / 4.0 / ah) * ch
            out.append((cx, cy, txt.strip()))
        return out

    def wait_for_filter_modal(self, timeout: float = 1.2) -> bool:
        """Verifies the 筛选规则 modal actually opened before clicking inside it (prevents clicking the bag)."""
        end = time.perf_counter() + timeout
        while time.perf_counter() < end:
            self.stopper.check()
            items = self.ocr_region(0.19, 0.21, 0.36, 0.30)
            if any("筛选规则" in t for _, _, t in items):
                return True
            time.sleep(0.12)
        return False

    def open_drawer_section(self, section_name: str) -> None:
        drawer_x, drawer_y = 0.850, 0.500
        self.scroll(drawer_x, drawer_y, ticks=25, wait=0.22, fast=True)
        prev_img: Optional[np.ndarray] = None
        stagnant = 0
        for _ in range(18):
            crop = self.grab_crop(0.70, 0.13, 0.99, 0.875)
            if prev_img is not None:
                diff = float(np.abs(crop.astype(np.float32) - prev_img.astype(np.float32)).mean())
                if diff < 1.5:
                    stagnant += 1
                else:
                    stagnant = 0
            prev_img = crop

            items = self.ocr_region(0.70, 0.13, 0.99, 0.875)
            header_y: Optional[float] = None
            for _, cy, txt in items:
                if txt == section_name:
                    header_y = cy
                    break
            if header_y is not None:
                candidates = [
                    (cx, cy)
                    for cx, cy, txt in items
                    if "点击选择" in txt and header_y < cy < header_y + 0.16
                ]
                if candidates:
                    candidates.sort(key=lambda p: p[1])
                    _, cy = candidates[0]
                    if cy <= 0.865:
                        # Click 点击选择 and verify 筛选规则 modal actually opened (retry once if needed)
                        for _attempt in range(2):
                            self.click(0.850, cy, wait=0.35)
                            if self.wait_for_filter_modal(timeout=1.0):
                                return
                        raise AbortError(f"点击「{section_name} -> 点击选择」后未检测到「筛选规则」弹窗，已安全中止（防误点背包）。")
                self.scroll(drawer_x, drawer_y, ticks=-5, wait=0.20)
                continue
            if stagnant >= 2:
                break
            self.scroll(drawer_x, drawer_y, ticks=-8, wait=0.20)
        raise AbortError(f"在右侧筛选栏未找到「{section_name} -> 点击选择」，请确认处于筛选面板。")

    def is_modal_checkbox_checked(self, cx: float, cy: float) -> bool:
        """Checks whether the HSR orange checkbox on this card row (left or right column) is checked."""
        x1, x2 = (0.466, 0.492) if cx < 0.50 else (0.716, 0.742)
        y1, y2 = max(0.0, cy - 0.013), min(1.0, cy + 0.013)
        patch = self.grab_crop(x1, y1, x2, y2)
        orange = ((patch[:, :, 0] > 195) & (patch[:, :, 1] > 110) & (patch[:, :, 2] < 95)).mean()
        return float(orange) > 0.15

    def click_and_verify_checked(self, cx: float, cy: float, label: str) -> bool:
        """Ensures a modal checkbox is checked (orange); never unchecks an already-checked item."""
        if self.is_modal_checkbox_checked(cx, cy):
            return True
        self.click(cx, cy, wait=0.14)
        if self.is_modal_checkbox_checked(cx, cy):
            return True
        # Wait briefly and check once more in case of animation delay
        self.sleep(0.12)
        if self.is_modal_checkbox_checked(cx, cy):
            return True
        self.log(f"    [重试] {label} 点击后未变橙，将在下一帧重新识别勾选")
        return False

    def select_sets_in_tab(self, tab_key: str, target_sets: List[str]) -> List[str]:
        if not target_sets:
            return []
        self.click(*UI[tab_key], wait=0.30)
        remaining = set(target_sets)

        prev_img: Optional[np.ndarray] = None
        stagnant = 0
        for _ in range(26):
            if not remaining:
                break
            crop = self.grab_crop(0.24, 0.37, 0.76, 0.65)
            at_bottom = False
            if prev_img is not None:
                diff = float(np.abs(crop.astype(np.float32) - prev_img.astype(np.float32)).mean())
                if diff < 1.8:
                    stagnant += 1
                    at_bottom = True
                else:
                    stagnant = 0
            prev_img = crop

            items = self.ocr_region(0.24, 0.37, 0.76, 0.65)
            y_max = 0.635 if at_bottom else 0.615
            for cx, cy, txt in items:
                if not (0.382 <= cy <= y_max) or txt.isdigit():
                    continue
                matched = match_set_name(txt, remaining)
                if matched:
                    if self.click_and_verify_checked(cx, cy, matched):
                        self.log(f"    [套装] {matched} ✓")
                        remaining.remove(matched)
                    if not remaining:
                        break

            if not remaining or stagnant >= 2:
                break
            self.scroll(*UI["scroll_center"], ticks=-4, wait=0.28)

        return sorted(remaining)

    def select_main_stats(self, main_stats: Dict[str, List[str]]) -> List[str]:
        missing: List[str] = []
        for part in PART_ORDER:
            targets = main_stats.get(part)
            if not targets:
                continue
            # Each part tab opens cleanly at the top — do NOT fast-scroll up (avoids Unity elastic bounce!)
            self.click(*PART_TABS[part], wait=0.28)
            remaining = set(targets)
            prev_img: Optional[np.ndarray] = None
            stagnant = 0

            for _ in range(8):
                if not remaining:
                    break
                # Wide y-range (0.38..0.69) covers Row 1 (y~0.415) through Row 5 (y~0.655) with zero clipping!
                crop = self.grab_crop(0.24, 0.38, 0.76, 0.69)
                at_bottom = False
                if prev_img is not None:
                    diff = float(np.abs(crop.astype(np.float32) - prev_img.astype(np.float32)).mean())
                    if diff < 1.8:
                        stagnant += 1
                        at_bottom = True
                    else:
                        stagnant = 0
                prev_img = crop

                items = self.ocr_region(0.24, 0.38, 0.76, 0.69)
                y_max = 0.675 if at_bottom else 0.665
                for cx, cy, txt in items:
                    if not (0.395 <= cy <= y_max):
                        continue
                    matched = match_stat_name(txt, remaining, MAIN_STAT_ALIASES)
                    if matched:
                        if self.click_and_verify_checked(cx, cy, f"{part}·{matched}"):
                            self.log(f"    [主属性·{part}] {matched} ✓")
                            remaining.remove(matched)
                        if not remaining:
                            break

                if not remaining or stagnant >= 2:
                    break
                self.scroll(*UI["scroll_center"], ticks=-4, wait=0.30)

            for m in sorted(remaining):
                missing.append(f"{part}·{m}")

        self.click(*UI["modal_confirm"], wait=0.38)
        return missing

    def select_sub_stats(self, sub_stats: List[str], min_count: int) -> List[str]:
        if not sub_stats:
            return []
        self.click(*UI["sub_include"], wait=0.14)

        num_items = self.ocr_region(0.560, 0.335, 0.600, 0.380)
        cur_num = 1
        for _, _, txt in num_items:
            if txt.isdigit():
                cur_num = int(txt)
                break
        if min_count > cur_num:
            for _ in range(min_count - cur_num):
                self.click(*UI["sub_plus"], wait=0.12)
        elif min_count < cur_num:
            for _ in range(cur_num - min_count):
                self.click(*UI["sub_minus"], wait=0.12)
        self.log(f"    [副属性] 有效词条数: {min_count}")

        remaining = set(sub_stats)
        for pass_idx in range(3):
            if not remaining:
                break
            items = self.ocr_region(0.24, 0.37, 0.76, 0.68)
            for cx, cy, txt in items:
                if not (0.380 <= cy <= 0.665):
                    continue
                matched = match_stat_name(txt, remaining, SUB_STAT_ALIASES)
                if matched:
                    if self.click_and_verify_checked(cx, cy, matched):
                        self.log(f"    [副属性] {matched} ✓")
                        remaining.remove(matched)
                    if not remaining:
                        break
            if remaining and pass_idx < 2:
                self.scroll(*UI["scroll_center"], ticks=-5, wait=0.28)

        self.click(*UI["modal_confirm"], wait=0.38)
        return sorted(remaining)

    def save_filter_preset(self, preset_name: str) -> None:
        if self.preset_full:
            return
        self.log(f"  [保存方案] 保存为「{preset_name}」...")
        self.click(*UI["save_preset_btn"], wait=0.45)

        popup = self.ocr_region(0.22, 0.22, 0.78, 0.82)
        all_txt = " ".join(t for _, _, t in popup)
        if any(k in all_txt for k in ("上限", "已满", "最多")):
            self.log("  [保存方案] 游戏内筛选方案已达 30 个上限，后续步骤将自动跳过保存、继续锁定。")
            self.preset_full = True
            for cx, cy, txt in popup:
                if txt in ("确认", "取消"):
                    self.click(cx, cy, wait=0.25)
                    break
            return

        confirm_pos: Optional[Tuple[float, float]] = None
        input_pos: Optional[Tuple[float, float]] = None
        for cx, cy, txt in popup:
            if txt in ("确认", "确定", "确认保存", "保存") and cy > 0.55:
                confirm_pos = (cx, cy)
            elif any(k in txt for k in ("输入", "方案", "名称")) and 0.35 <= cy <= 0.60:
                input_pos = (cx, cy)

        if confirm_pos is not None:
            ix, iy = input_pos if input_pos is not None else (0.500, 0.470)
            self.click(ix, iy, wait=0.12)
            self.send_key(ord("A"), ctrl=True)
            self.send_key(win32con.VK_BACK)
            self.paste_text(preset_name)
            self.sleep(0.14)
            self.click(confirm_pos[0], confirm_pos[1], wait=0.38)
        else:
            # When preset count is already at the 30-slot cap, HSR shows a toast without opening the naming modal
            self.log("  [保存方案] 未弹出保存窗口（游戏内方案可能已达 30 个上限），后续步骤自动跳过保存、继续锁定。")
            self.preset_full = True

    def _click_drawer_quick_action(self, action_text: str) -> None:
        """Clicks 切换锁定 or 切换弃置 in the right-hand filter drawer."""
        drawer_x, drawer_y = 0.850, 0.500
        pos: Optional[Tuple[float, float]] = None

        items = self.ocr_region(0.70, 0.13, 0.99, 0.875)
        for cx, cy, txt in items:
            if txt == action_text and 0.14 <= cy <= 0.865:
                pos = (cx, cy)
                break

        if pos is None:
            for _ in range(3):
                self.scroll(drawer_x, drawer_y, ticks=-40, wait=0.28, fast=True)
                items = self.ocr_region(0.70, 0.13, 0.99, 0.875)
                for cx, cy, txt in items:
                    if txt == action_text and 0.14 <= cy <= 0.865:
                        pos = (cx, cy)
                        break
                if pos is not None:
                    break

        if pos is None:
            raise AbortError(f"在右侧筛选栏底部未找到「{action_text}」按钮。")
        self.log(f"  [{action_text}] 点击按钮 @ ({pos[0]:.3f}, {pos[1]:.3f})")
        self.click(pos[0], pos[1], wait=0.55)

    def _click_toggle_lock_button(self) -> None:
        self._click_drawer_quick_action("切换锁定")

    def click_toggle_lock_and_confirm(self) -> bool:
        """Blast-scrolls to bottom, clicks 切换锁定 -> 确认锁定. Returns True if locked any."""
        self.log("  [快速锁定] 滚到底部并点击「切换锁定」...")
        self._click_toggle_lock_button()

        popup = self.ocr_region(0.22, 0.22, 0.78, 0.82)
        confirm_pos: Optional[Tuple[float, float]] = None
        cancel_pos: Optional[Tuple[float, float]] = None
        for cx, cy, txt in popup:
            if "确认锁定" in txt or txt == "确认":
                confirm_pos = (cx, cy)
            elif txt == "取消":
                cancel_pos = (cx, cy)

        if confirm_pos is not None:
            self.log("  [快速锁定] 点击「确认锁定」")
            self.click(confirm_pos[0], confirm_pos[1], wait=0.40)
            return True
        if cancel_pos is not None:
            self.log("  [快速锁定] 无新的未锁定遗器，关闭弹窗")
            self.click(cancel_pos[0], cancel_pos[1], wait=0.25)
            return False
        self.log("  [快速锁定] 无匹配遗器（未弹出确认框）")
        return False

    def run_step(
        self,
        step: dict,
        only_5star: bool,
        auto_lock: bool,
        save_preset: bool = False,
        preset_prefix: str = "",
    ) -> None:
        idx = step.get("step", step.get("name", "?"))
        custom_name = str(step.get("preset_name", "")).strip()
        preset_label = custom_name if custom_name else (f"{preset_prefix}{idx:02d}" if isinstance(idx, int) else f"{preset_prefix}EX")
        self.log(f"\n── 第 {idx} 步 [{preset_label}] ({'/'.join(step['parts'])}) ──")

        self.click(*UI["reset_btn"], wait=0.28)
        if only_5star:
            self.click(*UI["rarity_5"], wait=0.12)

        missing_sub: List[str] = []
        if step["sub_stats"]:
            self.open_drawer_section("副属性")
            missing_sub = self.select_sub_stats(step["sub_stats"], step["sub_min_count"])

        self.open_drawer_section("主属性")
        missing_main = self.select_main_stats(step["main_stats"])

        missing_sets: List[str] = []
        if step["cavern_sets"] or step["planar_sets"]:
            self.open_drawer_section("套装")
            missing_sets.extend(self.select_sets_in_tab("tab_cavern", step["cavern_sets"]))
            missing_sets.extend(self.select_sets_in_tab("tab_planar", step["planar_sets"]))
            self.click(*UI["modal_confirm"], wait=0.38)

        if missing_sets or missing_main or missing_sub:
            msg = f"第 {idx} 步有未识别项："
            if missing_sets:
                msg += f" 套装{missing_sets}"
            if missing_main:
                msg += f" 主属性{missing_main}"
            if missing_sub:
                msg += f" 副属性{missing_sub}"
            self.log(f"  [警告] {msg}")
            if self.confirm_fn:
                self._last_pos = None
                act = self.confirm_fn(msg + "\n\n请在游戏内手动补勾并锁定，然后点「确定」继续下一步。")
                if act != "ok":
                    raise AbortError("用户取消继续。")
                focus_hsr_window(self.hwnd)
                self.sleep(0.6)
                self._last_pos = None
                return
            raise AbortError(msg)

        if save_preset:
            self.save_filter_preset(preset_label)

        if auto_lock:
            self.click_toggle_lock_and_confirm()
            self.log(f"  ✓ 第 {idx} 步完成")
        else:
            self._last_pos = None
            if self.confirm_fn:
                act = self.confirm_fn(f"第 {idx} 步条件已全部勾好！\n确认无误后点「确定」自动切回游戏锁定并继续。")
                if act != "ok":
                    raise AbortError("用户取消继续。")
                focus_hsr_window(self.hwnd)
                self.sleep(0.5)
                self._last_pos = None
                self.click_toggle_lock_and_confirm()
                self.log(f"  ✓ 第 {idx} 步完成")

    # ------------------------------------------------------------------
    # Baseline navigation helpers (all tasks start from 背包 -> 遗器)
    # ------------------------------------------------------------------
    def is_filter_drawer_open(self) -> bool:
        items = self.ocr_region(0.75, 0.87, 0.98, 0.96)
        return any("筛选方案" in t or "保存" in t for _, _, t in items)

    def ensure_bag_filter_open(self) -> None:
        """From 背包 -> 遗器 baseline, opens the right-hand filter drawer if not already open."""
        if self.is_filter_drawer_open():
            return
        self.log("  [界面导航] 打开筛选面板...")
        self.click(*UI["bag_filter_btn"], wait=0.40)
        if not self.is_filter_drawer_open():
            raise AbortError("未能打开筛选面板，请确认当前停留在【背包 → 遗器】页面。")

    def enter_salvage_page(self) -> None:
        """From 背包 -> 遗器 baseline (or already in 遗器分解), ensures we are on 遗器分解."""
        top_txt = " ".join(t for _, _, t in self.ocr_region(0.02, 0.02, 0.25, 0.14))
        if "遗器分解" in top_txt or "分解" in top_txt:
            return
        self.log("  [界面导航] 从背包遗器页进入【遗器分解】...")
        self.click(*UI["bag_salvage_btn"], wait=0.55)
        top_txt = " ".join(t for _, _, t in self.ocr_region(0.02, 0.02, 0.25, 0.14))
        if "分解" not in top_txt:
            raise AbortError("未能进入【遗器分解】页面，请确认起始画面在【背包 → 遗器】页面。")

    def return_to_bag_relics(self) -> None:
        """Closes 遗器分解 back to 背包 -> 遗器 baseline."""
        top_txt = " ".join(t for _, _, t in self.ocr_region(0.02, 0.02, 0.25, 0.14))
        if "分解" in top_txt:
            self.click(*UI["page_close_x"], wait=0.45)

    # ------------------------------------------------------------------
    # Optional Workflow 2: Unlock ALL 0-level relics (from 背包 -> 遗器)
    # ------------------------------------------------------------------
    def run_unlock_all_lv0(self, progress_cb: Optional[Callable[[float], None]] = None) -> None:
        self.log("\n══ 开始执行：全部解除锁定（仅限 0 级遗器） ══")
        self.enter_salvage_page()

        # Open filter drawer on salvage page if not already open
        if not self.is_filter_drawer_open():
            self.log("  [界面导航] 打开遗器分解筛选面板...")
            self.click(*UI["salvage_filter_btn"], wait=0.40)

        # Reset filter, switch to 状态 tab, select 已锁定, then switch BACK to 属性 tab!
        self.click(*UI["reset_btn"], wait=0.30)
        self.click(*UI["tab_status"], wait=0.25)

        items = self.ocr_region(0.70, 0.13, 0.99, 0.65)
        locked_pos = None
        for cx, cy, txt in items:
            if txt == "已锁定":
                locked_pos = (cx, cy)
                break
        if locked_pos is None:
            raise AbortError("在「状态」页签下未找到「已锁定」选项。")
        self.log("  [状态筛选] 勾选「已锁定」")
        self.click(locked_pos[0], locked_pos[1], wait=0.30)

        # CRITICAL: 切换锁定 button lives in the 属性 tab!
        self.log("  [界面导航] 切回「属性」页签以操作「切换锁定」...")
        self.click(*UI["tab_attr"], wait=0.30)

        # Loop batch unlock (max 500 per batch) until toast 没有符合条件的对象 or no popup
        for batch in range(1, 25):
            self.log(f"  [批量解锁] 第 {batch} 轮...")
            self._click_toggle_lock_button()

            popup = self.ocr_region(0.22, 0.18, 0.78, 0.82)
            all_txt = " ".join(t for _, _, t in popup)
            if "没有符合条件" in all_txt:
                self.log("  ✓ 已无更多可解锁的 0 级遗器，全部解锁完成！")
                break

            unlock_radio = None
            confirm_btn = None
            cancel_btn = None
            for cx, cy, txt in popup:
                if "批量解锁" in txt:
                    unlock_radio = (cx, cy)
                elif "确认解锁" in txt:
                    confirm_btn = (cx, cy)
                elif txt == "取消":
                    cancel_btn = (cx, cy)

            if unlock_radio is None and confirm_btn is None:
                self.log("  ✓ 未弹出解锁确认框（已全部解锁完毕）！")
                break

            # If popup defaulted to 批量锁定 instead of 批量解锁, switch radio first
            if confirm_btn is None and unlock_radio is not None:
                self.click(unlock_radio[0], unlock_radio[1], wait=0.25)
                popup = self.ocr_region(0.22, 0.55, 0.78, 0.82)
                for cx, cy, txt in popup:
                    if "确认解锁" in txt or txt == "确认":
                        confirm_btn = (cx, cy)
                        break

            if confirm_btn is not None:
                self.log(f"  [批量解锁] 点击「确认解锁」(第 {batch} 轮)")
                self.click(confirm_btn[0], confirm_btn[1], wait=0.65)
                if progress_cb:
                    progress_cb(min(95.0, batch * 15.0))
            else:
                if cancel_btn is not None:
                    self.click(cancel_btn[0], cancel_btn[1], wait=0.25)
                self.log("  ✓ 已无更多可解锁的 0 级遗器，全部解锁完成！")
                break

        # Reset filter and return to 背包 -> 遗器 baseline
        self.click(*UI["reset_btn"], wait=0.25)
        self.return_to_bag_relics()
        if progress_cb:
            progress_cb(100.0)

    # ------------------------------------------------------------------
    # Optional Workflow 3: Apply saved presets & lock (from 背包 -> 遗器)
    # ------------------------------------------------------------------
    def run_apply_saved_presets(
        self,
        preset_names: List[str],
        progress_cb: Optional[Callable[[float], None]] = None,
    ) -> None:
        targets = [n.strip() for n in preset_names if n.strip()]
        if not targets:
            raise AbortError("没有可轮询的方案名称。")
        remaining = set(targets)
        total = len(remaining)
        done_count = 0
        skip_notches = 0
        retried_from_top = False

        self.log(f"\n══ 开始执行：一键轮询已存方案（共 {total} 个，智能顺序免重复滑动） ══")
        self.ensure_bag_filter_open()

        while remaining:
            self.click(*UI["preset_list_btn"], wait=0.50)

            # Fast-skip already-cleared top region with a safe 2-notch cushion (0 on first pass so top item 30 is always checked!)
            if skip_notches > 2:
                self.scroll(*UI["presets_left_scroll"], ticks=-(skip_notches - 2), wait=0.22, fast=True)

            picked_name: Optional[str] = None
            picked_y: float = 0.0
            prev_img: Optional[np.ndarray] = None
            stagnant = 0

            for _ in range(30):
                # Top edge starts at y=0.08 so the very first preset (e.g. "30" at y~0.105) is never clipped!
                crop = self.grab_crop(0.02, 0.08, 0.25, 0.87)
                if prev_img is not None:
                    diff = float(np.abs(crop.astype(np.float32) - prev_img.astype(np.float32)).mean())
                    stagnant = stagnant + 1 if diff < 1.5 else 0
                prev_img = crop

                items = self.ocr_region(0.02, 0.08, 0.25, 0.87)
                matches = [
                    (cy, txt.strip())
                    for _, cy, txt in items
                    if txt.strip() in remaining and 0.09 <= cy <= 0.85
                ]
                if matches:
                    matches.sort(key=lambda x: x[0])
                    picked_y, picked_name = matches[0]
                    break
                if stagnant >= 2:
                    break
                self.scroll(*UI["presets_left_scroll"], ticks=-5, wait=0.18, fast=True)
                skip_notches += 4

            if picked_name is None:
                if not retried_from_top and skip_notches > 0:
                    # Fallback safety sweep: go back to the very top to catch any missed top item
                    self.log(f"  [兜底检查] 回到最顶部复查剩余方案：{sorted(remaining)}")
                    retried_from_top = True
                    skip_notches = 0
                    self.click(*UI["page_close_x"], wait=0.35)
                    continue
                self.log(f"  [提示] 列表中未找到剩余方案：{sorted(remaining)}，结束轮询。")
                self.click(*UI["page_close_x"], wait=0.30)
                break

            retried_from_top = False
            done_count += 1
            remaining.remove(picked_name)
            self.log(f"\n── 应用已存方案 [{picked_name}] ({done_count}/{total}) ──")
            self.click(0.12, picked_y, wait=0.22)
            self.click(*UI["presets_apply_btn"], wait=0.65)

            self.click_toggle_lock_and_confirm()
            if progress_cb:
                progress_cb(done_count / total * 100.0)

        self.click(*UI["reset_btn"], wait=0.22)
        self.log("\n✓ 已存方案全部轮询锁定完成！")

    # ------------------------------------------------------------------
    # Optional Workflow 4: Mark all unlocked & non-discarded 0-level relics as 弃置
    # (Safe: never clicks 分解; user performs final 1-click salvage themselves)
    # ------------------------------------------------------------------
    def run_mark_discard_lv0(self, progress_cb: Optional[Callable[[float], None]] = None) -> None:
        self.log("\n══ 开始执行：一键将未锁定、未弃置 0 级遗器设为「弃置」 ══")
        self.enter_salvage_page()

        if not self.is_filter_drawer_open():
            self.log("  [界面导航] 打开遗器分解筛选面板...")
            self.click(*UI["salvage_filter_btn"], wait=0.40)

        # Reset -> 状态 tab -> check 未锁定 + 未弃置 -> switch back to 属性 tab
        self.click(*UI["reset_btn"], wait=0.30)
        self.click(*UI["tab_status"], wait=0.28)

        items = self.ocr_region(0.70, 0.13, 0.99, 0.65)
        unlocked_pos = None
        undiscarded_pos = None
        for cx, cy, txt in items:
            if txt == "未锁定":
                unlocked_pos = (cx, cy)
            elif txt == "未弃置":
                undiscarded_pos = (cx, cy)

        if unlocked_pos is None or undiscarded_pos is None:
            raise AbortError("在「状态」页签下未找到「未锁定」或「未弃置」选项。")

        self.log("  [状态筛选] 勾选「未锁定」+「未弃置」")
        self.click(unlocked_pos[0], unlocked_pos[1], wait=0.25)
        self.click(undiscarded_pos[0], undiscarded_pos[1], wait=0.25)

        self.log("  [界面导航] 切回「属性」页签以操作「切换弃置」...")
        self.click(*UI["tab_attr"], wait=0.30)

        # Loop batch mark-discard (max 500 per batch) until 没有符合条件的对象 or no popup
        for batch in range(1, 25):
            self.log(f"  [批量弃置] 第 {batch} 轮...")
            self._click_drawer_quick_action("切换弃置")

            popup = self.ocr_region(0.22, 0.18, 0.78, 0.82)
            all_txt = " ".join(t for _, _, t in popup)
            if "没有符合条件" in all_txt:
                self.log("  ✓ 所有未锁定 0 级遗器均已标为「弃置」！")
                break

            discard_radio = None
            confirm_btn = None
            cancel_btn = None
            for cx, cy, txt in popup:
                if "批量弃置" in txt:
                    discard_radio = (cx, cy)
                elif "确认弃置" in txt or txt == "确认":
                    confirm_btn = (cx, cy)
                elif txt == "取消":
                    cancel_btn = (cx, cy)

            if discard_radio is None and confirm_btn is None:
                self.log("  ✓ 未弹出弃置确认框（已全部标记完成）！")
                break

            if confirm_btn is None and discard_radio is not None:
                self.click(discard_radio[0], discard_radio[1], wait=0.25)
                popup = self.ocr_region(0.22, 0.55, 0.78, 0.82)
                for cx, cy, txt in popup:
                    if "确认弃置" in txt or txt == "确认":
                        confirm_btn = (cx, cy)
                        break

            if confirm_btn is not None:
                self.log(f"  [批量弃置] 点击「确认弃置」(第 {batch} 轮)")
                self.click(confirm_btn[0], confirm_btn[1], wait=0.65)
                if progress_cb:
                    progress_cb(min(95.0, batch * 15.0))
            else:
                if cancel_btn is not None:
                    self.click(cancel_btn[0], cancel_btn[1], wait=0.25)
                self.log("  ✓ 所有未锁定 0 级遗器均已标为「弃置」！")
                break

        # Reset filter and close filter drawer, staying on 遗器分解 so user can 1-click salvage discarded relics
        self.click(*UI["reset_btn"], wait=0.25)
        if self.is_filter_drawer_open():
            self.click(*UI["salvage_filter_btn"], wait=0.30)
        if progress_cb:
            progress_cb(100.0)
        self.log("✓ 批量标为弃置完成！请直接在当前「遗器分解」页面点击快速选择/分解已弃置遗器。")
