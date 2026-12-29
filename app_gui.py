# -*- coding: utf-8 -*-
"""
星穹遗器自动筛选锁工具 — 现代化 PyQt5 暗金风格桌面端
支持自动切前台、配置化 JSON 导入分享、方案预览套装直显、以及全部解锁 / 轮询已存方案 / 自动分解三大独立可选工具。
"""

from __future__ import annotations

import os
import sys
import threading
import time
from pathlib import Path
from typing import Callable, List, Optional

from PyQt5.QtCore import Qt, QTimer, pyqtSignal
from PyQt5.QtGui import QFont
from PyQt5.QtWidgets import (
    QAbstractItemView,
    QApplication,
    QCheckBox,
    QComboBox,
    QFileDialog,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QMainWindow,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QSlider,
    QSpinBox,
    QStackedWidget,
    QTableWidget,
    QTableWidgetItem,
    QTextBrowser,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from engine import (
    AbortError,
    HSRAutomator,
    StopController,
    ensure_default_plans_file,
    find_hsr_window,
    focus_hsr_window,
    get_app_dir,
    is_admin,
    load_plans_file,
)

APP_TITLE = "星穹遗器助手 · V4.8"

QSS = """
QMainWindow, QWidget#Root {
    background-color: #0E111B;
    color: #EEF2FA;
    font-family: "Microsoft YaHei UI", "Segoe UI", sans-serif;
    font-size: 13px;
}

QFrame#Sidebar {
    background-color: #131826;
    border-right: 1px solid #222B45;
}

QLabel#BrandTitle {
    color: #E6C67A;
    font-size: 17px;
    font-weight: 700;
    letter-spacing: 1px;
}

QLabel#BrandSub {
    color: #7E8BA8;
    font-size: 11px;
}

QPushButton#NavBtn {
    background-color: transparent;
    color: #9AA6C4;
    border: none;
    border-radius: 10px;
    text-align: left;
    padding: 11px 16px;
    font-size: 13px;
    font-weight: 600;
}
QPushButton#NavBtn:hover {
    background-color: #1C2338;
    color: #EEF2FA;
}
QPushButton#NavBtn[active="true"] {
    background-color: #232B45;
    color: #E6C67A;
    border-left: 3px solid #E6C67A;
}

QFrame#Card {
    background-color: #161C2E;
    border: 1px solid #252E49;
    border-radius: 12px;
}

QFrame#DangerCard {
    background-color: #1E1722;
    border: 1px solid #592C38;
    border-radius: 12px;
}

QLabel#SectionTitle {
    color: #E6C67A;
    font-size: 15px;
    font-weight: 700;
}

QLabel#CardTitle {
    color: #EEF2FA;
    font-size: 14px;
    font-weight: 700;
}

QLabel#Muted {
    color: #8C99B8;
    font-size: 12px;
}

QLabel#BadgeOk {
    background-color: #142B26;
    color: #4AD295;
    border: 1px solid #225445;
    border-radius: 8px;
    padding: 5px 10px;
    font-size: 11px;
    font-weight: 600;
}
QLabel#BadgeWarn {
    background-color: #2B2415;
    color: #E6A23C;
    border: 1px solid #5C4720;
    border-radius: 8px;
    padding: 5px 10px;
    font-size: 11px;
    font-weight: 600;
}

QPushButton#PrimaryBtn {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #E6C67A, stop:1 #D4AD58);
    color: #10141F;
    border: none;
    border-radius: 9px;
    padding: 10px 20px;
    font-size: 13px;
    font-weight: 700;
}
QPushButton#PrimaryBtn:hover {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #F2D691, stop:1 #E4BE6A);
}
QPushButton#PrimaryBtn:disabled {
    background: #363D52;
    color: #7D87A3;
}

QPushButton#SecondaryBtn {
    background-color: #222A42;
    color: #E2E8F5;
    border: 1px solid #323D5E;
    border-radius: 8px;
    padding: 7px 14px;
    font-size: 12px;
    font-weight: 600;
}
QPushButton#SecondaryBtn:hover {
    background-color: #2B3554;
    border-color: #485885;
}
QPushButton#SecondaryBtn:disabled {
    background-color: #1B2033;
    color: #5E6882;
}

QPushButton#DangerBtn {
    background-color: #C94545;
    color: #FFFFFF;
    border: none;
    border-radius: 9px;
    padding: 10px 18px;
    font-size: 13px;
    font-weight: 700;
}
QPushButton#DangerBtn:hover {
    background-color: #E05656;
}
QPushButton#DangerBtn:disabled {
    background-color: #36252B;
    color: #7A5860;
}

QComboBox, QSpinBox {
    background-color: #0F1422;
    color: #EEF2FA;
    border: 1px solid #2D3757;
    border-radius: 8px;
    padding: 6px 10px;
    min-height: 20px;
}
QComboBox:hover, QSpinBox:hover {
    border-color: #E6C67A;
}
QComboBox::drop-down {
    border: none;
    width: 24px;
}
QComboBox QAbstractItemView {
    background-color: #161C2E;
    color: #EEF2FA;
    selection-background-color: #293352;
    selection-color: #E6C67A;
    border: 1px solid #323D5E;
}

QCheckBox {
    color: #DCE3F2;
    spacing: 8px;
    font-size: 13px;
}
QCheckBox::indicator {
    width: 17px;
    height: 17px;
    border-radius: 5px;
    border: 1px solid #3D4A70;
    background-color: #0F1422;
}
QCheckBox::indicator:hover {
    border-color: #E6C67A;
}
QCheckBox::indicator:checked {
    background-color: #E6C67A;
    border-color: #E6C67A;
}

QSlider::groove:horizontal {
    height: 6px;
    background: #0F1422;
    border-radius: 3px;
}
QSlider::handle:horizontal {
    background: #E6C67A;
    width: 15px;
    height: 15px;
    margin: -5px 0;
    border-radius: 7px;
}
QSlider::sub-page:horizontal {
    background: #C7A455;
    border-radius: 3px;
}

QProgressBar {
    background-color: #0F1422;
    border: 1px solid #252E49;
    border-radius: 6px;
    height: 10px;
    text-align: center;
}
QProgressBar::chunk {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #D4AD58, stop:1 #F2D691);
    border-radius: 5px;
}

QTextEdit, QTextBrowser {
    background-color: #0E1320;
    color: #D6DFEF;
    border: 1px solid #232C46;
    border-radius: 10px;
    padding: 8px;
    font-family: "Consolas", "Microsoft YaHei UI", monospace;
    font-size: 12px;
}

QTableWidget {
    background-color: #131826;
    alternate-background-color: #171E30;
    color: #E6ECF8;
    border: 1px solid #252E49;
    border-radius: 10px;
    gridline-color: #202840;
    selection-background-color: #273252;
    selection-color: #E6C67A;
}
QHeaderView::section {
    background-color: #1C2338;
    color: #E6C67A;
    padding: 8px 10px;
    border: none;
    border-bottom: 1px solid #2D3757;
    font-weight: 700;
    font-size: 12px;
}

QScrollBar:vertical {
    background: transparent;
    width: 8px;
    margin: 2px;
}
QScrollBar::handle:vertical {
    background: #2F3A5C;
    border-radius: 4px;
    min-height: 28px;
}
QScrollBar::handle:vertical:hover {
    background: #465685;
}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {
    height: 0px;
}
"""

ABOUT_HTML = """
<style>
  body { font-family: "Microsoft YaHei UI"; color: #DCE3F2; line-height: 1.65; }
  h3 { color: #E6C67A; margin-top: 14px; margin-bottom: 6px; }
  li { margin-bottom: 4px; }
  code { background: #1E263D; color: #F2D691; padding: 2px 6px; border-radius: 4px; }
  .warn { color: #F08080; font-weight: bold; }
</style>
<h3>✦ 当前内置筛选方案</h3>
<ul>
  <li><b>方案来源</b>：水月《崩坏：星穹铁道 V4.8 遗器筛选执行方案 第八版》（适配 4.8 艾莲、耀嘉音）</li>
  <li><b>默认方案</b>：<code>方案 A · 30 步零多锁</code> — 完整覆盖 34 套外圈隧洞遗器 + 26 套内圈位面饰品，共 205 次套装勾选，<b>0 漏筛、0 多锁</b>。</li>
  <li><b>可选扩展</b>：可按需勾选「追加艾莲可选保留 2 条」（异端暴击衣 + 繁星冰伤球/充能绳）。</li>
</ul>

<h3>✦ 推荐清理流程</h3>
<ol>
  <li>打开《崩坏：星穹铁道》，进入 <b>背包 → 遗器</b>（或 <b>遗器分解</b>），停在顶部「全部」页签并点开左下角筛选面板。</li>
  <li>（可选）若需彻底重筛 0 级胚子，可先在「独立工具」执行 <b>全部解除锁定（仅限 0 级）</b>（仅允许在遗器分解页执行，绝不触碰已强化成品）。</li>
  <li>在「运行中心」点击 <b>开始运行</b>，程序会自动将游戏窗口切到前台并依次完成筛选与锁定；滚底点「切换锁定」已优化为一次性高速直达。</li>
  <li>全部锁定完毕后，可手动进入分解页清理未锁定 0 级遗器，或在「独立工具」中使用 <b>自动分解未锁定 0 级遗器</b>。</li>
  <li>若首次勾选了保存方案 <code>01~30</code>，以后背包快满时可直接使用「独立工具 → <b>一键轮询已存方案锁定</b>」，1 分钟内快速复筛。</li>
</ol>

<h3>✦ 配置化与分享（plans.json）</h3>
<ul>
  <li>首次启动会在程序同目录自动释放 <code>plans.json</code>，可用任意文本编辑器增删步骤、调整词条，或直接发给朋友。</li>
  <li>点击「导入 JSON」即可加载自定义配置，并在「方案预览」页直观查看每步对应的外圈/内圈套装与词条详情。</li>
</ul>

<h3>✦ 工作原理与免责声明</h3>
<ul>
  <li>本工具为非官方玩家自制工具，与米哈游 / HoYoverse 无任何关联。</li>
  <li>仅通过前台截屏本地离线 OCR（RapidOCR）识别文字并模拟鼠标/键盘输入，<b>不读取或修改游戏内存、不注入进程、不修改游戏文件、不拦截网络数据包</b>。</li>
  <li>运行中随时按 <code>Esc</code> / <code>F12</code>、大幅移动鼠标或切出游戏窗口都会立即中止。</li>
  <li class="warn">请自行了解并承担使用第三方自动化操作工具可能带来的风险。</li>
</ul>
"""


def format_set_summary(sets: List[str]) -> str:
    if not sets:
        return "—"
    return f"({len(sets)}) " + "、".join(sets)


class RelicCleanerWindow(QMainWindow):
    sig_log = pyqtSignal(str)
    sig_progress = pyqtSignal(int)
    sig_status = pyqtSignal(str)
    sig_done = pyqtSignal()
    sig_ask_confirm = pyqtSignal(str, object, object)

    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle(APP_TITLE)
        self.resize(1080, 740)
        self.setMinimumSize(940, 650)

        self.plans_path: Path = ensure_default_plans_file()
        self.plans_data: dict = {}
        self.plan_keys: List[str] = []
        self.current_steps: List[dict] = []

        self.is_running = False
        self.stopper: Optional[StopController] = None
        self.worker_thread: Optional[threading.Thread] = None

        self._build_ui()
        self._connect_signals()
        self._load_config(self.plans_path)
        self._refresh_game_badge()

        self.timer = QTimer(self)
        self.timer.timeout.connect(self._refresh_game_badge)
        self.timer.start(2500)

    def _connect_signals(self) -> None:
        self.sig_log.connect(self._append_log_ui)
        self.sig_progress.connect(self.pbar.setValue)
        self.sig_status.connect(self.lbl_run_status.setText)
        self.sig_done.connect(self._on_worker_finished)
        self.sig_ask_confirm.connect(self._handle_confirm_dialog)

    def _build_ui(self) -> None:
        root = QWidget()
        root.setObjectName("Root")
        self.setCentralWidget(root)

        main_layout = QHBoxLayout(root)
        main_layout.setContentsMargins(0, 0, 0, 0)
        main_layout.setSpacing(0)

        # ---- Left Sidebar ----
        sidebar = QFrame()
        sidebar.setObjectName("Sidebar")
        sidebar.setFixedWidth(205)
        sb_layout = QVBoxLayout(sidebar)
        sb_layout.setContentsMargins(14, 20, 14, 16)
        sb_layout.setSpacing(6)

        brand = QLabel("✦ 星穹遗器助手")
        brand.setObjectName("BrandTitle")
        sub = QLabel("V4.8 零多锁 · 配置化工具")
        sub.setObjectName("BrandSub")
        sb_layout.addWidget(brand)
        sb_layout.addWidget(sub)
        sb_layout.addSpacing(18)

        self.nav_buttons: List[QPushButton] = []
        nav_items = [
            ("▶  运行中心", 0),
            ("⚙  独立工具", 1),
            ("☰  方案预览", 2),
            ("ℹ  说明与声明", 3),
        ]
        for label, idx in nav_items:
            btn = QPushButton(label)
            btn.setObjectName("NavBtn")
            btn.setCursor(Qt.PointingHandCursor)
            btn.clicked.connect(lambda _, i=idx: self._switch_page(i))
            sb_layout.addWidget(btn)
            self.nav_buttons.append(btn)

        sb_layout.addStretch(1)

        # Status badges at bottom of sidebar
        self.lbl_admin_badge = QLabel("管理员权限 ✓" if is_admin() else "非管理员 ⚠")
        self.lbl_admin_badge.setObjectName("BadgeOk" if is_admin() else "BadgeWarn")
        self.lbl_admin_badge.setAlignment(Qt.AlignCenter)
        sb_layout.addWidget(self.lbl_admin_badge)

        self.lbl_game_badge = QLabel("检测游戏窗口中...")
        self.lbl_game_badge.setObjectName("BadgeWarn")
        self.lbl_game_badge.setAlignment(Qt.AlignCenter)
        sb_layout.addWidget(self.lbl_game_badge)

        tip = QLabel("急停热键：Esc / F12")
        tip.setObjectName("BrandSub")
        tip.setAlignment(Qt.AlignCenter)
        sb_layout.addWidget(tip)

        main_layout.addWidget(sidebar)

        # ---- Right Content Area ----
        right_wrap = QWidget()
        right_layout = QVBoxLayout(right_wrap)
        right_layout.setContentsMargins(20, 18, 20, 16)
        right_layout.setSpacing(12)

        self.stack = QStackedWidget()
        self.stack.addWidget(self._build_run_page())
        self.stack.addWidget(self._build_tools_page())
        self.stack.addWidget(self._build_preview_page())
        self.stack.addWidget(self._build_about_page())
        right_layout.addWidget(self.stack, 1)

        # Global bottom status bar + progress + stop button (visible on Run & Tools)
        self.bottom_bar = QFrame()
        self.bottom_bar.setObjectName("Card")
        bb_layout = QVBoxLayout(self.bottom_bar)
        bb_layout.setContentsMargins(14, 10, 14, 10)
        bb_layout.setSpacing(6)

        row_top = QHBoxLayout()
        self.lbl_run_status = QLabel("就绪 · 点击运行将自动切回《崩坏：星穹铁道》前台")
        self.lbl_run_status.setStyleSheet("color: #E6C67A; font-weight: 600;")
        row_top.addWidget(self.lbl_run_status, 1)

        self.btn_stop = QPushButton("■  紧急停止 (Esc / F12)")
        self.btn_stop.setObjectName("DangerBtn")
        self.btn_stop.setCursor(Qt.PointingHandCursor)
        self.btn_stop.setEnabled(False)
        self.btn_stop.clicked.connect(self._stop_run)
        row_top.addWidget(self.btn_stop)
        bb_layout.addLayout(row_top)

        self.pbar = QProgressBar()
        self.pbar.setRange(0, 100)
        self.pbar.setValue(0)
        self.pbar.setTextVisible(False)
        bb_layout.addWidget(self.pbar)

        right_layout.addWidget(self.bottom_bar)
        main_layout.addWidget(right_wrap, 1)

        self._switch_page(0)

    def _build_run_page(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(12)

        # Card 1: Plan & Config
        card1 = QFrame()
        card1.setObjectName("Card")
        c1 = QVBoxLayout(card1)
        c1.setContentsMargins(16, 14, 16, 14)
        c1.setSpacing(8)

        title1 = QLabel("筛选方案配置")
        title1.setObjectName("SectionTitle")
        c1.addWidget(title1)

        r1 = QHBoxLayout()
        self.cmb_plan = QComboBox()
        self.cmb_plan.setMinimumWidth(340)
        self.cmb_plan.currentIndexChanged.connect(self._on_plan_changed)
        r1.addWidget(self.cmb_plan, 1)

        btn_import = QPushButton("导入 JSON")
        btn_import.setObjectName("SecondaryBtn")
        btn_import.setCursor(Qt.PointingHandCursor)
        btn_import.clicked.connect(self._import_json)
        r1.addWidget(btn_import)

        btn_dir = QPushButton("打开配置目录")
        btn_dir.setObjectName("SecondaryBtn")
        btn_dir.setCursor(Qt.PointingHandCursor)
        btn_dir.clicked.connect(self._open_config_dir)
        r1.addWidget(btn_dir)
        c1.addLayout(r1)

        self.lbl_config_info = QLabel("")
        self.lbl_config_info.setObjectName("Muted")
        c1.addWidget(self.lbl_config_info)
        layout.addWidget(card1)

        # Card 2: Execution Options
        card2 = QFrame()
        card2.setObjectName("Card")
        c2 = QVBoxLayout(card2)
        c2.setContentsMargins(16, 14, 16, 14)
        c2.setSpacing(10)

        title2 = QLabel("运行参数")
        title2.setObjectName("SectionTitle")
        c2.addWidget(title2)

        grid = QGridLayout()
        grid.setHorizontalSpacing(22)
        grid.setVerticalSpacing(10)

        self.chk_5star = QCheckBox("只筛选 5 星遗器（推荐）")
        self.chk_5star.setChecked(True)
        self.chk_save_preset = QCheckBox("同时按序号保存为游戏内筛选方案 (01~30)")
        self.chk_ellen = QCheckBox("追加艾莲可选保留 2 条")
        self.chk_semi = QCheckBox("半自动模式（每步弹窗确认后再锁定）")

        grid.addWidget(self.chk_5star, 0, 0)
        grid.addWidget(self.chk_save_preset, 0, 1)
        grid.addWidget(self.chk_ellen, 1, 0)
        grid.addWidget(self.chk_semi, 1, 1)
        c2.addLayout(grid)

        r_ctrl = QHBoxLayout()
        r_ctrl.setSpacing(10)
        r_ctrl.addWidget(QLabel("步骤范围："))
        self.spn_start = QSpinBox()
        self.spn_start.setRange(1, 99)
        self.spn_start.setValue(1)
        r_ctrl.addWidget(self.spn_start)
        r_ctrl.addWidget(QLabel("至"))
        self.spn_end = QSpinBox()
        self.spn_end.setRange(1, 99)
        self.spn_end.setValue(30)
        r_ctrl.addWidget(self.spn_end)

        r_ctrl.addSpacing(20)
        r_ctrl.addWidget(QLabel("操作速度："))
        self.sld_speed = QSlider(Qt.Horizontal)
        self.sld_speed.setRange(7, 15)
        self.sld_speed.setValue(10)
        self.sld_speed.setFixedWidth(130)
        self.lbl_speed_val = QLabel("1.0x")
        self.lbl_speed_val.setStyleSheet("color: #E6C67A; font-weight: 700;")
        self.sld_speed.valueChanged.connect(lambda v: self.lbl_speed_val.setText(f"{v / 10:.1f}x"))
        r_ctrl.addWidget(self.sld_speed)
        r_ctrl.addWidget(self.lbl_speed_val)

        r_ctrl.addStretch(1)

        self.btn_start_main = QPushButton("▶  开始批量筛选并锁定")
        self.btn_start_main.setObjectName("PrimaryBtn")
        self.btn_start_main.setCursor(Qt.PointingHandCursor)
        self.btn_start_main.clicked.connect(self._start_main_filter)
        r_ctrl.addWidget(self.btn_start_main)
        c2.addLayout(r_ctrl)

        layout.addWidget(card2)

        # Card 3: Live Log Console
        log_header = QHBoxLayout()
        lbl_log = QLabel("实时运行日志")
        lbl_log.setObjectName("CardTitle")
        log_header.addWidget(lbl_log)
        log_header.addStretch(1)
        btn_clear_log = QPushButton("清空日志")
        btn_clear_log.setObjectName("SecondaryBtn")
        btn_clear_log.setCursor(Qt.PointingHandCursor)
        btn_clear_log.clicked.connect(lambda: self.txt_log.clear())
        log_header.addWidget(btn_clear_log)
        layout.addLayout(log_header)

        self.txt_log = QTextEdit()
        self.txt_log.setReadOnly(True)
        self.txt_log.append("提示：游戏停在【背包 → 遗器 → 顶部「全部」页签 → 右侧筛选面板】后，点击「开始批量筛选并锁定」即可自动切回游戏执行。")
        layout.addWidget(self.txt_log, 1)

        return page

    def _build_tools_page(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(12)

        head = QLabel("独立可选工具（按需单独执行，点击后自动切回星铁窗口）")
        head.setObjectName("SectionTitle")
        layout.addWidget(head)

        # Tool 1: Unlock all 0-level
        t1 = QFrame()
        t1.setObjectName("Card")
        l1 = QHBoxLayout(t1)
        l1.setContentsMargins(16, 14, 16, 14)
        v1 = QVBoxLayout()
        lbl1 = QLabel("🔓  全部解除锁定（仅限 0 级遗器）")
        lbl1.setObjectName("CardTitle")
        desc1 = QLabel("前置条件：游戏需停留在【遗器分解】页面（关闭右上角「包含已强化遗器」）且已打开筛选面板。\n自动切到「状态 → 已锁定」并分批（500 件/轮）执行批量解锁，绝不触碰已强化成品。")
        desc1.setObjectName("Muted")
        desc1.setWordWrap(True)
        v1.addWidget(lbl1)
        v1.addWidget(desc1)
        l1.addLayout(v1, 1)
        self.btn_tool_unlock = QPushButton("执行 0 级全解锁")
        self.btn_tool_unlock.setObjectName("SecondaryBtn")
        self.btn_tool_unlock.setCursor(Qt.PointingHandCursor)
        self.btn_tool_unlock.clicked.connect(self._start_unlock_lv0)
        l1.addWidget(self.btn_tool_unlock)
        layout.addWidget(t1)

        # Tool 2: Apply saved presets 01..30
        t2 = QFrame()
        t2.setObjectName("Card")
        l2 = QHBoxLayout(t2)
        l2.setContentsMargins(16, 14, 16, 14)
        v2 = QVBoxLayout()
        lbl2 = QLabel("⚡  一键轮询已存方案并锁定（极速复筛）")
        lbl2.setObjectName("CardTitle")
        desc2 = QLabel("前置条件：之前已在游戏内保存过序号方案（01~30），停留在背包遗器/分解页并打开筛选面板。\n无需重新勾选 205 次套装，直接按序号打开「筛选方案」逐个应用并高速锁定。")
        desc2.setObjectName("Muted")
        desc2.setWordWrap(True)
        v2.addWidget(lbl2)
        v2.addWidget(desc2)

        r_p = QHBoxLayout()
        r_p.addWidget(QLabel("方案序号："))
        self.spn_preset_start = QSpinBox()
        self.spn_preset_start.setRange(1, 99)
        self.spn_preset_start.setValue(1)
        r_p.addWidget(self.spn_preset_start)
        r_p.addWidget(QLabel("至"))
        self.spn_preset_end = QSpinBox()
        self.spn_preset_end.setRange(1, 99)
        self.spn_preset_end.setValue(30)
        r_p.addWidget(self.spn_preset_end)
        r_p.addStretch(1)
        v2.addLayout(r_p)

        l2.addLayout(v2, 1)
        self.btn_tool_presets = QPushButton("运行已存方案锁定")
        self.btn_tool_presets.setObjectName("PrimaryBtn")
        self.btn_tool_presets.setCursor(Qt.PointingHandCursor)
        self.btn_tool_presets.clicked.connect(self._start_apply_presets)
        l2.addWidget(self.btn_tool_presets)
        layout.addWidget(t2)

        # Tool 3: Auto-salvage unlocked 0-level
        t3 = QFrame()
        t3.setObjectName("DangerCard")
        l3 = QHBoxLayout(t3)
        l3.setContentsMargins(16, 14, 16, 14)
        v3 = QVBoxLayout()
        lbl3 = QLabel("🗑  自动分解未锁定 0 级遗器（不可逆，带二次确认）")
        lbl3.setStyleSheet("color: #F28B8B; font-size: 14px; font-weight: 700;")
        desc3 = QLabel("前置条件：请先跑完 30 步锁定！游戏停留在【遗器分解】主界面（关闭右侧筛选抽屉、关闭「包含已强化遗器」）。\n自动循环点击「快速选择 → 分解 → 确认」直到未锁定 0 级遗器清空。")
        desc3.setObjectName("Muted")
        desc3.setWordWrap(True)
        v3.addWidget(lbl3)
        v3.addWidget(desc3)
        l3.addLayout(v3, 1)
        self.btn_tool_salvage = QPushButton("执行自动分解")
        self.btn_tool_salvage.setObjectName("DangerBtn")
        self.btn_tool_salvage.setCursor(Qt.PointingHandCursor)
        self.btn_tool_salvage.clicked.connect(self._start_auto_salvage)
        l3.addWidget(self.btn_tool_salvage)
        layout.addWidget(t3)

        layout.addStretch(1)
        return page

    def _build_preview_page(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(10)

        top = QHBoxLayout()
        title = QLabel("当前方案步骤总览")
        title.setObjectName("SectionTitle")
        top.addWidget(title)
        hint = QLabel("列表中直接展示套装数量与名称（过长自动省略），点击任意行在下方查看完整清单")
        hint.setObjectName("Muted")
        top.addWidget(hint)
        top.addStretch(1)
        layout.addLayout(top)

        self.table = QTableWidget()
        self.table.setColumnCount(5)
        self.table.setHorizontalHeaderLabels(["步骤", "涉及部位", "外圈套装（隧洞遗器）", "内圈套装（位面饰品）", "副词条要求"])
        self.table.setAlternatingRowColors(True)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SingleSelection)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.setTextElideMode(Qt.ElideRight)
        self.table.setWordWrap(False)
        self.table.verticalHeader().setVisible(False)
        self.table.verticalHeader().setDefaultSectionSize(32)

        hh = self.table.horizontalHeader()
        hh.setSectionResizeMode(0, QHeaderView.Fixed)
        hh.setSectionResizeMode(1, QHeaderView.Interactive)
        hh.setSectionResizeMode(2, QHeaderView.Stretch)
        hh.setSectionResizeMode(3, QHeaderView.Stretch)
        hh.setSectionResizeMode(4, QHeaderView.Interactive)
        self.table.setColumnWidth(0, 54)
        self.table.setColumnWidth(1, 165)
        self.table.setColumnWidth(4, 175)

        self.table.itemSelectionChanged.connect(self._on_table_select)
        layout.addWidget(self.table, 1)

        self.txt_detail = QTextEdit()
        self.txt_detail.setReadOnly(True)
        self.txt_detail.setFixedHeight(135)
        self.txt_detail.setPlaceholderText("点击上方任意一步，这里会展示该步骤完整的套装名单与各部位主词条…")
        layout.addWidget(self.txt_detail)

        return page

    def _build_about_page(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 0, 0, 0)
        browser = QTextBrowser()
        browser.setHtml(ABOUT_HTML)
        layout.addWidget(browser)
        return page

    def _switch_page(self, idx: int) -> None:
        self.stack.setCurrentIndex(idx)
        for i, btn in enumerate(self.nav_buttons):
            btn.setProperty("active", i == idx)
            btn.style().unpolish(btn)
            btn.style().polish(btn)

    def _load_config(self, path: Path) -> None:
        try:
            data = load_plans_file(path)
        except Exception as e:
            QMessageBox.critical(self, "配置加载失败", f"无法解析配置文件：\n{path}\n\n{e}")
            return
        self.plans_path = path
        self.plans_data = data
        self.plan_keys = list(data["plans"].keys())
        self.cmb_plan.blockSignals(True)
        self.cmb_plan.clear()
        for k in self.plan_keys:
            self.cmb_plan.addItem(data["plans"][k].get("name", k))
        self.cmb_plan.blockSignals(False)
        if self.plan_keys:
            self.cmb_plan.setCurrentIndex(0)
            self._on_plan_changed()
        src = data.get("source", path.name)
        self.lbl_config_info.setText(f"配置文件：{path}   |   来源：{src}")

    def _on_plan_changed(self) -> None:
        idx = self.cmb_plan.currentIndex()
        if idx < 0 or idx >= len(self.plan_keys):
            return
        key = self.plan_keys[idx]
        steps = self.plans_data["plans"][key]["steps"]
        self.current_steps = steps
        self.spn_start.setValue(1)
        self.spn_end.setValue(len(steps))
        self.spn_preset_end.setValue(len(steps))
        self._populate_preview_table()

    def _populate_preview_table(self) -> None:
        self.table.setRowCount(len(self.current_steps))
        for r, s in enumerate(self.current_steps):
            step_item = QTableWidgetItem(str(s["step"]))
            step_item.setTextAlignment(Qt.AlignCenter)

            parts_str = "/".join(s["parts"])
            parts_item = QTableWidgetItem(parts_str)
            parts_item.setToolTip(parts_str)

            cav_str = format_set_summary(s["cavern_sets"])
            cav_item = QTableWidgetItem(cav_str)
            cav_item.setToolTip("、".join(s["cavern_sets"]) if s["cavern_sets"] else "无")

            pla_str = format_set_summary(s["planar_sets"])
            pla_item = QTableWidgetItem(pla_str)
            pla_item.setToolTip("、".join(s["planar_sets"]) if s["planar_sets"] else "无")

            sub_str = f"{'、'.join(s['sub_stats'])} (≥{s['sub_min_count']})" if s["sub_stats"] else "不设副词条"
            sub_item = QTableWidgetItem(sub_str)
            sub_item.setToolTip(sub_str)

            self.table.setItem(r, 0, step_item)
            self.table.setItem(r, 1, parts_item)
            self.table.setItem(r, 2, cav_item)
            self.table.setItem(r, 3, pla_item)
            self.table.setItem(r, 4, sub_item)

    def _on_table_select(self) -> None:
        row = self.table.currentRow()
        if row < 0 or row >= len(self.current_steps):
            return
        s = self.current_steps[row]
        sub_text = f"{'、'.join(s['sub_stats'])}（至少 {s['sub_min_count']} 条）" if s["sub_stats"] else "不设副词条"
        lines = [
            f"【第 {s['step']} 步】  涉及部位：{' / '.join(s['parts'])}",
            f"外圈套装（{len(s['cavern_sets'])}）：{'、'.join(s['cavern_sets']) or '无'}",
            f"内圈套装（{len(s['planar_sets'])}）：{'、'.join(s['planar_sets']) or '无'}",
            "主词条：" + " ｜ ".join(f"{k}·{'/'.join(v)}" for k, v in s["main_stats"].items()),
            f"副词条：{sub_text}",
        ]
        self.txt_detail.setPlainText("\n".join(lines))

    def _import_json(self) -> None:
        p, _ = QFileDialog.getOpenFileName(
            self,
            "选择筛选方案 JSON 文件",
            str(get_app_dir()),
            "JSON 配置文件 (*.json);;所有文件 (*.*)",
        )
        if p:
            self._load_config(Path(p))
            self._append_log_ui(f"已加载自定义配置：{p}")

    def _open_config_dir(self) -> None:
        os.startfile(str(self.plans_path.parent))

    def _refresh_game_badge(self) -> None:
        found = find_hsr_window()
        if found:
            _, rect = found
            self.lbl_game_badge.setText(f"星铁已运行 ({rect[2]}×{rect[3]})")
            self.lbl_game_badge.setObjectName("BadgeOk")
        else:
            self.lbl_game_badge.setText("未检测到星铁窗口")
            self.lbl_game_badge.setObjectName("BadgeWarn")
        self.lbl_game_badge.style().unpolish(self.lbl_game_badge)
        self.lbl_game_badge.style().polish(self.lbl_game_badge)

    def _append_log_ui(self, msg: str) -> None:
        self.txt_log.append(msg)
        sb = self.txt_log.verticalScrollBar()
        sb.setValue(sb.maximum())

    def _handle_confirm_dialog(self, prompt: str, ev: threading.Event, result_box: dict) -> None:
        ans = QMessageBox.question(
            self,
            "等待确认",
            prompt,
            QMessageBox.Ok | QMessageBox.Cancel,
            QMessageBox.Ok,
        )
        result_box["ans"] = "ok" if ans == QMessageBox.Ok else "cancel"
        ev.set()

    def _ask_confirm_blocking(self, prompt: str) -> str:
        ev = threading.Event()
        box = {"ans": "cancel"}
        self.sig_ask_confirm.emit(prompt, ev, box)
        ev.wait()
        return box["ans"]

    def _set_running_state(self, running: bool) -> None:
        self.is_running = running
        for b in (self.btn_start_main, self.btn_tool_unlock, self.btn_tool_presets, self.btn_tool_salvage):
            b.setEnabled(not running)
        self.btn_stop.setEnabled(running)

    def _launch_worker(self, task_name: str, task_fn: Callable[[HSRAutomator], None]) -> None:
        if self.is_running:
            return
        if not is_admin():
            QMessageBox.warning(self, "需要管理员权限", "《崩坏：星穹铁道》以管理员运行，请右键本程序选择「以管理员身份运行」。")
            return
        found = find_hsr_window()
        if not found:
            QMessageBox.warning(self, "未找到游戏窗口", "请先打开《崩坏：星穹铁道》再启动任务。")
            return

        hwnd, rect = found
        speed = self.sld_speed.value() / 10.0

        self._switch_page(0)  # Show live log in 运行中心
        self._set_running_state(True)
        self.pbar.setValue(0)
        self.sig_status.emit(f"正在切回星铁前台并启动：{task_name}...")

        self.stopper = StopController(on_stop=lambda: self.sig_log.emit("[急停] 收到 Esc / F12，正在停止..."))

        def worker():
            try:
                self.sig_log.emit(f"\n>>> 启动任务：{task_name}（正在自动将《崩坏：星穹铁道》切至前台…）")
                ok = focus_hsr_window(hwnd)
                if not ok:
                    self.sig_log.emit("自动切窗未生效，请 2 秒内手动切到游戏窗口…")
                    time.sleep(2.0)
                else:
                    time.sleep(0.45)

                self.sig_status.emit(f"执行中：{task_name}")
                auto = HSRAutomator(
                    hwnd=hwnd,
                    rect=rect,
                    stopper=self.stopper,
                    speed=speed,
                    log_fn=lambda m: self.sig_log.emit(m),
                    confirm_fn=self._ask_confirm_blocking,
                )
                task_fn(auto)
                self.sig_progress.emit(100)
                self.sig_status.emit(f"已完成 ✓ ({task_name})")
            except AbortError as e:
                self.sig_log.emit(f"\n[已停止] {e}")
                self.sig_status.emit("已停止")
            except Exception as e:
                self.sig_log.emit(f"\n[异常] {e}")
                self.sig_status.emit("发生异常")
            finally:
                if self.stopper:
                    self.stopper.close()
                    self.stopper = None
                self.sig_done.emit()

        self.worker_thread = threading.Thread(target=worker, daemon=True)
        self.worker_thread.start()

    def _on_worker_finished(self) -> None:
        self._set_running_state(False)

    def _stop_run(self) -> None:
        if self.stopper:
            self.stopper.trigger()

    def _start_main_filter(self) -> None:
        s_start = self.spn_start.value()
        s_end = self.spn_end.value()
        selected = [s for s in self.current_steps if s_start <= s["step"] <= s_end]
        if self.chk_ellen.isChecked():
            selected.extend(self.plans_data.get("optional_ellen", []))
        if not selected:
            QMessageBox.warning(self, "无可执行步骤", "请检查起止步骤范围。")
            return

        only_5star = self.chk_5star.isChecked()
        save_preset = self.chk_save_preset.isChecked()
        auto_lock = not self.chk_semi.isChecked()

        def run(auto: HSRAutomator):
            total = len(selected)
            for i, step in enumerate(selected, 1):
                idx = step.get("step", step.get("name", i))
                self.sig_status.emit(f"批量筛选中：第 {idx} 步 ({i}/{total})")
                auto.run_step(step, only_5star=only_5star, auto_lock=auto_lock, save_preset=save_preset)
                self.sig_progress.emit(int(i / total * 100))
            self.sig_log.emit("\n🎉 全部筛选锁定步骤执行完毕！")

        self._launch_worker(f"批量筛选锁定 ({s_start}~{s_end}步)", run)

    def _start_unlock_lv0(self) -> None:
        ans = QMessageBox.question(
            self,
            "确认执行：全部解除锁定（仅 0 级）",
            "请确认游戏当前停在【遗器分解】页面，且右上角「包含已强化遗器」已关闭，右侧筛选面板已打开。\n\n继续将批量解锁所有 0 级已锁定遗器，是否开始？",
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No,
        )
        if ans != QMessageBox.Yes:
            return
        self._launch_worker(
            "全部解除锁定（仅 0 级）",
            lambda auto: auto.run_unlock_all_lv0(progress_cb=lambda p: self.sig_progress.emit(int(p))),
        )

    def _start_apply_presets(self) -> None:
        p1 = self.spn_preset_start.value()
        p2 = self.spn_preset_end.value()
        if p1 > p2:
            QMessageBox.warning(self, "范围无效", "起始序号不能大于结束序号。")
            return
        self._launch_worker(
            f"轮询已存方案 ({p1:02d}~{p2:02d})",
            lambda auto: auto.run_apply_saved_presets(p1, p2, progress_cb=lambda p: self.sig_progress.emit(int(p))),
        )

    def _start_auto_salvage(self) -> None:
        ans = QMessageBox.warning(
            self,
            "高危确认：自动分解未锁定 0 级遗器",
            "分解操作不可撤销！请务必确认：\n\n1. 已跑完所有锁定步骤，需要保留的胚子都已上锁；\n2. 游戏当前停在【遗器分解】主界面（已关闭右侧筛选抽屉）；\n3. 右上角「包含已强化遗器」处于关闭状态。\n\n确认开始自动分解？",
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No,
        )
        if ans != QMessageBox.Yes:
            return
        self._launch_worker(
            "自动分解未锁定 0 级遗器",
            lambda auto: auto.run_auto_salvage_lv0(progress_cb=lambda p: self.sig_progress.emit(int(p))),
        )

    def closeEvent(self, event) -> None:
        if self.stopper:
            self.stopper.trigger()
            self.stopper.close()
        event.accept()


def main() -> None:
    QApplication.setAttribute(Qt.AA_EnableHighDpiScaling, True)
    QApplication.setAttribute(Qt.AA_UseHighDpiPixmaps, True)
    app = QApplication(sys.argv)
    app.setStyleSheet(QSS)
    app.setFont(QFont("Microsoft YaHei UI", 10))
    win = RelicCleanerWindow()
    win.show()
    sys.exit(app.exec_())


if __name__ == "__main__":
    main()
