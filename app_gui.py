# -*- coding: utf-8 -*-
"""
星穹遗器自动筛选锁工具 — 现代化暗色桌面端 GUI
纯前台 OCR 识别与鼠标点击，可配置化 JSON 方案，方便分享与自定义。
"""

from __future__ import annotations

import json
import os
import queue
import shutil
import subprocess
import sys
import threading
import time
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk
from typing import Dict, List, Optional

from engine import (
    AbortError,
    HSRAutomator,
    StopController,
    ensure_default_plans_file,
    find_hsr_window,
    get_app_dir,
    is_admin,
    load_plans_file,
)

APP_TITLE = "星穹遗器自动筛选锁工具 v1.0"

# HSR-inspired Astral Dark Palette
BG = "#111521"
SURFACE = "#1A2033"
SURFACE_ALT = "#232B42"
BORDER = "#2F3957"
TEXT = "#EEF2FA"
MUTED = "#98A4C0"
GOLD = "#E2C275"
GOLD_HOVER = "#F0D48D"
DANGER = "#E05A5A"
DANGER_HOVER = "#F07070"
OK_GREEN = "#52C48A"
WARN_AMBER = "#E6A23C"


DISCLAIMER_TEXT = """【当前内置筛选方案说明】
• 方案来源：水月《崩坏：星穹铁道 V4.8 遗器筛选执行方案 第八版》（对应 4.8 艾莲、耀嘉音版本）
• 默认方案：方案 A · 30 步零多锁（覆盖 34 套外圈隧洞遗器 + 26 套内圈位面饰品，共 205 次套装勾选，0 漏筛、0 多锁）
• 可选扩展：支持额外勾选「艾莲可选保留 2 条」（异端暴击衣 + 繁星冰伤球/充能绳）
• 完整流程：
  1. 在游戏内打开【背包 → 遗器】（或【遗器分解】），停在顶部「全部」部位页签，点开左下角筛选面板。
  2. （可选）若之前手动锁过大量 0 级废胚想大清洗，可先在「遗器分解」页（关闭「包含已强化遗器」）按状态「已锁定」批量解锁 0 级遗器，切勿解锁已强化成品！
  3. 点击本工具「开始运行」，3 秒内切回游戏窗口。脚本会自动完成重置 → 勾选条件 →（可选保存方案）→ 一键快速滚到底部并点击「切换锁定 → 确认锁定」。
  4. 全部步骤跑完后，由你亲自在游戏内「分解」页面一键清理剩余未锁定的 0 级遗器。

【自定义与分享配置（plans.json）】
• 首次启动会自动在程序同目录下生成 plans.json，你可直接用记事本或 VS Code 编辑步骤、增减套装与词条，或把改好的 JSON 发给朋友。
• 朋友只需点击顶部「导入 JSON」即可加载你分享的方案，并在「方案预览」页逐条核对后再运行。

【工作原理与免责声明】
• 本工具为非官方玩家自制辅助工具，与米哈游 / HoYoverse 无任何关联。
• 原理仅为前台窗口截图 OCR 识别文字（本地离线 RapidOCR）+ 前台模拟鼠标点击与滚轮，不读取/修改游戏内存，不注入进程，不修改任何游戏客户端文件，不拦截网络数据包。
• 工具永远不会点击「切换弃置」或「分解」，所有分解清理操作均交由玩家本人手动确认。
• 运行中随时按下 Esc / F12、大幅移动鼠标或切出游戏窗口都会立刻急停。
• 请自行了解并承担使用任何第三方自动化操作工具可能带来的风险。
"""


class RelicToolApp(tk.Tk):
    def __init__(self) -> None:
        super().__init__()
        self.title(APP_TITLE)
        self.geometry("920x700")
        self.minsize(820, 620)
        self.configure(bg=BG)

        self.plans_path: Path = ensure_default_plans_file()
        self.plans_data: dict = {}
        self.plan_keys: List[str] = []
        self.current_steps: List[dict] = []

        self.log_queue: queue.Queue[str] = queue.Queue()
        self.worker_thread: Optional[threading.Thread] = None
        self.stopper: Optional[StopController] = None
        self.is_running = False

        # Variables
        self.var_plan = tk.StringVar()
        self.var_start = tk.IntVar(value=1)
        self.var_end = tk.IntVar(value=30)
        self.var_only_5star = tk.BooleanVar(value=True)
        self.var_save_preset = tk.BooleanVar(value=False)
        self.var_ellen = tk.BooleanVar(value=False)
        self.var_semi = tk.BooleanVar(value=False)
        self.var_speed = tk.DoubleVar(value=1.0)
        self.var_progress = tk.DoubleVar(value=0.0)
        self.var_status = tk.StringVar(value="就绪")
        self.var_game_status = tk.StringVar(value="检测游戏窗口中...")

        self._setup_styles()
        self._build_ui()
        self._load_config(self.plans_path)
        self._poll_queues()
        self._refresh_game_status()

        self.protocol("WM_DELETE_WINDOW", self._on_close)

    def _setup_styles(self) -> None:
        style = ttk.Style(self)
        style.theme_use("clam")

        base_font = ("Microsoft YaHei UI", 10)
        bold_font = ("Microsoft YaHei UI", 10, "bold")
        title_font = ("Microsoft YaHei UI", 14, "bold")

        style.configure(".", background=BG, foreground=TEXT, font=base_font)
        style.configure("TFrame", background=BG)
        style.configure("Card.TFrame", background=SURFACE, relief="flat")
        style.configure("TLabel", background=BG, foreground=TEXT)
        style.configure("Card.TLabel", background=SURFACE, foreground=TEXT)
        style.configure("Muted.TLabel", background=SURFACE, foreground=MUTED, font=("Microsoft YaHei UI", 9))
        style.configure("Title.TLabel", background=BG, foreground=GOLD, font=title_font)

        style.configure("TNotebook", background=BG, borderwidth=0, tabmargins=[0, 0, 0, 0])
        style.configure(
            "TNotebook.Tab",
            background=SURFACE,
            foreground=MUTED,
            padding=[18, 9],
            font=bold_font,
            borderwidth=0,
        )
        style.map(
            "TNotebook.Tab",
            background=[("selected", SURFACE_ALT)],
            foreground=[("selected", GOLD)],
        )

        style.configure(
            "TCheckbutton",
            background=SURFACE,
            foreground=TEXT,
            focuscolor=SURFACE,
            indicatorbackground=BG,
            indicatorforeground=GOLD,
        )
        style.map("TCheckbutton", background=[("active", SURFACE)])

        style.configure(
            "TCombobox",
            fieldbackground=BG,
            background=SURFACE_ALT,
            foreground=TEXT,
            arrowcolor=GOLD,
            bordercolor=BORDER,
        )
        style.map(
            "TCombobox",
            fieldbackground=[("readonly", BG)],
            foreground=[("readonly", TEXT)],
            selectbackground=[("readonly", SURFACE_ALT)],
            selectforeground=[("readonly", GOLD)],
        )

        style.configure(
            "TSpinbox",
            fieldbackground=BG,
            background=SURFACE_ALT,
            foreground=TEXT,
            arrowcolor=GOLD,
            bordercolor=BORDER,
        )

        style.configure(
            "Gold.Horizontal.TProgressbar",
            troughcolor=BG,
            background=GOLD,
            bordercolor=BORDER,
            lightcolor=GOLD,
            darkcolor=GOLD,
            thickness=10,
        )

        style.configure(
            "Treeview",
            background=SURFACE,
            foreground=TEXT,
            fieldbackground=SURFACE,
            bordercolor=BORDER,
            rowheight=28,
        )
        style.configure(
            "Treeview.Heading",
            background=SURFACE_ALT,
            foreground=GOLD,
            font=bold_font,
            borderwidth=0,
        )
        style.map("Treeview", background=[("selected", SURFACE_ALT)], foreground=[("selected", GOLD)])

    def _make_btn(self, parent, text, command, primary=False, danger=False, width=None):
        bg = GOLD if primary else (DANGER if danger else SURFACE_ALT)
        fg = "#111521" if primary else TEXT
        hover = GOLD_HOVER if primary else (DANGER_HOVER if danger else "#313C5E")
        btn = tk.Button(
            parent,
            text=text,
            command=command,
            bg=bg,
            fg=fg,
            activebackground=hover,
            activeforeground=fg,
            relief="flat",
            bd=0,
            padx=14,
            pady=7,
            cursor="hand2",
            font=("Microsoft YaHei UI", 10, "bold" if (primary or danger) else "normal"),
            width=width,
        )
        btn.bind("<Enter>", lambda _: btn.configure(bg=hover) if btn["state"] != "disabled" else None)
        btn.bind("<Leave>", lambda _: btn.configure(bg=bg) if btn["state"] != "disabled" else None)
        return btn

    def _build_ui(self) -> None:
        # Top Header Bar
        header = ttk.Frame(self, padding=(18, 14, 18, 8))
        header.pack(fill="x")

        left_h = ttk.Frame(header)
        left_h.pack(side="left", fill="x", expand=True)
        ttk.Label(left_h, text="✦ 星穹遗器自动筛选锁工具", style="Title.TLabel").pack(anchor="w")
        self.lbl_sub = tk.Label(
            left_h,
            text="内置水月 V4.8 30步零多锁方案 · 支持自定义 JSON 配置与分享 · 随时按 Esc / F12 急停",
            bg=BG,
            fg=MUTED,
            font=("Microsoft YaHei UI", 9),
        )
        self.lbl_sub.pack(anchor="w", pady=(2, 0))

        right_h = ttk.Frame(header)
        right_h.pack(side="right")
        admin_txt = "管理员权限 ✓" if is_admin() else "非管理员 ⚠"
        admin_col = OK_GREEN if is_admin() else WARN_AMBER
        tk.Label(
            right_h,
            text=admin_txt,
            bg=SURFACE,
            fg=admin_col,
            font=("Microsoft YaHei UI", 9, "bold"),
            padx=10,
            pady=4,
        ).pack(side="right", padx=(6, 0))

        self.lbl_game = tk.Label(
            right_h,
            textvariable=self.var_game_status,
            bg=SURFACE,
            fg=MUTED,
            font=("Microsoft YaHei UI", 9),
            padx=10,
            pady=4,
        )
        self.lbl_game.pack(side="right")

        # Main Notebook
        nb = ttk.Notebook(self)
        nb.pack(fill="both", expand=True, padx=18, pady=(4, 14))

        tab_run = ttk.Frame(nb, padding=(12, 12))
        tab_preview = ttk.Frame(nb, padding=(12, 12))
        tab_about = ttk.Frame(nb, padding=(12, 12))

        nb.add(tab_run, text="  运行与配置  ")
        nb.add(tab_preview, text="  方案预览  ")
        nb.add(tab_about, text="  说明与声明  ")

        self._build_run_tab(tab_run)
        self._build_preview_tab(tab_preview)
        self._build_about_tab(tab_about)

    def _build_run_tab(self, parent: ttk.Frame) -> None:
        # Card 1: Config & Plan Selection
        card1 = tk.Frame(parent, bg=SURFACE, highlightbackground=BORDER, highlightthickness=1, padx=14, pady=12)
        card1.pack(fill="x", pady=(0, 10))

        row1 = tk.Frame(card1, bg=SURFACE)
        row1.pack(fill="x", pady=(0, 8))
        tk.Label(row1, text="筛选方案：", bg=SURFACE, fg=TEXT, font=("Microsoft YaHei UI", 10, "bold")).pack(side="left")
        self.cmb_plan = ttk.Combobox(row1, textvariable=self.var_plan, state="readonly", width=44)
        self.cmb_plan.pack(side="left", padx=(6, 10))
        self.cmb_plan.bind("<<ComboboxSelected>>", lambda _: self._on_plan_changed())

        self._make_btn(row1, "导入 JSON", self._import_json).pack(side="left", padx=(0, 6))
        self._make_btn(row1, "打开配置目录", self._open_config_dir).pack(side="left")

        self.lbl_config_info = tk.Label(card1, text="", bg=SURFACE, fg=MUTED, font=("Microsoft YaHei UI", 9))
        self.lbl_config_info.pack(anchor="w")

        # Card 2: Options
        card2 = tk.Frame(parent, bg=SURFACE, highlightbackground=BORDER, highlightthickness=1, padx=14, pady=12)
        card2.pack(fill="x", pady=(0, 10))

        opt_row1 = tk.Frame(card2, bg=SURFACE)
        opt_row1.pack(fill="x", pady=(0, 8))
        ttk.Checkbutton(opt_row1, text="只筛选 5 星遗器（推荐）", variable=self.var_only_5star).pack(side="left", padx=(0, 18))
        ttk.Checkbutton(opt_row1, text="同时按序号保存为游戏内筛选方案 (01~30)", variable=self.var_save_preset).pack(side="left", padx=(0, 18))
        ttk.Checkbutton(opt_row1, text="追加艾莲可选 2 条", variable=self.var_ellen).pack(side="left")

        opt_row2 = tk.Frame(card2, bg=SURFACE)
        opt_row2.pack(fill="x")
        tk.Label(opt_row2, text="步骤范围：", bg=SURFACE, fg=TEXT).pack(side="left")
        ttk.Spinbox(opt_row2, from_=1, to=99, textvariable=self.var_start, width=5).pack(side="left", padx=(4, 4))
        tk.Label(opt_row2, text="至", bg=SURFACE, fg=MUTED).pack(side="left", padx=2)
        ttk.Spinbox(opt_row2, from_=1, to=99, textvariable=self.var_end, width=5).pack(side="left", padx=(4, 18))

        tk.Label(opt_row2, text="操作速度：", bg=SURFACE, fg=TEXT).pack(side="left")
        scale = tk.Scale(
            opt_row2,
            from_=0.7,
            to=1.5,
            resolution=0.1,
            orient="horizontal",
            variable=self.var_speed,
            bg=SURFACE,
            fg=GOLD,
            troughcolor=BG,
            highlightthickness=0,
            length=120,
            showvalue=True,
        )
        scale.pack(side="left", padx=(4, 18))

        ttk.Checkbutton(opt_row2, text="半自动（每步弹窗确认后再锁定）", variable=self.var_semi).pack(side="left")

        # Card 3: Action Bar + Progress
        action_bar = tk.Frame(parent, bg=BG)
        action_bar.pack(fill="x", pady=(2, 10))

        self.btn_start = self._make_btn(action_bar, "▶  开始运行（3 秒后自动接管）", self._start_run, primary=True)
        self.btn_start.pack(side="left", padx=(0, 10))

        self.btn_stop = self._make_btn(action_bar, "■  紧急停止 (Esc / F12)", self._stop_run, danger=True)
        self.btn_stop.pack(side="left")
        self.btn_stop.configure(state="disabled")

        self.lbl_status = tk.Label(action_bar, textvariable=self.var_status, bg=BG, fg=GOLD, font=("Microsoft YaHei UI", 10, "bold"))
        self.lbl_status.pack(side="right")

        self.pbar = ttk.Progressbar(parent, variable=self.var_progress, maximum=100, style="Gold.Horizontal.TProgressbar")
        self.pbar.pack(fill="x", pady=(0, 10))

        # Log Console
        log_frame = tk.Frame(parent, bg=SURFACE, highlightbackground=BORDER, highlightthickness=1)
        log_frame.pack(fill="both", expand=True)

        self.txt_log = tk.Text(
            log_frame,
            bg=SURFACE,
            fg=TEXT,
            insertbackground=GOLD,
            relief="flat",
            font=("Consolas", 9),
            padx=10,
            pady=8,
            state="disabled",
            wrap="word",
        )
        sb = ttk.Scrollbar(log_frame, orient="vertical", command=self.txt_log.yview)
        self.txt_log.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y")
        self.txt_log.pack(fill="both", expand=True)

        self._append_log("提示：请先在游戏内打开【背包 → 遗器 → 顶部「全部」页签 → 右侧筛选面板】，然后点击「开始运行」。")

    def _build_preview_tab(self, parent: ttk.Frame) -> None:
        top_hint = tk.Label(
            parent,
            text="点击任意步骤可查看该步骤完整的套装名单与各部位主词条（支持直接编辑 plans.json 自定义）",
            bg=BG,
            fg=MUTED,
            font=("Microsoft YaHei UI", 9),
        )
        top_hint.pack(anchor="w", pady=(0, 8))

        cols = ("step", "parts", "cavern", "planar", "sub", "min_sub")
        tree_frame = tk.Frame(parent, bg=SURFACE, highlightbackground=BORDER, highlightthickness=1)
        tree_frame.pack(fill="both", expand=True, pady=(0, 8))

        self.tree = ttk.Treeview(tree_frame, columns=cols, show="headings", height=12)
        self.tree.heading("step", text="步骤")
        self.tree.heading("parts", text="涉及部位")
        self.tree.heading("cavern", text="外圈数")
        self.tree.heading("planar", text="内圈数")
        self.tree.heading("sub", text="副词条")
        self.tree.heading("min_sub", text="最少条数")

        self.tree.column("step", width=55, anchor="center")
        self.tree.column("parts", width=230)
        self.tree.column("cavern", width=65, anchor="center")
        self.tree.column("planar", width=65, anchor="center")
        self.tree.column("sub", width=250)
        self.tree.column("min_sub", width=75, anchor="center")

        sb = ttk.Scrollbar(tree_frame, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y")
        self.tree.pack(fill="both", expand=True)
        self.tree.bind("<<TreeviewSelect>>", self._on_tree_select)

        detail_frame = tk.Frame(parent, bg=SURFACE, highlightbackground=BORDER, highlightthickness=1)
        detail_frame.pack(fill="x")
        self.txt_detail = tk.Text(
            detail_frame,
            bg=SURFACE,
            fg=TEXT,
            relief="flat",
            font=("Microsoft YaHei UI", 9),
            height=7,
            padx=10,
            pady=8,
            state="disabled",
            wrap="word",
        )
        self.txt_detail.pack(fill="both", expand=True)

    def _build_about_tab(self, parent: ttk.Frame) -> None:
        card = tk.Frame(parent, bg=SURFACE, highlightbackground=BORDER, highlightthickness=1)
        card.pack(fill="both", expand=True)

        txt = tk.Text(
            card,
            bg=SURFACE,
            fg=TEXT,
            relief="flat",
            font=("Microsoft YaHei UI", 10),
            padx=16,
            pady=14,
            wrap="word",
            spacing1=3,
            spacing3=4,
        )
        sb = ttk.Scrollbar(card, orient="vertical", command=txt.yview)
        txt.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y")
        txt.pack(fill="both", expand=True)
        txt.insert("1.0", DISCLAIMER_TEXT.strip())
        txt.configure(state="disabled")

    def _load_config(self, path: Path) -> None:
        try:
            data = load_plans_file(path)
        except Exception as e:
            messagebox.showerror("配置加载失败", f"无法解析配置文件：\n{path}\n\n{e}")
            return
        self.plans_path = path
        self.plans_data = data
        self.plan_keys = list(data["plans"].keys())
        display_names = [data["plans"][k].get("name", k) for k in self.plan_keys]
        self.cmb_plan["values"] = display_names
        if display_names:
            self.cmb_plan.current(0)
            self._on_plan_changed()
        src = data.get("source", path.name)
        self.lbl_config_info.configure(text=f"当前配置：{path}  |  来源：{src}")

    def _on_plan_changed(self) -> None:
        idx = self.cmb_plan.current()
        if idx < 0 or idx >= len(self.plan_keys):
            return
        key = self.plan_keys[idx]
        steps = self.plans_data["plans"][key]["steps"]
        self.current_steps = steps
        self.var_start.set(1)
        self.var_end.set(len(steps))
        self._populate_preview_tree()

    def _populate_preview_tree(self) -> None:
        for item in self.tree.get_children():
            self.tree.delete(item)
        for s in self.current_steps:
            self.tree.insert(
                "",
                "end",
                iid=str(s["step"]),
                values=(
                    s["step"],
                    "/".join(s["parts"]),
                    len(s["cavern_sets"]),
                    len(s["planar_sets"]),
                    "、".join(s["sub_stats"]) if s["sub_stats"] else "（不设）",
                    s["sub_min_count"] if s["sub_stats"] else "—",
                ),
            )

    def _on_tree_select(self, _event) -> None:
        sel = self.tree.selection()
        if not sel:
            return
        step_num = int(sel[0])
        step = next((s for s in self.current_steps if s["step"] == step_num), None)
        if not step:
            return
        lines = [
            f"【第 {step['step']} 步】  部位：{' / '.join(step['parts'])}",
            f"外圈套装（{len(step['cavern_sets'])}）：{'、'.join(step['cavern_sets']) or '无'}",
            f"内圈套装（{len(step['planar_sets'])}）：{'、'.join(step['planar_sets']) or '无'}",
            "主词条：" + " ｜ ".join(f"{k}·{'/'.join(v)}" for k, v in step["main_stats"].items()),
            f"副词条（至少 {step['sub_min_count']} 条）：{'、'.join(step['sub_stats']) or '不设副词条'}",
        ]
        self.txt_detail.configure(state="normal")
        self.txt_detail.delete("1.0", "end")
        self.txt_detail.insert("1.0", "\n".join(lines))
        self.txt_detail.configure(state="disabled")

    def _import_json(self) -> None:
        p = filedialog.askopenfilename(
            title="选择筛选方案 JSON 文件",
            initialdir=str(get_app_dir()),
            filetypes=[("JSON 配置文件", "*.json"), ("所有文件", "*.*")],
        )
        if p:
            self._load_config(Path(p))
            self._append_log(f"已加载自定义配置：{p}")

    def _open_config_dir(self) -> None:
        folder = str(self.plans_path.parent)
        os.startfile(folder)

    def _refresh_game_status(self) -> None:
        found = find_hsr_window()
        if found:
            _, rect = found
            self.var_game_status.set(f"已检测到星铁 ({rect[2]}×{rect[3]})")
            self.lbl_game.configure(fg=OK_GREEN)
        else:
            self.var_game_status.set("未检测到星铁窗口")
            self.lbl_game.configure(fg=WARN_AMBER)
        self.after(2500, self._refresh_game_status)

    def _append_log(self, msg: str) -> None:
        self.log_queue.put(msg)

    def _poll_queues(self) -> None:
        try:
            while True:
                msg = self.log_queue.get_nowait()
                self.txt_log.configure(state="normal")
                self.txt_log.insert("end", msg + "\n")
                self.txt_log.see("end")
                self.txt_log.configure(state="disabled")
        except queue.Empty:
            pass
        self.after(80, self._poll_queues)

    def _ask_confirm_on_ui_thread(self, prompt: str) -> str:
        ev = threading.Event()
        res = {"ans": "cancel"}

        def ask():
            ok = messagebox.askokcancel("等待确认", prompt, parent=self)
            res["ans"] = "ok" if ok else "cancel"
            ev.set()

        self.after(0, ask)
        ev.wait()
        return res["ans"]

    def _start_run(self) -> None:
        if self.is_running:
            return
        if not is_admin():
            messagebox.showwarning(
                "需要管理员权限",
                "《崩坏：星穹铁道》以管理员权限运行，请右键本程序选择「以管理员身份运行」。",
            )
            return
        found = find_hsr_window()
        if not found:
            messagebox.showwarning("未找到游戏窗口", "请先打开《崩坏：星穹铁道》，并停在背包→遗器→筛选界面。")
            return

        start_s = self.var_start.get()
        end_s = self.var_end.get()
        selected = [s for s in self.current_steps if start_s <= s["step"] <= end_s]
        if self.var_ellen.get():
            selected.extend(self.plans_data.get("optional_ellen", []))
        if not selected:
            messagebox.showwarning("无可执行步骤", "请检查起止步骤范围。")
            return

        self.is_running = True
        self.btn_start.configure(state="disabled")
        self.btn_stop.configure(state="normal")
        self.var_progress.set(0)
        self.var_status.set("3 秒后接管，请切回游戏窗口...")

        hwnd, rect = found
        only_5star = self.var_only_5star.get()
        save_preset = self.var_save_preset.get()
        auto_lock = not self.var_semi.get()
        speed = self.var_speed.get()

        self.stopper = StopController(on_stop=lambda: self._append_log("[急停] 收到 Esc / F12 信号，正在停止..."))

        def worker():
            try:
                for sec in (3, 2, 1):
                    self.stopper.check()
                    self._append_log(f"倒计时 {sec} 秒，请切回星铁窗口...")
                    time.sleep(1.0)

                self.after(0, lambda: self.var_status.set("正在初始化 OCR..."))
                auto = HSRAutomator(
                    hwnd=hwnd,
                    rect=rect,
                    stopper=self.stopper,
                    speed=speed,
                    log_fn=self._append_log,
                    confirm_fn=self._ask_confirm_on_ui_thread,
                )
                total = len(selected)
                for i, step in enumerate(selected, 1):
                    idx = step.get("step", step.get("name", i))
                    self.after(0, lambda idx=idx, i=i, total=total: self.var_status.set(f"执行中：第 {idx} 步 ({i}/{total})"))
                    auto.run_step(
                        step=step,
                        only_5star=only_5star,
                        auto_lock=auto_lock,
                        save_preset=save_preset,
                    )
                    pct = i / total * 100.0
                    self.after(0, lambda pct=pct: self.var_progress.set(pct))

                self._append_log("\n🎉 全部步骤执行完毕！请回到游戏内手动分解未锁定的 0 级遗器。")
                self.after(0, lambda: self.var_status.set("全部完成 ✓"))
            except AbortError as e:
                self._append_log(f"\n[已停止] {e}")
                self.after(0, lambda: self.var_status.set("已停止"))
            except Exception as e:
                self._append_log(f"\n[异常] {e}")
                self.after(0, lambda: self.var_status.set("发生异常"))
            finally:
                if self.stopper:
                    self.stopper.close()
                    self.stopper = None
                self.is_running = False
                self.after(0, self._restore_buttons)

        self.worker_thread = threading.Thread(target=worker, daemon=True)
        self.worker_thread.start()

    def _stop_run(self) -> None:
        if self.stopper:
            self.stopper.trigger()

    def _restore_buttons(self) -> None:
        self.btn_start.configure(state="normal")
        self.btn_stop.configure(state="disabled")

    def _on_close(self) -> None:
        if self.stopper:
            self.stopper.trigger()
            self.stopper.close()
        self.destroy()


def main() -> None:
    app = RelicToolApp()
    app.mainloop()


if __name__ == "__main__":
    main()
