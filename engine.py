# -*- coding: utf-8 -*-
"""
Core automation engine for HSR Relic Auto-Filter & Lock.
Pure foreground OCR + simulated mouse clicks; never reads/writes game memory.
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
import win32con
import win32gui
from PIL import Image
from pynput import keyboard
from rapidocr_onnxruntime import RapidOCR

ctypes.windll.user32.SetProcessDPIAware()

UI = {
    "set_entry": (0.850, 0.211),
    "rarity_5": (0.948, 0.328),
    "main_entry": (0.850, 0.440),
    "sub_entry": (0.850, 0.567),
    "toggle_lock": (0.788, 0.691),
    "reset_btn": (0.736, 0.917),
    "save_preset_btn": (0.935, 0.918),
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
    """Directory where the exe (or script) resides; user-editable configs live here."""
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent


def get_bundled_resource(name: str) -> Path:
    """Path to a bundled read-only resource inside PyInstaller _MEIPASS or script dir."""
    if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
        return Path(sys._MEIPASS) / name
    return Path(__file__).resolve().parent / name


def ensure_default_plans_file() -> Path:
    """Ensures plans.json exists next to the exe/script; copies bundled default if missing."""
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

    def check_mouse_hijack(self) -> None:
        if self._last_pos is not None:
            cx, cy = win32api.GetCursorPos()
            lx, ly = self._last_pos
            if abs(cx - lx) > 130 or abs(cy - ly) > 130:
                raise AbortError("检测到手动移动鼠标，已自动停止。")

    def click(self, nx: float, ny: float, wait: float = 0.16) -> None:
        self.ensure_foreground()
        self.check_mouse_hijack()
        px, py = self.to_px(nx, ny)
        win32api.SetCursorPos((px, py))
        self._last_pos = (px, py)
        time.sleep(0.025)
        win32api.mouse_event(win32con.MOUSEEVENTF_LEFTDOWN, 0, 0, 0, 0)
        time.sleep(0.035)
        win32api.mouse_event(win32con.MOUSEEVENTF_LEFTUP, 0, 0, 0, 0)
        self.sleep(wait)

    def scroll(self, nx: float, ny: float, ticks: int, wait: float = 0.22, fast: bool = False) -> None:
        self.ensure_foreground()
        self.check_mouse_hijack()
        px, py = self.to_px(nx, ny)
        win32api.SetCursorPos((px, py))
        self._last_pos = (px, py)
        time.sleep(0.02)
        if fast:
            # Blast-scroll in larger wheel chunks to reach top/bottom almost instantly
            chunk = -600 if ticks < 0 else 600
            reps = max(1, (abs(ticks) + 4) // 5)
            for _ in range(reps):
                self.stopper.check()
                win32api.mouse_event(win32con.MOUSEEVENTF_WHEEL, 0, 0, chunk, 0)
                time.sleep(0.015)
        else:
            step = -120 if ticks < 0 else 120
            for _ in range(abs(ticks)):
                self.stopper.check()
                win32api.mouse_event(win32con.MOUSEEVENTF_WHEEL, 0, 0, step, 0)
                time.sleep(0.02)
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

    def open_drawer_section(self, section_name: str) -> None:
        drawer_x, drawer_y = 0.850, 0.500
        # Fast scroll to top of drawer
        self.scroll(drawer_x, drawer_y, ticks=40, wait=0.18, fast=True)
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
                        self.click(0.850, cy, wait=0.30)
                        return
                self.scroll(drawer_x, drawer_y, ticks=-5, wait=0.18)
                continue
            if stagnant >= 2:
                break
            self.scroll(drawer_x, drawer_y, ticks=-8, wait=0.18)
        raise AbortError(f"在右侧筛选栏未找到「{section_name} -> 点击选择」，请确认处于筛选面板。")

    def select_sets_in_tab(self, tab_key: str, target_sets: List[str]) -> List[str]:
        if not target_sets:
            return []
        self.click(*UI[tab_key], wait=0.25)
        remaining = set(target_sets)
        self.scroll(*UI["scroll_center"], ticks=30, wait=0.20, fast=True)

        prev_img: Optional[np.ndarray] = None
        stagnant = 0
        for _ in range(24):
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
                    self.log(f"    [套装] {matched}")
                    self.click(cx, cy, wait=0.12)
                    remaining.remove(matched)
                    if not remaining:
                        break

            if not remaining or stagnant >= 2:
                break
            self.scroll(*UI["scroll_center"], ticks=-4, wait=0.22)

        return sorted(remaining)

    def select_main_stats(self, main_stats: Dict[str, List[str]]) -> List[str]:
        missing: List[str] = []
        for part in PART_ORDER:
            targets = main_stats.get(part)
            if not targets:
                continue
            self.click(*PART_TABS[part], wait=0.22)
            remaining = set(targets)
            self.scroll(*UI["scroll_center"], ticks=12, wait=0.16, fast=True)
            prev_img: Optional[np.ndarray] = None
            stagnant = 0

            for _ in range(8):
                if not remaining:
                    break
                crop = self.grab_crop(0.24, 0.42, 0.76, 0.68)
                at_bottom = False
                if prev_img is not None:
                    diff = float(np.abs(crop.astype(np.float32) - prev_img.astype(np.float32)).mean())
                    if diff < 1.8:
                        stagnant += 1
                        at_bottom = True
                    else:
                        stagnant = 0
                prev_img = crop

                items = self.ocr_region(0.24, 0.42, 0.76, 0.68)
                y_max = 0.665 if at_bottom else 0.645
                for cx, cy, txt in items:
                    if not (0.430 <= cy <= y_max):
                        continue
                    matched = match_stat_name(txt, remaining, MAIN_STAT_ALIASES)
                    if matched:
                        self.log(f"    [主属性·{part}] {matched}")
                        self.click(cx, cy, wait=0.12)
                        remaining.remove(matched)
                        if not remaining:
                            break

                if not remaining or stagnant >= 2:
                    break
                self.scroll(*UI["scroll_center"], ticks=-4, wait=0.20)

            for m in sorted(remaining):
                missing.append(f"{part}·{m}")

        self.click(*UI["modal_confirm"], wait=0.30)
        return missing

    def select_sub_stats(self, sub_stats: List[str], min_count: int) -> List[str]:
        if not sub_stats:
            return []
        self.click(*UI["sub_include"], wait=0.12)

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
        self.scroll(*UI["scroll_center"], ticks=12, wait=0.18, fast=True)
        for pass_idx in range(3):
            if not remaining:
                break
            items = self.ocr_region(0.24, 0.37, 0.76, 0.68)
            for cx, cy, txt in items:
                if not (0.380 <= cy <= 0.665):
                    continue
                matched = match_stat_name(txt, remaining, SUB_STAT_ALIASES)
                if matched:
                    self.log(f"    [副属性] {matched}")
                    self.click(cx, cy, wait=0.12)
                    remaining.remove(matched)
                    if not remaining:
                        break
            if remaining and pass_idx < 2:
                self.scroll(*UI["scroll_center"], ticks=-6, wait=0.20)

        self.click(*UI["modal_confirm"], wait=0.30)
        return sorted(remaining)

    def save_filter_preset(self, preset_name: str) -> None:
        if self.preset_full:
            return
        self.log(f"  [保存方案] 保存为「{preset_name}」...")
        self.click(*UI["save_preset_btn"], wait=0.45)

        popup = self.ocr_region(0.22, 0.22, 0.78, 0.82)
        all_txt = " ".join(t for _, _, t in popup)
        if "上限" in all_txt or "已满" in all_txt:
            self.log("  [保存方案] 方案数量已达上限，后续步骤自动跳过保存。")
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
            self.type_ascii(preset_name)
            self.sleep(0.12)
            self.click(confirm_pos[0], confirm_pos[1], wait=0.38)
        else:
            self.log("  [保存方案] 未见命名弹窗，继续锁定。")

    def click_toggle_lock_and_confirm(self) -> None:
        """Blast-scrolls right drawer directly to bottom in one go, then clicks 切换锁定 -> 确认锁定."""
        drawer_x, drawer_y = 0.850, 0.500
        pos: Optional[Tuple[float, float]] = None

        # Blast straight to bottom (up to 3 fast bursts for very long 25+ set lists)
        for attempt in range(3):
            self.scroll(drawer_x, drawer_y, ticks=-55, wait=0.22, fast=True)
            items = self.ocr_region(0.70, 0.13, 0.99, 0.875)
            for cx, cy, txt in items:
                if txt == "切换锁定" and 0.14 <= cy <= 0.865:
                    pos = (cx, cy)
                    break
            if pos is not None:
                break

        if pos is None:
            raise AbortError("在右侧筛选栏底部未找到「切换锁定」按钮。")

        self.log("  [快速锁定] 点击「切换锁定」...")
        self.click(pos[0], pos[1], wait=0.50)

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
        elif cancel_pos is not None:
            self.log("  [快速锁定] 无新的未锁定遗器，关闭弹窗")
            self.click(cancel_pos[0], cancel_pos[1], wait=0.28)
        else:
            self.log("  [快速锁定] 无匹配遗器（未弹出确认框），继续下一步")

    def run_step(
        self,
        step: dict,
        only_5star: bool,
        auto_lock: bool,
        save_preset: bool = False,
        preset_prefix: str = "",
    ) -> None:
        idx = step.get("step", step.get("name", "?"))
        preset_label = f"{preset_prefix}{idx:02d}" if isinstance(idx, int) else f"{preset_prefix}EX"
        self.log(f"\n── 第 {idx} 步 ({'/'.join(step['parts'])}) ──")

        # 1. Reset filter
        self.click(*UI["reset_btn"], wait=0.30)

        # 2. Optional 5-star filter
        if only_5star:
            self.click(*UI["rarity_5"], wait=0.12)

        # 3. Sub -> Main -> Sets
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
            self.click(*UI["modal_confirm"], wait=0.30)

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
                act = self.confirm_fn(msg + "\n\n请在游戏内手动补勾并锁定，然后点「确定」继续下一步，或点「取消」停止。")
                if act != "ok":
                    raise AbortError("用户取消继续。")
                self.sleep(2.5)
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
                act = self.confirm_fn(f"第 {idx} 步条件已全部勾好！\n请核对游戏画面，点「确定」执行锁定并继续下一步。")
                if act != "ok":
                    raise AbortError("用户取消继续。")
                self.sleep(2.0)
                self._last_pos = None
                self.click_toggle_lock_and_confirm()
                self.log(f"  ✓ 第 {idx} 步完成")
