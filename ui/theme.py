"""Palette + global stylesheet (PRD section 7)."""
from __future__ import annotations

BG = "#F7F8FA"
CARD = "#FFFFFF"
TEXT = "#20242B"
TEXT_2 = "#747B86"
PRIMARY = "#356AE6"
PRIMARY_HOVER = "#2B5BD0"
GREEN = "#249B68"
ORANGE = "#D99528"
RED = "#D9534F"
BORDER = "#E7EAF0"
HOVER = "#F0F3FA"
SELECTED = "#EAF0FD"
SIDEBAR = "#FFFFFF"

FONT_FAMILY = '"Microsoft YaHei UI", "Microsoft YaHei", "Segoe UI", "等线"'


def stylesheet() -> str:
    return f"""
* {{ font-family: {FONT_FAMILY}; font-size: 13px; color: {TEXT}; }}
QWidget {{ background: {BG}; }}
QMainWindow, QDialog {{ background: {BG}; }}

#Sidebar {{ background: {SIDEBAR}; border-right: 1px solid {BORDER}; }}
#Brand {{ font-size: 17px; font-weight: 600; padding: 18px 20px 4px 20px; }}
#BrandSub {{ color: {TEXT_2}; font-size: 11px; padding: 0 20px 14px 22px; }}

QPushButton#NavButton {{
    text-align: left; padding: 9px 14px; border: none; border-radius: 8px;
    background: transparent; color: {TEXT}; margin: 2px 10px; font-size: 13px;
}}
QPushButton#NavButton:hover {{ background: {HOVER}; }}
QPushButton#NavButton:checked {{ background: {SELECTED}; color: {PRIMARY}; font-weight: 600; }}

#PageTitle {{ font-size: 22px; font-weight: 600; }}
#PageSub {{ color: {TEXT_2}; font-size: 12px; }}
#Muted {{ color: {TEXT_2}; font-size: 12px; }}

QFrame#Card {{
    background: {CARD}; border: 1px solid {BORDER}; border-radius: 10px;
}}
QWidget#TransparentRoot, QWidget#Transparent {{
    background: transparent;
}}
QFrame#Card QLabel, QFrame#Card QWidget#Transparent, QWidget#CardBody {{
    background: transparent;
}}
QCheckBox, QRadioButton {{ background: transparent; }}

QLineEdit, QTextEdit, QPlainTextEdit, QComboBox, QAbstractSpinBox {{
    background: {CARD}; border: 1px solid {BORDER}; border-radius: 8px;
    padding: 6px 9px; min-height: 20px; selection-background-color: {SELECTED};
    selection-color: {TEXT};
}}
QLineEdit:focus, QTextEdit:focus, QPlainTextEdit:focus, QComboBox:focus,
QAbstractSpinBox:focus {{ border: 1px solid {PRIMARY}; }}
/* 上下箭头按钮不设子控件样式时会被背景色覆盖/越出边框 */
QAbstractSpinBox::up-button, QAbstractSpinBox::down-button {{
    width: 0; height: 0; border: none; background: transparent;
}}
QLineEdit#SpinBox {{
    border: 1px solid {BORDER}; border-radius: 8px; padding: 6px 10px;
    background: {CARD}; min-height: 20px;
}}
QComboBox::drop-down {{ border: none; width: 22px; }}
QComboBox QAbstractItemView {{
    background: {CARD}; border: 1px solid {BORDER}; selection-background-color: {SELECTED};
    selection-color: {TEXT}; outline: none;
}}

QPushButton {{
    background: {CARD}; border: 1px solid {BORDER}; border-radius: 8px;
    padding: 7px 14px; min-height: 20px;
}}
QPushButton:hover {{ border-color: #CFD6E3; background: #FBFCFE; }}
QPushButton:pressed {{ background: {HOVER}; }}
QPushButton:disabled {{ color: #B3B9C3; background: #F5F6F8; }}
QPushButton#Primary {{
    background: {PRIMARY}; color: white; border: 1px solid {PRIMARY}; font-weight: 600;
}}
QPushButton#Primary:hover {{ background: {PRIMARY_HOVER}; border-color: {PRIMARY_HOVER}; }}
QPushButton#Primary:disabled {{ background: #A9BDF0; border-color: #A9BDF0; color: #F4F6FC; }}
QPushButton#Ghost {{ background: transparent; border: 1px solid transparent; color: {TEXT_2}; }}
QPushButton#Ghost:hover {{ background: {HOVER}; color: {TEXT}; }}
QPushButton#Danger {{ color: {RED}; }}
QPushButton#Danger:hover {{ background: #FDF0F0; border-color: #F2C9C7; }}
QPushButton#Link {{ border: none; background: transparent; color: {PRIMARY}; padding: 2px 6px; }}
QPushButton#Link:hover {{ text-decoration: underline; }}

/* 复选框高度须覆盖指示器，否则布局只按文字高度分配，出现上下重叠 */
QCheckBox {{ spacing: 8px; min-height: 26px; }}
QCheckBox::indicator {{ width: 17px; height: 17px; border-radius: 5px; border: 1px solid #C8CFDB; background: {CARD}; }}
QCheckBox::indicator:hover {{ border-color: {PRIMARY}; }}
QCheckBox::indicator:checked {{ background: {GREEN}; border-color: {GREEN}; image: none; }}

QListWidget {{ background: transparent; border: none; outline: none; }}
QListWidget::item {{ border: none; }}

QScrollArea {{ border: none; background: transparent; }}
QScrollArea > QWidget > QWidget {{ background: transparent; }}

QScrollBar:vertical {{ background: transparent; width: 10px; margin: 2px; }}
QScrollBar::handle:vertical {{ background: #D5DAE3; border-radius: 4px; min-height: 30px; }}
QScrollBar::handle:vertical:hover {{ background: #BCC4D1; }}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{ height: 0; }}
QScrollBar:horizontal {{ background: transparent; height: 10px; margin: 2px; }}
QScrollBar::handle:horizontal {{ background: #D5DAE3; border-radius: 4px; min-width: 30px; }}
QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal {{ width: 0; }}

QTableWidget {{
    background: {CARD}; border: 1px solid {BORDER}; border-radius: 10px;
    gridline-color: {BORDER}; selection-background-color: {SELECTED}; selection-color: {TEXT};
}}
QHeaderView::section {{
    background: #FBFCFE; border: none; border-bottom: 1px solid {BORDER}; padding: 7px 8px;
    color: {TEXT_2}; font-weight: 600;
}}
QTableWidget::item {{ padding: 4px 6px; }}
QTableCornerButton::section {{ background: #FBFCFE; border: none; }}

QProgressBar {{ background: #EDF0F5; border: none; border-radius: 4px; height: 8px; text-align: center; }}
QProgressBar::chunk {{ background: {GREEN}; border-radius: 4px; }}

QToolTip {{ background: {TEXT}; color: white; border: none; padding: 5px 8px; border-radius: 6px; }}
QMenu {{ background: {CARD}; border: 1px solid {BORDER}; border-radius: 8px; padding: 5px; }}
QMenu::item {{ padding: 7px 22px 7px 12px; border-radius: 6px; }}
QMenu::item:selected {{ background: {SELECTED}; color: {PRIMARY}; }}
QMenu::separator {{ height: 1px; background: {BORDER}; margin: 5px 8px; }}

QStatusBar {{ background: {CARD}; border-top: 1px solid {BORDER}; color: {TEXT_2}; }}
QCalendarWidget QWidget {{ alternate-background-color: {CARD}; }}
QCalendarWidget QAbstractItemView:enabled {{
    selection-background-color: {PRIMARY}; selection-color: white; background: {CARD};
}}
QCalendarWidget QToolButton {{ background: transparent; border: none; padding: 4px 8px; }}
"""


# ------------------------------------------------------------------ badges
def badge_css(kind: str) -> str:
    """Small colored pill for status / priority. Text is always present (a11y)."""
    palette = {
        "普通": ("#EDF0F5", TEXT_2),
        "重要": ("#FFF4E0", "#A36B12"),
        "紧急": ("#FDECEC", RED),
        "已完成": ("#E4F5ED", GREEN),
        "未完成": ("#FDECEC", RED),
        "待完成": ("#EDF0F5", TEXT_2),
        "补录": ("#FFF4E0", "#A36B12"),
        "延期复制": ("#EAF0FD", PRIMARY),
        "正常": ("#EDF0F5", TEXT_2),
    }
    bg, fg = palette.get(kind, ("#EDF0F5", TEXT_2))
    return (
        f"QLabel {{ background:{bg}; color:{fg}; border-radius:5px; padding:1px 7px;"
        " font-size:11px; font-weight:600; }"
    )
