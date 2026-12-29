# -*- coding: utf-8 -*-
"""
星穹遗器助手 — 浅色清透现代 UI（参考望月 Moongazer 配色）
支持游戏内同款交互逻辑的快速编辑、一键复制 AI Agent 编辑提示词、自动切前台与三大独立工具。
"""

from __future__ import annotations

import copy
import json
import os
import sys
import threading
import time
from pathlib import Path
from typing import Callable, Dict, List, Optional

from PyQt5.QtCore import Qt, QTimer, pyqtSignal
from PyQt5.QtGui import QFont
from PyQt5.QtWidgets import (
    QAbstractItemView,
    QApplication,
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFileDialog,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QScrollArea,
    QSlider,
    QSpinBox,
    QStackedWidget,
    QTableWidget,
    QTableWidgetItem,
    QTabWidget,
    QTextBrowser,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from engine import (
    AbortError,
    HSRAutomator,
    PART_ORDER,
    StopController,
    ensure_default_plans_file,
    find_hsr_window,
    focus_hsr_window,
    get_app_dir,
    is_admin,
    load_plans_file,
)

APP_TITLE = "星穹遗器助手 · V4.8"

# Complete official V4.8 set lists & valid stats per part (mirrors in-game UI)
ALL_CAVERN_SETS = [
    "云无留迹的过客", "野穗伴行的快枪手", "净庭教宗的圣骑士", "密林卧雪的猎人",
    "街头出身的拳王", "戍卫风雪的铁卫", "熔岩锻铸的火匠", "繁星璀璨的天才",
    "激奏雷电的乐队", "晨昏交界的翔鹰", "流星追迹的怪盗", "盗匪荒漠的废土客",
    "宝命长存的莳者", "骇域漫游的信使", "毁烬焚骨的大公", "幽锁深牢的系囚",
    "死水深潜的先驱", "机心戏梦的钟表匠", "荡除蠹灾的铁骑", "风举云飞的勇烈",
    "重循苦旅的司铎", "识海迷坠的学者", "凯歌祝捷的英豪", "哀歌覆国的诗人",
    "烈阳惊雷的女武神", "恶海逐波的船长", "再创天地的救世主", "自匿星芒的隐士",
    "闪耀功勋魔法少女", "应天涉远的卜者", "星如我见的领航员", "叩问天工的名冶",
    "戏梦点星的伶人", "贪噬禁果的异端",
]

ALL_PLANAR_SETS = [
    "太空封印站", "不老者的仙舟", "泛银河商业公司", "筑城者的贝洛伯格",
    "星体差分机", "停转的萨尔索图", "盗贼公国塔利亚", "生命的翁瓦克",
    "繁星竞技场", "折断的龙骨", "苍穹战线格拉默", "梦想之地匹诺康尼",
    "无主荒星茨冈尼亚", "出云显世与高天神国", "奔狼的都蓝王朝", "劫火莲灯铸炼宫",
    "沉陆海域露莎卡", "奇想蕉乐园", "谧宁拾骨地", "渊思寂虑的巨树",
    "妖精织梦的乐园", "沉欢醉饮的海隅", "永恒之地翁法罗斯", "天国@直播间",
    "零号关卡朋克洛德", "神的瞬息欢愉", "千星荟萃之城", "坠星启航地",
    "寰宇生研院", "亚空异容所",
]

PART_MAIN_STATS: Dict[str, List[str]] = {
    "头部": ["生命值"],
    "手部": ["攻击力"],
    "身体": ["生命%", "攻击%", "防御%", "暴击率", "暴击伤害", "治疗量", "效果命中"],
    "脚部": ["生命%", "攻击%", "防御%", "速度"],
    "位面球": ["生命%", "攻击%", "防御%", "物理增伤", "火增伤", "冰增伤", "雷增伤", "风增伤", "量子增伤", "虚数增伤"],
    "连结绳": ["击破特攻", "充能效率", "生命%", "攻击%", "防御%"],
}

ALL_SUB_STATS = ["生命%", "攻击%", "防御%", "速度", "暴击率", "暴击伤害", "击破特攻", "效果命中"]

# Moongazer-inspired Light Mist-Blue & Pure White QSS (high contrast, crisp & airy)
QSS = """
QMainWindow, QDialog {
    background-color: #EEF2FA;
    color: #182033;
    font-family: "Microsoft YaHei UI", "Segoe UI", sans-serif;
    font-size: 13px;
}

QWidget#Root {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 #F4F7FD, stop:1 #E6ECF8);
    color: #182033;
}

QWidget {
    color: #182033;
}

QFrame#Sidebar {
    background-color: #FFFFFF;
    border-right: 1px solid #E2E7F2;
}

QLabel#BrandTitle {
    color: #182033;
    font-size: 17px;
    font-weight: 700;
}

QLabel#BrandSub {
    color: #6E7B94;
    font-size: 11px;
}

QPushButton#NavBtn {
    background-color: transparent;
    color: #4A5670;
    border: none;
    border-radius: 10px;
    text-align: left;
    padding: 10px 14px;
    font-size: 13px;
    font-weight: 600;
}
QPushButton#NavBtn:hover {
    background-color: #F2F5FC;
    color: #182033;
}
QPushButton#NavBtn[active="true"] {
    background-color: #EAF1FF;
    color: #2E66E7;
    border-left: 3px solid #2E66E7;
}

QFrame#Card {
    background-color: #FFFFFF;
    border: 1px solid #E2E7F2;
    border-radius: 14px;
}

QFrame#DangerCard {
    background-color: #FFF7F7;
    border: 1px solid #F5C8C8;
    border-radius: 14px;
}

QLabel#SectionTitle {
    color: #182033;
    font-size: 15px;
    font-weight: 700;
}

QLabel#CardTitle {
    color: #182033;
    font-size: 14px;
    font-weight: 700;
}

QLabel#Muted {
    color: #68758E;
    font-size: 12px;
}

QLabel#BadgeOk {
    background-color: #EAF8F1;
    color: #167E4D;
    border: 1px solid #BEE6D0;
    border-radius: 8px;
    padding: 6px 10px;
    font-size: 11px;
    font-weight: 600;
}
QLabel#BadgeWarn {
    background-color: #FFF6E5;
    color: #B36A00;
    border: 1px solid #F2D69E;
    border-radius: 8px;
    padding: 6px 10px;
    font-size: 11px;
    font-weight: 600;
}

QPushButton#PrimaryBtn {
    background-color: #3B71E8;
    color: #FFFFFF;
    border: none;
    border-radius: 10px;
    padding: 9px 18px;
    font-size: 13px;
    font-weight: 700;
}
QPushButton#PrimaryBtn:hover {
    background-color: #2A60D8;
}
QPushButton#PrimaryBtn:disabled {
    background-color: #B8C7E8;
    color: #F5F7FC;
}

QPushButton#SecondaryBtn {
    background-color: #FFFFFF;
    color: #2A344B;
    border: 1px solid #D5DCEA;
    border-radius: 9px;
    padding: 7px 13px;
    font-size: 12px;
    font-weight: 600;
}
QPushButton#SecondaryBtn:hover {
    background-color: #F4F7FD;
    border-color: #9BB4EA;
    color: #2E66E7;
}
QPushButton#SecondaryBtn:disabled {
    background-color: #F5F7FA;
    color: #A2ADC2;
}

QPushButton#AccentBtn {
    background-color: #EAF1FF;
    color: #2E66E7;
    border: 1px solid #C2D6FF;
    border-radius: 9px;
    padding: 7px 13px;
    font-size: 12px;
    font-weight: 700;
}
QPushButton#AccentBtn:hover {
    background-color: #DCE8FF;
    border-color: #8FB1FA;
}

QPushButton#DangerBtn {
    background-color: #E04848;
    color: #FFFFFF;
    border: none;
    border-radius: 10px;
    padding: 9px 16px;
    font-size: 13px;
    font-weight: 700;
}
QPushButton#DangerBtn:hover {
    background-color: #C93636;
}
QPushButton#DangerBtn:disabled {
    background-color: #F0B6B6;
    color: #FFF5F5;
}

QComboBox, QSpinBox, QLineEdit {
    background-color: #FFFFFF;
    color: #182033;
    border: 1px solid #D5DCEA;
    border-radius: 8px;
    padding: 6px 10px;
    min-height: 20px;
}
QComboBox:hover, QSpinBox:hover, QLineEdit:hover, QLineEdit:focus {
    border-color: #3B71E8;
}
QComboBox::drop-down {
    border: none;
    width: 24px;
}
QComboBox QAbstractItemView {
    background-color: #FFFFFF;
    color: #182033;
    selection-background-color: #EAF1FF;
    selection-color: #2E66E7;
    border: 1px solid #D5DCEA;
}

QCheckBox {
    color: #1F2940;
    spacing: 8px;
    font-size: 13px;
}
QCheckBox::indicator {
    width: 17px;
    height: 17px;
    border-radius: 5px;
    border: 1px solid #C2CCE0;
    background-color: #FFFFFF;
}
QCheckBox::indicator:hover {
    border-color: #3B71E8;
}
QCheckBox::indicator:checked {
    background-color: #3B71E8;
    border-color: #3B71E8;
}

QSlider::groove:horizontal {
    height: 6px;
    background: #DCE3F2;
    border-radius: 3px;
}
QSlider::handle:horizontal {
    background: #3B71E8;
    width: 15px;
    height: 15px;
    margin: -5px 0;
    border-radius: 7px;
}
QSlider::sub-page:horizontal {
    background: #3B71E8;
    border-radius: 3px;
}

QProgressBar {
    background-color: #E6ECF8;
    border: none;
    border-radius: 5px;
    height: 8px;
}
QProgressBar::chunk {
    background-color: #3B71E8;
    border-radius: 5px;
}

QTextEdit, QTextBrowser {
    background-color: #F8FAFE;
    color: #1E283D;
    border: 1px solid #E2E7F2;
    border-radius: 10px;
    padding: 10px;
    font-family: "Consolas", "Microsoft YaHei UI", monospace;
    font-size: 12px;
}

QTableWidget {
    background-color: #FFFFFF;
    alternate-background-color: #F8FAFE;
    color: #182033;
    border: 1px solid #E2E7F2;
    border-radius: 12px;
    gridline-color: #EDF1F8;
    selection-background-color: #EAF1FF;
    selection-color: #2E66E7;
}
QHeaderView::section {
    background-color: #F3F6FC;
    color: #46536E;
    padding: 9px 10px;
    border: none;
    border-bottom: 1px solid #E2E7F2;
    font-weight: 700;
    font-size: 12px;
}

QTabWidget::pane {
    background-color: #FFFFFF;
    border: 1px solid #E2E7F2;
    border-radius: 10px;
    padding: 8px;
}
QTabBar::tab {
    background-color: #EEF2FA;
    color: #54617D;
    border: none;
    border-top-left-radius: 8px;
    border-top-right-radius: 8px;
    padding: 8px 16px;
    margin-right: 4px;
    font-weight: 600;
}
QTabBar::tab:selected {
    background-color: #FFFFFF;
    color: #2E66E7;
    border: 1px solid #E2E7F2;
    border-bottom: none;
}

QScrollBar:vertical {
    background: transparent;
    width: 8px;
    margin: 2px;
}
QScrollBar::handle:vertical {
    background: #C9D3E6;
    border-radius: 4px;
    min-height: 28px;
}
QScrollBar::handle:vertical:hover {
    background: #9DB0D4;
}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {
    height: 0px;
}
"""

ABOUT_HTML = """
<style>
  body { font-family: "Microsoft YaHei UI"; color: #1E283D; line-height: 1.7; background: #FFFFFF; }
  h3 { color: #2E66E7; margin-top: 14px; margin-bottom: 6px; }
  li { margin-bottom: 4px; }
  code { background: #EEF3FD; color: #2554C7; padding: 2px 6px; border-radius: 4px; font-family: Consolas; }
  .warn { color: #D93838; font-weight: bold; }
</style>
<h3>当前内置筛选方案</h3>
<ul>
  <li><b>方案来源</b>：水月《崩坏：星穹铁道 V4.8 遗器筛选执行方案 第八版》（适配 4.8 艾莲、耀嘉音）</li>
  <li><b>默认方案</b>：<code>方案 A · 30 步零多锁</code> — 完整覆盖 34 套外圈隧洞遗器 + 26 套内圈位面饰品，共 205 次套装勾选，<b>0 漏筛、0 多锁</b>。</li>
  <li><b>可选扩展</b>：可按需勾选「追加艾莲可选保留 2 条」（异端暴击衣 + 繁星冰伤球/充能绳）。</li>
</ul>

<h3>快速编辑与 AI Agent 协作</h3>
<ul>
  <li>在「方案预览与编辑」页可直接<b>双击任意步骤</b>打开与游戏内一致的编辑窗口（隧洞遗器/位面饰品、6 部位主属性、副属性有效词条数），改完点「保存配置」即可生效。</li>
  <li>点击 <b>「复制 AI 编辑提示词」</b> 会把完整的 JSON 结构规范与 60 套遗器标准名称复制到剪贴板，直接发给任意 AI（如 ChatGPT / Claude / Antigravity / Cursor）即可让它帮你生成或修改专属 <code>plans.json</code>。</li>
</ul>

<h3>推荐清理流程</h3>
<ol>
  <li>游戏停在 <b>背包 → 遗器</b>（或 <b>遗器分解</b>）顶部「全部」页签并点开左下角筛选面板。</li>
  <li>（可选）若需彻底重筛 0 级胚子，可先在「独立工具」执行 <b>全部解除锁定（仅限 0 级）</b>（仅允许在遗器分解页执行，不碰已强化成品）。</li>
  <li>点击 <b>开始批量筛选并锁定</b>，程序会自动将游戏窗口切至前台并完成筛选、高速滚底锁定。</li>
  <li>全部锁定完毕后，可手动清理或使用「独立工具 → <b>自动分解未锁定 0 级遗器</b>」。</li>
</ol>

<h3>工作原理与免责声明</h3>
<ul>
  <li>本工具为非官方玩家自制工具，与米哈游 / HoYoverse 无任何关联。</li>
  <li>仅通过前台截屏本地离线 OCR（RapidOCR）识别文字并模拟鼠标/键盘操作，<b>不读取或修改游戏内存、不注入进程、不修改游戏文件、不拦截网络数据包</b>。</li>
  <li>随时按 <code>Esc</code> / <code>F12</code>、大幅移动鼠标或游戏失焦都会立即中止。</li>
  <li class="warn">请自行了解并承担使用第三方自动化操作工具可能带来的风险。</li>
</ul>
"""


def build_ai_edit_prompt(plans_path: Path) -> str:
    return f"""请你帮我编辑《崩坏：星穹铁道》遗器自动筛选工具的配置文件 `plans.json`（文件路径：`{plans_path}`）。

### 1. JSON 结构规范
```json
{{
  "version": "custom",
  "source": "方案说明（显示在界面上）",
  "plans": {{
    "my_plan_key": {{
      "name": "方案下拉框显示名称",
      "steps": [
        {{
          "step": 1,
          "parts": ["头部", "手部", "脚部", "位面球", "连结绳"],
          "cavern_sets": ["应天涉远的卜者", "闪耀功勋魔法少女"],
          "planar_sets": ["天国@直播间"],
          "main_stats": {{
            "头部": ["生命值"],
            "手部": ["攻击力"],
            "脚部": ["攻击%", "速度"],
            "位面球": ["冰增伤", "攻击%"],
            "连结绳": ["充能效率", "攻击%"]
          }},
          "sub_stats": ["暴击伤害", "暴击率"],
          "sub_min_count": 2
        }}
      ]
    }}
  }},
  "optional_ellen": []
}}
```

### 2. 必须遵守的约束
- `step` 从 `1` 开始连续递增整数。
- `parts` 必须与 `main_stats` 的键完全一致，合法部位：`{", ".join(PART_ORDER)}`。
- 各部位合法主词条简写（工具会自动映射游戏内文案）：
  - 头部：`生命值`
  - 手部：`攻击力`
  - 身体：`{", ".join(PART_MAIN_STATS["身体"])}`
  - 脚部：`{", ".join(PART_MAIN_STATS["脚部"])}`
  - 位面球：`{", ".join(PART_MAIN_STATS["位面球"])}`
  - 连结绳：`{", ".join(PART_MAIN_STATS["连结绳"])}`
- 合法副词条简写：`{", ".join(ALL_SUB_STATS)}`；如果不设副词条，填 `"sub_stats": []` 且 `"sub_min_count": 0`。
- 合法外圈（隧洞遗器，34套）：`{"、".join(ALL_CAVERN_SETS)}`
- 合法内圈（位面饰品，26套）：`{"、".join(ALL_PLANAR_SETS)}`

### 3. 我的修改需求
（请在这里写下你的需求，例如：新增某角色专属筛选步骤 / 删除不刷的套装 / 合并精简步骤 等）
"""


def format_set_summary(sets: List[str]) -> str:
    if not sets:
        return "—"
    return f"({len(sets)}) " + "、".join(sets)


class StepEditorDialog(QDialog):
    """Game-like step editor: Sets (Cavern/Planar tabs), Main Stats (6 Part tabs), Sub Stats."""

    def __init__(self, step_data: dict, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setWindowTitle(f"编辑筛选步骤 · 第 {step_data.get('step', '?')} 步")
        self.resize(760, 600)
        self.step_data = copy.deepcopy(step_data)

        self.cavern_cbs: Dict[str, QCheckBox] = {}
        self.planar_cbs: Dict[str, QCheckBox] = {}
        self.main_cbs: Dict[str, Dict[str, QCheckBox]] = {}
        self.sub_cbs: Dict[str, QCheckBox] = {}

        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 16, 16, 14)
        layout.setSpacing(12)

        tabs = QTabWidget()
        tabs.addTab(self._build_sets_tab(), "  1. 套装（外圈 / 内圈）  ")
        tabs.addTab(self._build_main_tab(), "  2. 部位与主属性  ")
        tabs.addTab(self._build_sub_tab(), "  3. 副属性与词条数  ")
        layout.addWidget(tabs, 1)

        btns = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        btns.button(QDialogButtonBox.Ok).setText("确定应用")
        btns.button(QDialogButtonBox.Ok).setObjectName("PrimaryBtn")
        btns.button(QDialogButtonBox.Cancel).setText("取消")
        btns.button(QDialogButtonBox.Cancel).setObjectName("SecondaryBtn")
        btns.accepted.connect(self._on_accept)
        btns.rejected.connect(self.reject)
        layout.addWidget(btns)

    def _build_set_grid(self, all_sets: List[str], selected: List[str], target_dict: Dict[str, QCheckBox]) -> QWidget:
        wrap = QWidget()
        v = QVBoxLayout(wrap)
        v.setContentsMargins(6, 6, 6, 6)
        v.setSpacing(8)

        # Include any custom set names from JSON that aren't in built-in list
        merged = list(all_sets)
        for s in selected:
            if s not in merged:
                merged.append(s)

        bar = QHBoxLayout()
        search = QLineEdit()
        search.setPlaceholderText("搜索套装名称…")
        bar.addWidget(search, 1)

        btn_all = QPushButton("全选")
        btn_all.setObjectName("SecondaryBtn")
        btn_none = QPushButton("全部清除")
        btn_none.setObjectName("SecondaryBtn")
        bar.addWidget(btn_all)
        bar.addWidget(btn_none)
        v.addLayout(bar)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        inner = QWidget()
        grid = QGridLayout(inner)
        grid.setHorizontalSpacing(18)
        grid.setVerticalSpacing(10)

        sel_set = set(selected)
        for i, name in enumerate(merged):
            cb = QCheckBox(name)
            cb.setChecked(name in sel_set)
            target_dict[name] = cb
            grid.addWidget(cb, i // 2, i % 2)
        grid.setRowStretch(len(merged) // 2 + 1, 1)
        scroll.setWidget(inner)
        v.addWidget(scroll, 1)

        def on_filter(txt: str):
            q = txt.strip()
            for name, cb in target_dict.items():
                cb.setVisible((not q) or (q in name))

        search.textChanged.connect(on_filter)
        btn_all.clicked.connect(lambda: [cb.setChecked(True) for cb in target_dict.values() if cb.isVisible()])
        btn_none.clicked.connect(lambda: [cb.setChecked(False) for cb in target_dict.values()])
        return wrap

    def _build_sets_tab(self) -> QWidget:
        sub_tabs = QTabWidget()
        sub_tabs.addTab(
            self._build_set_grid(ALL_CAVERN_SETS, self.step_data.get("cavern_sets", []), self.cavern_cbs),
            "隧洞遗器（外圈）",
        )
        sub_tabs.addTab(
            self._build_set_grid(ALL_PLANAR_SETS, self.step_data.get("planar_sets", []), self.planar_cbs),
            "位面饰品（内圈）",
        )
        return sub_tabs

    def _build_main_tab(self) -> QWidget:
        wrap = QWidget()
        v = QVBoxLayout(wrap)
        v.setContentsMargins(6, 6, 6, 6)
        v.setSpacing(8)

        tip = QLabel("与游戏内逻辑一致：在某个部位下勾选主词条，即表示筛选该部位；留空则不筛选该部位。")
        tip.setObjectName("Muted")
        v.addWidget(tip)

        part_tabs = QTabWidget()
        existing_main = self.step_data.get("main_stats", {})
        for part in PART_ORDER:
            p_widget = QWidget()
            pv = QVBoxLayout(p_widget)
            pv.setContentsMargins(12, 12, 12, 12)
            pv.setSpacing(10)

            bar = QHBoxLayout()
            b_all = QPushButton("全选本部位主词条")
            b_all.setObjectName("SecondaryBtn")
            b_clr = QPushButton("清空本部位")
            b_clr.setObjectName("SecondaryBtn")
            bar.addWidget(b_all)
            bar.addWidget(b_clr)
            bar.addStretch(1)
            pv.addLayout(bar)

            grid = QGridLayout()
            grid.setHorizontalSpacing(24)
            grid.setVerticalSpacing(12)
            self.main_cbs[part] = {}
            cur_list = set(existing_main.get(part, []))
            for idx, stat in enumerate(PART_MAIN_STATS[part]):
                cb = QCheckBox(stat)
                cb.setChecked(stat in cur_list)
                self.main_cbs[part][stat] = cb
                grid.addWidget(cb, idx // 2, idx % 2)
            pv.addLayout(grid)
            pv.addStretch(1)

            b_all.clicked.connect(lambda _, p=part: [c.setChecked(True) for c in self.main_cbs[p].values()])
            b_clr.clicked.connect(lambda _, p=part: [c.setChecked(False) for c in self.main_cbs[p].values()])
            part_tabs.addTab(p_widget, f" {part} ")

        v.addWidget(part_tabs, 1)
        return wrap

    def _build_sub_tab(self) -> QWidget:
        wrap = QWidget()
        v = QVBoxLayout(wrap)
        v.setContentsMargins(14, 14, 14, 14)
        v.setSpacing(14)

        row_cnt = QHBoxLayout()
        row_cnt.addWidget(QLabel("包含以下任意属性的词条数（0 表示不设副词条）："))
        self.spn_sub_min = QSpinBox()
        self.spn_sub_min.setRange(0, 4)
        self.spn_sub_min.setValue(int(self.step_data.get("sub_min_count", 0)))
        row_cnt.addWidget(self.spn_sub_min)
        row_cnt.addStretch(1)
        btn_clr = QPushButton("清空副词条")
        btn_clr.setObjectName("SecondaryBtn")
        btn_clr.clicked.connect(self._clear_sub)
        row_cnt.addWidget(btn_clr)
        v.addLayout(row_cnt)

        grid = QGridLayout()
        grid.setHorizontalSpacing(28)
        grid.setVerticalSpacing(14)
        cur_sub = set(self.step_data.get("sub_stats", []))
        for idx, stat in enumerate(ALL_SUB_STATS):
            cb = QCheckBox(stat)
            cb.setChecked(stat in cur_sub)
            self.sub_cbs[stat] = cb
            grid.addWidget(cb, idx // 2, idx % 2)
        v.addLayout(grid)
        v.addStretch(1)
        return wrap

    def _clear_sub(self) -> None:
        for cb in self.sub_cbs.values():
            cb.setChecked(False)
        self.spn_sub_min.setValue(0)

    def _on_accept(self) -> None:
        cav = [name for name, cb in self.cavern_cbs.items() if cb.isChecked()]
        pla = [name for name, cb in self.planar_cbs.items() if cb.isChecked()]
        main_stats: Dict[str, List[str]] = {}
        parts: List[str] = []
        for part in PART_ORDER:
            chosen = [st for st, cb in self.main_cbs[part].items() if cb.isChecked()]
            if chosen:
                parts.append(part)
                main_stats[part] = chosen

        if not parts:
            QMessageBox.warning(self, "未选择部位", "请至少在一个部位下勾选主词条！")
            return

        sub_stats = [st for st, cb in self.sub_cbs.items() if cb.isChecked()]
        sub_min = self.spn_sub_min.value()
        if not sub_stats:
            sub_min = 0
        elif sub_min <= 0:
            sub_min = 1
        elif sub_min > len(sub_stats):
            sub_min = len(sub_stats)

        self.step_data["parts"] = parts
        self.step_data["cavern_sets"] = cav
        self.step_data["planar_sets"] = pla
        self.step_data["main_stats"] = main_stats
        self.step_data["sub_stats"] = sub_stats
        self.step_data["sub_min_count"] = sub_min
        self.accept()


class RelicCleanerWindow(QMainWindow):
    sig_log = pyqtSignal(str)
    sig_progress = pyqtSignal(int)
    sig_status = pyqtSignal(str)
    sig_done = pyqtSignal()
    sig_ask_confirm = pyqtSignal(str, object, object)

    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle(APP_TITLE)
        self.resize(1120, 760)
        self.setMinimumSize(960, 660)

        self.plans_path: Path = ensure_default_plans_file()
        self.plans_data: dict = {}
        self.plan_keys: List[str] = []
        self.current_steps: List[dict] = []
        self.dirty = False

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

        # ---- Left Sidebar (Moongazer crisp white) ----
        sidebar = QFrame()
        sidebar.setObjectName("Sidebar")
        sidebar.setFixedWidth(210)
        sb_layout = QVBoxLayout(sidebar)
        sb_layout.setContentsMargins(14, 20, 14, 16)
        sb_layout.setSpacing(6)

        brand = QLabel("✦ 星穹遗器助手")
        brand.setObjectName("BrandTitle")
        sub = QLabel("V4.8 零多锁 · 可视化配置")
        sub.setObjectName("BrandSub")
        sb_layout.addWidget(brand)
        sb_layout.addWidget(sub)
        sb_layout.addSpacing(16)

        self.nav_buttons: List[QPushButton] = []
        nav_items = [
            ("▶  运行中心", 0),
            ("✎  方案预览与编辑", 1),
            ("⚙  独立工具", 2),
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

        btn_ai_sb = QPushButton("📋 复制 AI 编辑提示词")
        btn_ai_sb.setObjectName("AccentBtn")
        btn_ai_sb.setCursor(Qt.PointingHandCursor)
        btn_ai_sb.clicked.connect(self._copy_ai_prompt)
        sb_layout.addWidget(btn_ai_sb)
        sb_layout.addSpacing(8)

        self.lbl_admin_badge = QLabel("管理员权限 ✓" if is_admin() else "非管理员 ⚠")
        self.lbl_admin_badge.setObjectName("BadgeOk" if is_admin() else "BadgeWarn")
        self.lbl_admin_badge.setAlignment(Qt.AlignCenter)
        sb_layout.addWidget(self.lbl_admin_badge)

        self.lbl_game_badge = QLabel("检测游戏窗口中...")
        self.lbl_game_badge.setObjectName("BadgeWarn")
        self.lbl_game_badge.setAlignment(Qt.AlignCenter)
        sb_layout.addWidget(self.lbl_game_badge)

        tip = QLabel("随时按 Esc / F12 急停")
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
        self.stack.addWidget(self._build_preview_page())
        self.stack.addWidget(self._build_tools_page())
        self.stack.addWidget(self._build_about_page())
        right_layout.addWidget(self.stack, 1)

        # Global bottom status bar + progress + stop
        self.bottom_bar = QFrame()
        self.bottom_bar.setObjectName("Card")
        bb_layout = QVBoxLayout(self.bottom_bar)
        bb_layout.setContentsMargins(14, 10, 14, 10)
        bb_layout.setSpacing(6)

        row_top = QHBoxLayout()
        self.lbl_run_status = QLabel("就绪 · 点击运行将自动切回《崩坏：星穹铁道》前台")
        self.lbl_run_status.setStyleSheet("color: #2E66E7; font-weight: 700;")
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

        # Card 1: Config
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
        self.cmb_plan.setMinimumWidth(320)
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

        # Card 2: Options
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

        r_ctrl.addSpacing(18)
        r_ctrl.addWidget(QLabel("操作速度："))
        self.sld_speed = QSlider(Qt.Horizontal)
        self.sld_speed.setRange(7, 15)
        self.sld_speed.setValue(10)
        self.sld_speed.setFixedWidth(120)
        self.lbl_speed_val = QLabel("1.0x")
        self.lbl_speed_val.setStyleSheet("color: #2E66E7; font-weight: 700;")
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

        # Log Console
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

    def _build_preview_page(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(10)

        # Toolbar card for quick editing + AI prompt copy
        tb_card = QFrame()
        tb_card.setObjectName("Card")
        tb = QHBoxLayout(tb_card)
        tb.setContentsMargins(12, 10, 12, 10)
        tb.setSpacing(8)

        btn_add = QPushButton("＋ 新增步骤")
        btn_add.setObjectName("SecondaryBtn")
        btn_add.setCursor(Qt.PointingHandCursor)
        btn_add.clicked.connect(self._add_step)
        tb.addWidget(btn_add)

        btn_edit = QPushButton("✎ 编辑步骤")
        btn_edit.setObjectName("AccentBtn")
        btn_edit.setCursor(Qt.PointingHandCursor)
        btn_edit.clicked.connect(self._edit_selected_step)
        tb.addWidget(btn_edit)

        btn_del = QPushButton("删除")
        btn_del.setObjectName("SecondaryBtn")
        btn_del.setCursor(Qt.PointingHandCursor)
        btn_del.clicked.connect(self._delete_selected_step)
        tb.addWidget(btn_del)

        btn_up = QPushButton("↑ 上移")
        btn_up.setObjectName("SecondaryBtn")
        btn_up.setCursor(Qt.PointingHandCursor)
        btn_up.clicked.connect(lambda: self._move_selected_step(-1))
        tb.addWidget(btn_up)

        btn_dn = QPushButton("↓ 下移")
        btn_dn.setObjectName("SecondaryBtn")
        btn_dn.setCursor(Qt.PointingHandCursor)
        btn_dn.clicked.connect(lambda: self._move_selected_step(1))
        tb.addWidget(btn_dn)

        tb.addStretch(1)

        btn_ai = QPushButton("📋 复制 AI 编辑提示词")
        btn_ai.setObjectName("AccentBtn")
        btn_ai.setCursor(Qt.PointingHandCursor)
        btn_ai.clicked.connect(self._copy_ai_prompt)
        tb.addWidget(btn_ai)

        self.btn_save_cfg = QPushButton("💾 保存配置")
        self.btn_save_cfg.setObjectName("PrimaryBtn")
        self.btn_save_cfg.setCursor(Qt.PointingHandCursor)
        self.btn_save_cfg.clicked.connect(self._save_config)
        tb.addWidget(self.btn_save_cfg)

        btn_export = QPushButton("另存为分享")
        btn_export.setObjectName("SecondaryBtn")
        btn_export.setCursor(Qt.PointingHandCursor)
        btn_export.clicked.connect(self._export_config)
        tb.addWidget(btn_export)

        layout.addWidget(tb_card)

        hint = QLabel("双击任意一行即可像游戏内一样可视化编辑套装与主副词条；外圈/内圈列直接显示数量与名称（过长自动省略）")
        hint.setObjectName("Muted")
        layout.addWidget(hint)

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
        self.table.verticalHeader().setDefaultSectionSize(34)

        hh = self.table.horizontalHeader()
        hh.setSectionResizeMode(0, QHeaderView.Fixed)
        hh.setSectionResizeMode(1, QHeaderView.Interactive)
        hh.setSectionResizeMode(2, QHeaderView.Stretch)
        hh.setSectionResizeMode(3, QHeaderView.Stretch)
        hh.setSectionResizeMode(4, QHeaderView.Interactive)
        self.table.setColumnWidth(0, 52)
        self.table.setColumnWidth(1, 165)
        self.table.setColumnWidth(4, 175)

        self.table.itemSelectionChanged.connect(self._on_table_select)
        self.table.cellDoubleClicked.connect(lambda _r, _c: self._edit_selected_step())
        layout.addWidget(self.table, 1)

        self.txt_detail = QTextEdit()
        self.txt_detail.setReadOnly(True)
        self.txt_detail.setFixedHeight(130)
        self.txt_detail.setPlaceholderText("点击上方任意一步查看完整套装名单与各部位主词条；双击即可快速编辑…")
        layout.addWidget(self.txt_detail)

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
        lbl3.setStyleSheet("color: #C93636; font-size: 14px; font-weight: 700;")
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

    # ---- Config Loading, Editing & Saving ----
    def _load_config(self, path: Path) -> None:
        try:
            data = load_plans_file(path)
        except Exception as e:
            QMessageBox.critical(self, "配置加载失败", f"无法解析配置文件：\n{path}\n\n{e}")
            return
        self.plans_path = path
        self.plans_data = data
        self.dirty = False
        self.plan_keys = list(data["plans"].keys())
        self.cmb_plan.blockSignals(True)
        self.cmb_plan.clear()
        for k in self.plan_keys:
            self.cmb_plan.addItem(data["plans"][k].get("name", k))
        self.cmb_plan.blockSignals(False)
        if self.plan_keys:
            self.cmb_plan.setCurrentIndex(0)
            self._on_plan_changed()
        self._update_config_label()

    def _update_config_label(self) -> None:
        src = self.plans_data.get("source", self.plans_path.name)
        mark = "  [有未保存修改]" if self.dirty else ""
        self.lbl_config_info.setText(f"配置文件：{self.plans_path}   |   来源：{src}{mark}")

    def _on_plan_changed(self) -> None:
        idx = self.cmb_plan.currentIndex()
        if idx < 0 or idx >= len(self.plan_keys):
            return
        key = self.plan_keys[idx]
        self.current_steps = self.plans_data["plans"][key]["steps"]
        self._renumber_steps()
        self.spn_start.setValue(1)
        self.spn_end.setValue(max(1, len(self.current_steps)))
        self.spn_preset_end.setValue(max(1, len(self.current_steps)))
        self._populate_preview_table()

    def _renumber_steps(self) -> None:
        for i, s in enumerate(self.current_steps, 1):
            s["step"] = i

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

    def _add_step(self) -> None:
        new_step = {
            "step": len(self.current_steps) + 1,
            "parts": ["头部", "手部"],
            "cavern_sets": [],
            "planar_sets": [],
            "main_stats": {"头部": ["生命值"], "手部": ["攻击力"]},
            "sub_stats": ["暴击伤害", "暴击率"],
            "sub_min_count": 2,
        }
        dlg = StepEditorDialog(new_step, self)
        if dlg.exec_() == QDialog.Accepted:
            self.current_steps.append(dlg.step_data)
            self._renumber_steps()
            self.dirty = True
            self._populate_preview_table()
            self.spn_end.setValue(len(self.current_steps))
            self.table.selectRow(len(self.current_steps) - 1)
            self._update_config_label()

    def _edit_selected_step(self) -> None:
        row = self.table.currentRow()
        if row < 0 or row >= len(self.current_steps):
            QMessageBox.information(self, "提示", "请先在列表中点击选中要编辑的步骤。")
            return
        dlg = StepEditorDialog(self.current_steps[row], self)
        if dlg.exec_() == QDialog.Accepted:
            self.current_steps[row] = dlg.step_data
            self._renumber_steps()
            self.dirty = True
            self._populate_preview_table()
            self.table.selectRow(row)
            self._on_table_select()
            self._update_config_label()

    def _delete_selected_step(self) -> None:
        row = self.table.currentRow()
        if row < 0 or row >= len(self.current_steps):
            return
        ans = QMessageBox.question(self, "删除步骤", f"确认删除第 {row + 1} 步吗？", QMessageBox.Yes | QMessageBox.No)
        if ans != QMessageBox.Yes:
            return
        del self.current_steps[row]
        self._renumber_steps()
        self.dirty = True
        self._populate_preview_table()
        self.spn_end.setValue(max(1, len(self.current_steps)))
        self._update_config_label()

    def _move_selected_step(self, delta: int) -> None:
        row = self.table.currentRow()
        target = row + delta
        if row < 0 or target < 0 or target >= len(self.current_steps):
            return
        self.current_steps[row], self.current_steps[target] = self.current_steps[target], self.current_steps[row]
        self._renumber_steps()
        self.dirty = True
        self._populate_preview_table()
        self.table.selectRow(target)
        self._update_config_label()

    def _save_config(self) -> None:
        try:
            self.plans_path.write_text(json.dumps(self.plans_data, ensure_ascii=False, indent=2), encoding="utf-8")
            self.dirty = False
            self._update_config_label()
            QMessageBox.information(self, "保存成功", f"配置已保存到：\n{self.plans_path}")
        except Exception as e:
            QMessageBox.critical(self, "保存失败", str(e))

    def _export_config(self) -> None:
        p, _ = QFileDialog.getSaveFileName(
            self,
            "另存为分享配置",
            str(get_app_dir() / "my_relic_plan.json"),
            "JSON 配置文件 (*.json)",
        )
        if not p:
            return
        try:
            Path(p).write_text(json.dumps(self.plans_data, ensure_ascii=False, indent=2), encoding="utf-8")
            QMessageBox.information(self, "导出成功", f"已导出可分享配置：\n{p}")
        except Exception as e:
            QMessageBox.critical(self, "导出失败", str(e))

    def _copy_ai_prompt(self) -> None:
        prompt = build_ai_edit_prompt(self.plans_path)
        QApplication.clipboard().setText(prompt)
        QMessageBox.information(
            self,
            "已复制到剪贴板",
            "已复制完整的 AI Agent 编辑提示词（包含 JSON 结构规范、全部 60 套遗器标准名与主副词条字典）。\n\n直接粘贴给任意 AI 工具，补上你的筛选想法即可让它帮你修改或生成 plans.json！",
        )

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

    # ---- Status & Execution ----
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
        ans = QMessageBox.question(self, "等待确认", prompt, QMessageBox.Ok | QMessageBox.Cancel, QMessageBox.Ok)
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

        self._switch_page(0)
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
