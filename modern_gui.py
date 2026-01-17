"""
OmniDictate Pro v8.0 - Cyberpunk Edition
=========================================
Neon + Glassmorphism + Dark Mode
Based on ui-ux-pro-max design system
"""

import sys
import os
import time
import datetime
import json
import ctypes
import logging
from pathlib import Path

from PySide6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout, 
    QLabel, QPushButton, QTextEdit, QCheckBox, QComboBox, 
    QStackedWidget, QFrame, QScrollArea, QDialog,
    QSizePolicy, QSystemTrayIcon, QMenu, QLineEdit,
    QGraphicsDropShadowEffect
)
from PySide6.QtCore import (
    Qt, QTimer, Signal, Slot, QThread, QSize, QPoint, 
    QPropertyAnimation, QEasingCurve, QRect, Property, QRectF
)
from PySide6.QtGui import (
    QIcon, QFont, QColor, QPainter, QBrush, QPen, 
    QFontMetrics, QPainterPath, QLinearGradient, QPixmap
)
from pynput import keyboard

from core_logic import DictationWorker

# =============================================================================
# LOGGING CONFIGURATION
# =============================================================================
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    handlers=[
        logging.StreamHandler(),
        logging.FileHandler("omnidictate.log", encoding="utf-8")
    ]
)
logger = logging.getLogger("OmniDictate")

# =============================================================================
# CONSTANTS
# =============================================================================
# Get script directory for absolute paths
SCRIPT_DIR = Path(__file__).parent.resolve()

APP_NAME = "OmniDictate Pro"
VERSION = "8.0.0 Cyberpunk"
ICON_PATH = str(SCRIPT_DIR / "icon.ico")
THEME_PATH = str(SCRIPT_DIR / "cyberpunk_theme.qss")
HISTORY_FILE = str(SCRIPT_DIR / "transcription_history.json")
STATS_FILE = str(SCRIPT_DIR / "transcription_stats.json")

# Cyberpunk Color Palette
COLOR_BG_BASE = "#0A0A0F"
COLOR_BG_SURFACE = "#12121A"
COLOR_NEON_CYAN = "#00F5FF"
COLOR_NEON_PURPLE = "#BD00FF"
COLOR_NEON_PINK = "#FF00AA"
COLOR_NEON_YELLOW = "#FFE500"
COLOR_TEXT_PRIMARY = "#E8E8E8"
COLOR_TEXT_SECONDARY = "#8B8B9A"

# Set Windows AppUserModelID for correct taskbar grouping (must be before QApplication)
# Moved to main block

# =============================================================================
# TRANSCRIPTION STATS (Persistent)
# =============================================================================
class TranscriptionStats:
    """实时转录统计类，支持持久化"""
    
    def __init__(self, stats_file: str = STATS_FILE):
        self.stats_file = stats_file
        self.total_chars = 0
        self.total_seconds = 0
        self.session_count = 0
        self.today_chars = 0
        self.today_seconds = 0
        self.today_date = datetime.date.today().isoformat()
        self.load()
    
    def load(self):
        if os.path.exists(self.stats_file):
            try:
                with open(self.stats_file, 'r', encoding='utf-8') as f:
                    data = json.load(f)
                    self.total_chars = data.get("total_chars", 0)
                    self.total_seconds = data.get("total_seconds", 0)
                    self.session_count = data.get("session_count", 0)
                    saved_date = data.get("today_date", "")
                    if saved_date == datetime.date.today().isoformat():
                        self.today_chars = data.get("today_chars", 0)
                        self.today_seconds = data.get("today_seconds", 0)
                    else:
                        self.today_chars = 0
                        self.today_seconds = 0
                    self.today_date = datetime.date.today().isoformat()
                logger.info(f"Loaded stats: {self.total_chars} chars, {self.session_count} sessions")
            except Exception as e:
                logger.warning(f"Failed to load stats: {e}")
    
    def save(self):
        try:
            with open(self.stats_file, 'w', encoding='utf-8') as f:
                json.dump({
                    "total_chars": self.total_chars,
                    "total_seconds": self.total_seconds,
                    "session_count": self.session_count,
                    "today_chars": self.today_chars,
                    "today_seconds": self.today_seconds,
                    "today_date": self.today_date
                }, f, ensure_ascii=False, indent=2)
        except Exception as e:
            logger.error(f"Failed to save stats: {e}")
    
    def add_transcription(self, text: str, duration_seconds: float):
        char_count = len(text)
        self.total_chars += char_count
        self.total_seconds += duration_seconds
        self.session_count += 1
        self.today_chars += char_count
        self.today_seconds += duration_seconds
        self.save()
    
    @property
    def today_minutes(self) -> int:
        return int(self.today_seconds // 60)
    
    @property
    def chars_per_minute(self) -> int:
        if self.today_seconds < 1:
            return 0
        return int(self.today_chars / (self.today_seconds / 60))

# =============================================================================
# TRANSCRIPTION HISTORY (Persistent)
# =============================================================================
class TranscriptionHistory:
    """历史记录持久化类"""
    
    def __init__(self, history_file: str = HISTORY_FILE, max_items: int = 100):
        self.history_file = history_file
        self.max_items = max_items
        self.items = []
        self.load()
    
    def load(self):
        if os.path.exists(self.history_file):
            try:
                with open(self.history_file, 'r', encoding='utf-8') as f:
                    self.items = json.load(f)
                logger.info(f"Loaded {len(self.items)} history items")
            except Exception as e:
                logger.warning(f"Failed to load history: {e}")
                self.items = []
    
    def save(self):
        try:
            with open(self.history_file, 'w', encoding='utf-8') as f:
                json.dump(self.items[-self.max_items:], f, ensure_ascii=False, indent=2)
        except Exception as e:
            logger.error(f"Failed to save history: {e}")
    
    def add(self, raw_text: str, processed_text: str, duration: float = 0):
        item = {
            "raw": raw_text,
            "processed": processed_text,
            "timestamp": datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "duration": duration
        }
        self.items.append(item)
        self.save()
        return item
    
    def clear(self):
        self.items = []
        self.save()
    
    def get_today_items(self):
        today = datetime.date.today().isoformat()
        return [i for i in self.items if i["timestamp"].startswith(today)]

# =============================================================================
# CUSTOM TOGGLE SWITCH (SaaS Style)
# =============================================================================
class ToggleSwitch(QWidget):
    """Cyberpunk Neon Toggle Switch"""
    toggled = Signal(bool)
    
    # Circle radius
    RADIUS = 9
    PADDING = 3

    def __init__(self, parent=None, checked=False):
        super().__init__(parent)
        self.setFixedSize(50, 26)
        self._checked = checked
        # OFF position = padding + radius, ON position = width - padding - radius
        self._circle_pos = (self.width() - self.PADDING - self.RADIUS) if checked else (self.PADDING + self.RADIUS)
        self.animation = QPropertyAnimation(self, b"circle_pos", self)
        self.animation.setDuration(180)
        self.animation.setEasingCurve(QEasingCurve.OutCubic)

    def isChecked(self) -> bool:
        return self._checked

    def setChecked(self, checked: bool):
        if self._checked != checked:
            self._checked = checked
            self._start_animation()
            self.update()
            self.toggled.emit(checked)
    
    def mouseReleaseEvent(self, event):
        if event.button() == Qt.LeftButton:
            self.setChecked(not self._checked)

    def _start_animation(self):
        end = (self.width() - self.PADDING - self.RADIUS) if self._checked else (self.PADDING + self.RADIUS)
        self.animation.setStartValue(self._circle_pos)
        self.animation.setEndValue(end)
        self.animation.start()

    def get_circle_pos(self): 
        return self._circle_pos
    
    def set_circle_pos(self, pos): 
        self._circle_pos = pos
        self.update()
    
    circle_pos = Property(float, get_circle_pos, set_circle_pos)

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        
        center_y = self.height() // 2
        
        # Cyberpunk neon track
        if self._checked:
            # Neon cyan glow when ON
            bg = QColor(COLOR_NEON_CYAN)
            # Draw glow effect
            glow = QColor(COLOR_NEON_CYAN)
            glow.setAlpha(60)
            p.setBrush(QBrush(glow))
            p.setPen(Qt.NoPen)
            p.drawRoundedRect(-2, -2, self.width()+4, self.height()+4, 15, 15)
        else:
            bg = QColor("#3A3A4A")
        
        p.setBrush(QBrush(bg))
        p.setPen(Qt.NoPen)
        p.drawRoundedRect(0, 0, self.width(), self.height(), 13, 13)
        
        # Circle thumb with neon border when ON
        if self._checked:
            p.setPen(QPen(QColor(COLOR_NEON_CYAN), 2))
            p.setBrush(QBrush(QColor(COLOR_BG_BASE)))
        else:
            p.setPen(Qt.NoPen)
            p.setBrush(QBrush(QColor("#8B8B9A")))
        p.drawEllipse(QPoint(int(self._circle_pos), center_y), self.RADIUS, self.RADIUS)

# =============================================================================
# WAVEFORM VISUALIZER
# =============================================================================
class WaveformWidget(QWidget):
    """音频波形可视化组件"""
    
    def __init__(self, parent=None, bar_count: int = 20):
        super().__init__(parent)
        self.bar_count = bar_count
        self.levels = [0.0] * bar_count
        self.setFixedSize(120, 30)
        
        # Animation timer for smooth decay
        self.decay_timer = QTimer(self)
        self.decay_timer.timeout.connect(self._decay)
        self.decay_timer.start(50)
    
    def update_level(self, amplitude: float):
        """Update with new amplitude value (0.0 - 1.0)"""
        amplitude = max(0.0, min(1.0, amplitude))
        self.levels = self.levels[1:] + [amplitude]
        self.update()
    
    def _decay(self):
        """Smoothly decay old values"""
        changed = False
        for i in range(len(self.levels)):
            if self.levels[i] > 0.02:
                self.levels[i] *= 0.85
                changed = True
            elif self.levels[i] > 0:
                self.levels[i] = 0
                changed = True
        if changed:
            self.update()
    
    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        
        bar_width = (self.width() - 2) / self.bar_count
        mid_y = self.height() / 2
        max_height = self.height() - 4
        
        for i, lvl in enumerate(self.levels):
            h = max(2, lvl * max_height)
            x = 1 + i * bar_width
            y = mid_y - h / 2
            
            # Cyberpunk neon gradient: Cyan -> Purple -> Pink
            ratio = i / self.bar_count
            if ratio < 0.33:
                color = QColor(COLOR_NEON_CYAN)
            elif ratio < 0.66:
                color = QColor(COLOR_NEON_PURPLE)
            else:
                color = QColor(COLOR_NEON_PINK)
            
            # Add glow effect for active bars
            if lvl > 0.1:
                glow_color = QColor(color)
                glow_color.setAlpha(int(60 * lvl))
                p.setBrush(QBrush(glow_color))
                p.setPen(Qt.NoPen)
                p.drawRoundedRect(QRectF(x-1, y-1, bar_width+1, h+2), 2, 2)
            
            p.setBrush(QBrush(color))
            p.setPen(Qt.NoPen)
            p.drawRoundedRect(QRectF(x, y, bar_width - 1, h), 1, 1)

# =============================================================================
# VECTOR ICON HELPER
# =============================================================================
def draw_icon(painter: QPainter, rect: QRect, icon_type: str, active: bool = False):
    """Draw simple vector icons for sidebar navigation"""
    color = QColor(COLOR_NEON_CYAN) if active else QColor(COLOR_TEXT_SECONDARY)
    painter.setPen(QPen(color, 1.5))
    painter.setBrush(Qt.NoBrush)
    
    cx, cy = rect.center().x(), rect.center().y()
    
    if icon_type == "Home":
        path = QPainterPath()
        path.moveTo(cx - 7, cy + 2)
        path.lineTo(cx, cy - 5)
        path.lineTo(cx + 7, cy + 2)
        path.lineTo(cx + 7, cy + 6)
        path.lineTo(cx - 7, cy + 6)
        path.closeSubpath()
        painter.drawPath(path)
    elif icon_type == "Dictionary":
        painter.drawRect(cx - 5, cy - 6, 10, 12)
        painter.drawLine(int(cx - 2), int(cy - 4), int(cx + 2), int(cy - 4))
        painter.drawLine(int(cx - 2), int(cy), int(cx + 2), int(cy))
    elif icon_type == "Settings":
        painter.drawEllipse(QPoint(int(cx), int(cy)), 5, 5)
        for angle in range(0, 360, 45):
            import math
            rad = math.radians(angle)
            painter.drawLine(
                int(cx + 4 * math.cos(rad)), int(cy + 4 * math.sin(rad)),
                int(cx + 7 * math.cos(rad)), int(cy + 7 * math.sin(rad))
            )
    elif icon_type == "About":
        painter.drawEllipse(QPoint(int(cx), int(cy)), 7, 7)
        painter.drawText(QRect(cx - 3, cy - 5, 6, 10), Qt.AlignCenter, "i")

# =============================================================================
# STAT ICON WIDGET (Custom Painted)
# =============================================================================
class StatIconWidget(QWidget):
    """Custom painted neon stat icons"""
    
    def __init__(self, icon_type: str, parent=None):
        super().__init__(parent)
        self.icon_type = icon_type  # "clock", "document", "bolt"
        self.setFixedSize(32, 32)
    
    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        
        cx, cy = self.width() // 2, self.height() // 2
        
        if self.icon_type == "clock":
            # Draw clock (time icon) - Neon Cyan
            color = QColor(COLOR_NEON_CYAN)
            p.setPen(QPen(color, 2))
            p.setBrush(Qt.NoBrush)
            p.drawEllipse(QPoint(cx, cy), 12, 12)
            # Clock hands
            p.drawLine(cx, cy, cx, cy - 7)  # Hour hand (up)
            p.drawLine(cx, cy, cx + 5, cy)  # Minute hand (right)
            
        elif self.icon_type == "document":
            # Draw document (chars icon) - Neon Purple
            color = QColor(COLOR_NEON_PURPLE)
            p.setPen(QPen(color, 2))
            p.setBrush(Qt.NoBrush)
            # Document outline
            path = QPainterPath()
            path.moveTo(cx - 8, cy - 10)
            path.lineTo(cx + 4, cy - 10)
            path.lineTo(cx + 8, cy - 6)
            path.lineTo(cx + 8, cy + 10)
            path.lineTo(cx - 8, cy + 10)
            path.closeSubpath()
            p.drawPath(path)
            # Fold corner
            p.drawLine(cx + 4, cy - 10, cx + 4, cy - 6)
            p.drawLine(cx + 4, cy - 6, cx + 8, cy - 6)
            # Text lines
            p.drawLine(cx - 5, cy - 2, cx + 5, cy - 2)
            p.drawLine(cx - 5, cy + 3, cx + 3, cy + 3)
            
        elif self.icon_type == "bolt":
            # Draw lightning bolt (speed icon) - Neon Yellow/Orange
            color = QColor(COLOR_NEON_YELLOW)
            p.setPen(Qt.NoPen)
            p.setBrush(QBrush(color))
            path = QPainterPath()
            path.moveTo(cx + 2, cy - 12)
            path.lineTo(cx - 6, cy + 2)
            path.lineTo(cx - 1, cy + 2)
            path.lineTo(cx - 3, cy + 12)
            path.lineTo(cx + 6, cy - 2)
            path.lineTo(cx + 1, cy - 2)
            path.closeSubpath()
            p.drawPath(path)

# =============================================================================
# HISTORY ITEM WIDGET
# =============================================================================
class HistoryItemWidget(QFrame):
    """可点击的历史记录卡片"""
    clicked = Signal(str, str)  # raw, processed
    
    def __init__(self, raw_text: str, proc_text: str, timestamp: str):
        super().__init__()
        self.setObjectName("HistoryItem")
        self.setCursor(Qt.PointingHandCursor)
        self.raw_text = raw_text
        self.proc_text = proc_text
        
        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 12, 16, 12)
        layout.setSpacing(6)
        
        # Top row: timestamp
        top = QHBoxLayout()
        ts_label = QLabel(timestamp)
        ts_label.setStyleSheet("color: #9CA3AF; font-size: 12px;")
        top.addWidget(ts_label)
        top.addStretch()
        layout.addLayout(top)
        
        # Content with proper elision
        display_text = proc_text if proc_text else raw_text
        content = QLabel()
        content.setWordWrap(True)
        content.setStyleSheet("color: #374151; font-size: 14px;")
        
        # Smart text truncation
        if len(display_text) > 150:
            content.setText(display_text[:150] + "...")
        else:
            content.setText(display_text)
        layout.addWidget(content)
    
    def mouseReleaseEvent(self, event):
        if event.button() == Qt.LeftButton:
            self.clicked.emit(self.raw_text, self.proc_text)
        super().mouseReleaseEvent(event)

# =============================================================================
# DETAIL DIALOG
# =============================================================================
class DetailDialog(QDialog):
    """查看原始/纠正文本的模态框"""
    
    def __init__(self, parent, raw: str, processed: str):
        super().__init__(parent)
        self.setWindowTitle("View Text")
        self.setFixedSize(550, 420)
        self.setStyleSheet("background: #FFFFFF; border-radius: 12px;")
        
        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 20, 24, 20)
        layout.setSpacing(16)
        
        # Header
        header = QHBoxLayout()
        title = QLabel("View Text")
        title.setStyleSheet("font-size: 18px; font-weight: bold; color: #111827;")
        close_btn = QPushButton("×")
        close_btn.setFixedSize(32, 32)
        close_btn.clicked.connect(self.accept)
        close_btn.setStyleSheet("""
            QPushButton { border: none; font-size: 20px; color: #9CA3AF; border-radius: 16px; }
            QPushButton:hover { background: #F3F4F6; color: #374151; }
        """)
        header.addWidget(title)
        header.addStretch()
        header.addWidget(close_btn)
        layout.addLayout(header)
        
        # Original text
        layout.addWidget(QLabel("Original Text", styleSheet="color: #6B7280; font-size: 13px; font-weight: 600;"))
        orig = QTextEdit()
        orig.setReadOnly(True)
        orig.setText(raw)
        orig.setFixedHeight(100)
        orig.setStyleSheet("background: #F9FAFB; border: 1px solid #E5E7EB; border-radius: 8px; padding: 8px;")
        layout.addWidget(orig)
        
        # Processed text
        layout.addWidget(QLabel("AI Corrected", styleSheet="color: #6B7280; font-size: 13px; font-weight: 600;"))
        proc = QTextEdit()
        proc.setReadOnly(True)
        proc.setText(processed if processed else "(No correction)")
        proc.setFixedHeight(120)
        proc.setStyleSheet("""
            background: #ECFDF5; 
            border: 1px solid #10B981; 
            border-left: 4px solid #10B981;
            border-radius: 8px; 
            padding: 8px;
        """)
        layout.addWidget(proc)
        
        layout.addStretch()

# =============================================================================
# HOTKEY CAPTURE DIALOG
# =============================================================================
class HotkeyCaptureDialog(QDialog):
    """Dialog to capture a new hotkey binding"""
    
    hotkey_captured = Signal(str)  # Emits the key string
    
    def __init__(self, parent=None, current_key: str = ""):
        super().__init__(parent)
        self.setWindowTitle("Set Hotkey")
        self.setFixedSize(360, 180)
        self.setWindowFlags(self.windowFlags() & ~Qt.WindowContextHelpButtonHint)
        self.setStyleSheet(f"""
            QDialog {{
                background: {COLOR_BG_SURFACE};
                border-radius: 12px;
            }}
        """)
        
        self._captured_key = ""
        self._listener = None
        
        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 24, 24, 24)
        layout.setSpacing(16)
        
        # Instruction
        inst = QLabel("Press any key or key combination...")
        inst.setStyleSheet(f"font-size: 14px; color: {COLOR_TEXT_PRIMARY}; font-weight: 500;")
        inst.setAlignment(Qt.AlignCenter)
        layout.addWidget(inst)
        
        # Display captured key
        self.key_display = QLabel("Waiting...")
        self.key_display.setStyleSheet(f"""
            font-size: 20px; 
            font-weight: bold; 
            color: {COLOR_NEON_CYAN};
            padding: 16px;
            background: {COLOR_BG_BASE};
            border: 2px solid rgba(0, 245, 255, 0.3);
            border-radius: 8px;
        """)
        self.key_display.setAlignment(Qt.AlignCenter)
        self.key_display.setMinimumHeight(60)
        layout.addWidget(self.key_display)
        
        # Buttons
        btn_row = QHBoxLayout()
        btn_row.addStretch()
        
        cancel_btn = QPushButton("Cancel")
        cancel_btn.setObjectName("ActionButton")
        cancel_btn.clicked.connect(self.reject)
        btn_row.addWidget(cancel_btn)
        
        self.confirm_btn = QPushButton("Confirm")
        self.confirm_btn.setObjectName("PrimaryButton")
        self.confirm_btn.setEnabled(False)
        self.confirm_btn.clicked.connect(self._confirm)
        btn_row.addWidget(self.confirm_btn)
        
        layout.addLayout(btn_row)
        
        # Start key capture
        self._start_capture()
    
    def _start_capture(self):
        """Start listening for key presses"""
        def on_press(key):
            try:
                # Format key name
                if hasattr(key, 'name'):
                    key_name = key.name
                    key_str = f"keyboard.Key.{key_name}"
                    display = key_name.replace('_', ' ').title()
                elif hasattr(key, 'char') and key.char:
                    key_str = f"'{key.char}'"
                    display = key.char.upper()
                else:
                    key_str = str(key)
                    display = str(key)
                
                self._captured_key = key_str
                self.key_display.setText(display)
                self.confirm_btn.setEnabled(True)
            except Exception:
                pass
        
        self._listener = keyboard.Listener(on_press=on_press)
        self._listener.start()
    
    def _confirm(self):
        if self._captured_key:
            self.hotkey_captured.emit(self._captured_key)
            self.accept()
    
    def closeEvent(self, event):
        if self._listener:
            self._listener.stop()
        super().closeEvent(event)
    
    def reject(self):
        if self._listener:
            self._listener.stop()
        super().reject()


# =============================================================================
# MAIN WINDOW (Dashboard)
# =============================================================================
class MainWindow(QMainWindow):
    """主窗口 - 侧边栏布局"""
    
    def __init__(self, controller):
        super().__init__()
        self.controller = controller
        self.setWindowTitle(APP_NAME)
        self.resize(1000, 700)
        
        if os.path.exists(ICON_PATH):
            self.setWindowIcon(QIcon(ICON_PATH))
        
        # Central widget
        central = QWidget()
        central.setObjectName("ContentArea")
        self.setCentralWidget(central)
        
        main_layout = QHBoxLayout(central)
        main_layout.setContentsMargins(0, 0, 0, 0)
        main_layout.setSpacing(0)
        
        # Sidebar
        self.sidebar = QWidget()
        self.sidebar.setObjectName("Sidebar")
        self.sidebar.setFixedWidth(220)
        sb_layout = QVBoxLayout(self.sidebar)
        sb_layout.setContentsMargins(12, 24, 12, 24)
        sb_layout.setSpacing(8)
        
        # Branding with neon glow
        branding = QLabel("⚡ OmniDictate Pro")
        branding.setStyleSheet(f"""
            font-size: 16px; font-weight: bold; color: {COLOR_NEON_CYAN}; 
            padding-left: 8px; margin-bottom: 24px;
        """)
        sb_layout.addWidget(branding)
        
        # Nav buttons
        self.nav_btns = []
        self._add_nav(sb_layout, "Home", "Home", 0)
        self._add_nav(sb_layout, "Dictionary", "Dictionary", 1)
        self._add_nav(sb_layout, "Settings", "Settings", 2)
        sb_layout.addStretch()
        self._add_nav(sb_layout, "About", "About", 3)
        
        main_layout.addWidget(self.sidebar)
        
        # Content stack
        self.stack = QStackedWidget()
        main_layout.addWidget(self.stack)
        
        self._init_pages()
        self._refresh_stats()
        self._load_history_items()
    
    def _add_nav(self, layout: QVBoxLayout, text: str, icon: str, idx: int):
        btn = QPushButton(f"  {text}")
        btn.setObjectName("NavButton")
        btn.setCheckable(True)
        if idx == 0:
            btn.setChecked(True)
        btn.clicked.connect(lambda: self._switch_page(idx, btn))
        
        # Draw icon pixmap
        pix = QPixmap(24, 24)
        pix.fill(Qt.transparent)
        p = QPainter(pix)
        p.setRenderHint(QPainter.Antialiasing)
        draw_icon(p, QRect(0, 0, 24, 24), icon, False)
        p.end()
        btn.setIcon(QIcon(pix))
        btn.setIconSize(QSize(20, 20))
        
        layout.addWidget(btn)
        self.nav_btns.append(btn)
    
    def _switch_page(self, idx: int, btn: QPushButton):
        self.stack.setCurrentIndex(idx)
        for b in self.nav_btns:
            b.setChecked(b == btn)
    
    def _init_pages(self):
        # === Page 1: Home ===
        home = QWidget()
        layout = QVBoxLayout(home)
        layout.setContentsMargins(40, 32, 40, 32)
        layout.setSpacing(20)
        
        # Stats card
        stats_card = QFrame()
        stats_card.setObjectName("Card")
        stats_card.setFixedHeight(100)
        stats_layout = QHBoxLayout(stats_card)
        stats_layout.setContentsMargins(24, 0, 24, 0)
        
        # Mode toggle row
        mode_row = QHBoxLayout()
        
        mode_text = QVBoxLayout()
        mode_label = QLabel("Smart Voice Mode")
        mode_label.setStyleSheet("font-weight: bold; font-size: 15px;")
        mode_sub = QLabel("Hold hotkey to record")
        mode_sub.setStyleSheet(f"color: {COLOR_TEXT_SECONDARY}; font-size: 12px;")
        mode_text.addWidget(mode_label)
        mode_text.addWidget(mode_sub)
        
        mode_row.addLayout(mode_text)
        mode_row.addStretch()
        
        self.mode_switch = ToggleSwitch(checked=True)
        mode_row.addWidget(self.mode_switch)
        
        stats_layout.addLayout(mode_row, 1)
        
        # Dynamic stats with custom painted icons
        self.stat_time = self._add_stat_widget(stats_layout, "clock", "0", "min", COLOR_NEON_CYAN)
        self.stat_chars = self._add_stat_widget(stats_layout, "document", "0", "chars", COLOR_NEON_PURPLE)
        self.stat_speed = self._add_stat_widget(stats_layout, "bolt", "0", "c/m", COLOR_NEON_YELLOW)
        
        layout.addWidget(stats_card)
        
        # History header
        h_header = QHBoxLayout()
        h_label = QLabel("History (Today)")
        h_label.setObjectName("SectionTitle")
        clear_btn = QPushButton("Clear All")
        clear_btn.setObjectName("ActionButton")
        clear_btn.clicked.connect(self._clear_history)
        h_header.addWidget(h_label)
        h_header.addStretch()
        h_header.addWidget(clear_btn)
        layout.addLayout(h_header)
        
        # History scroll area
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        scroll_content = QWidget()
        self.history_layout = QVBoxLayout(scroll_content)
        self.history_layout.setAlignment(Qt.AlignTop)
        self.history_layout.setSpacing(10)
        scroll.setWidget(scroll_content)
        layout.addWidget(scroll)
        
        self.stack.addWidget(home)
        
        # === Page 2: Dictionary (Placeholder) ===
        dict_page = QWidget()
        dl = QVBoxLayout(dict_page)
        dl.setContentsMargins(40, 32, 40, 32)
        dl.addWidget(QLabel("Dictionary", objectName="PageTitle"))
        dl.addWidget(QLabel("Add custom terms to improve recognition accuracy.", objectName="SubText"))
        dl.addStretch()
        self.stack.addWidget(dict_page)
        
        # === Page 3: Settings ===
        settings_page = QWidget()
        sl = QVBoxLayout(settings_page)
        sl.setContentsMargins(40, 32, 40, 32)
        sl.addWidget(QLabel("Settings", objectName="PageTitle"))
        
        # --- Speech Recognition Section ---
        sl.addWidget(QLabel("Speech Recognition", styleSheet=f"font-weight: bold; font-size: 14px; color: {COLOR_NEON_CYAN}; margin-top: 16px;"))
        sl.addWidget(QLabel("Select the model for voice-to-text conversion", objectName="SubText"))
        sl.addSpacing(8)
        
        # ASR Model dropdown (values must match core_logic.py model_size)
        asr_row = QHBoxLayout()
        asr_row.addWidget(QLabel("ASR Model", styleSheet="font-weight: 500;"))
        asr_row.addStretch()
        self.cb_asr = QComboBox()
        self.cb_asr.addItems(["large-v3", "large-v3-turbo"])
        self.cb_asr.setCurrentText(self.controller.config.get("model", "large-v3-turbo"))
        self.cb_asr.currentTextChanged.connect(self._on_asr_changed)
        self.cb_asr.setFixedWidth(180)
        asr_row.addWidget(self.cb_asr)
        sl.addLayout(asr_row)
        sl.addSpacing(12)
        
        # Hotkey binding
        hotkey_row = QHBoxLayout()
        hotkey_row.addWidget(QLabel("Push-to-Talk Key", styleSheet="font-weight: 500;"))
        hotkey_row.addStretch()
        
        # Display current hotkey
        current_key = self.controller.config.get("ptt_key", "keyboard.Key.shift_r")
        display_key = current_key.replace("keyboard.Key.", "").replace("_", " ").title()
        self.hotkey_btn = QPushButton(display_key)
        self.hotkey_btn.setFixedWidth(140)
        self.hotkey_btn.setStyleSheet(f"""
            QPushButton {{
                background: {COLOR_BG_BASE};
                border: 1px solid rgba(0, 245, 255, 0.3);
                border-radius: 6px;
                padding: 8px 16px;
                color: {COLOR_NEON_CYAN};
                font-weight: 600;
                font-size: 13px;
            }}
            QPushButton:hover {{
                border: 1px solid rgba(0, 245, 255, 0.6);
                background: rgba(0, 245, 255, 0.05);
            }}
        """)
        self.hotkey_btn.clicked.connect(self._open_hotkey_dialog)
        hotkey_row.addWidget(self.hotkey_btn)
        sl.addLayout(hotkey_row)
        sl.addSpacing(20)
        
        # --- AI Correction Section ---
        sl.addWidget(QLabel("AI Correction", styleSheet=f"font-weight: bold; font-size: 14px; color: {COLOR_NEON_PURPLE}; margin-top: 16px;"))
        
        # AI toggle
        r1 = QHBoxLayout()
        r1.addWidget(QLabel("Enable AI Post-Processing", styleSheet="font-weight: 500;"))
        r1.addStretch()
        self.sw_ai = ToggleSwitch(checked=True)
        r1.addWidget(self.sw_ai)
        sl.addLayout(r1)
        sl.addWidget(QLabel("Automatically correct and format text after recognition", objectName="SubText"))
        sl.addSpacing(12)
        
        # LLM Model dropdown (values are ollama model names)
        llm_row = QHBoxLayout()
        llm_row.addWidget(QLabel("LLM Model", styleSheet="font-weight: 500;"))
        llm_row.addStretch()
        self.cb_llm = QComboBox()
        self.cb_llm.addItems(["qwen3:8b", "qwen3:4b", "llama3.2:latest", "gemma2:9b"])
        self.cb_llm.setCurrentText(self.controller.config.get("ollama_model", "qwen3:8b"))
        self.cb_llm.currentTextChanged.connect(self._on_llm_changed)
        self.cb_llm.setFixedWidth(180)
        llm_row.addWidget(self.cb_llm)
        sl.addLayout(llm_row)
        sl.addSpacing(20)
        
        # System Prompt
        sl.addWidget(QLabel("System Prompt", styleSheet="font-weight: bold;"))
        pe = QTextEdit()
        pe.setPlainText("# Role: ASR_Corrector\n你只负责修正语音文本的错字和格式。\n\n# Rules\n1. Output = Input + Correction\n2. [微特] -> Vite, [瑞爱] -> React")
        pe.setStyleSheet(f"""
            font-family: 'Cascadia Code', 'Consolas', monospace; 
            font-size: 13px;
            background: {COLOR_BG_SURFACE}; 
            color: {COLOR_TEXT_PRIMARY};
            border: 1px solid rgba(0, 245, 255, 0.2);
            border-radius: 8px;
            padding: 12px;
        """)
        pe.setFixedHeight(150)
        sl.addWidget(pe)
        
        sl.addStretch()
        self.stack.addWidget(settings_page)
        
        # === Page 4: About (Placeholder) ===
        about_page = QWidget()
        al = QVBoxLayout(about_page)
        al.setContentsMargins(40, 32, 40, 32)
        al.addWidget(QLabel("About", objectName="PageTitle"))
        al.addWidget(QLabel(f"OmniDictate\nVersion {VERSION}\n\nOffline AI Voice Transcription", objectName="SubText"))
        al.addStretch()
        self.stack.addWidget(about_page)
    
    def _add_stat_widget(self, layout: QHBoxLayout, icon_type: str, value: str, unit: str, color: str = COLOR_TEXT_PRIMARY):
        box = QVBoxLayout()
        icon_widget = StatIconWidget(icon_type)
        val_lbl = QLabel(f"{value} {unit}")
        val_lbl.setStyleSheet(f"font-weight: bold; font-size: 15px; color: {color};")
        box.addWidget(icon_widget, alignment=Qt.AlignCenter)
        box.addWidget(val_lbl, alignment=Qt.AlignCenter)
        layout.addLayout(box)
        layout.addSpacing(20)
        return val_lbl
    
    def _refresh_stats(self):
        stats = self.controller.stats
        self.stat_time.setText(f"{stats.today_minutes} min")
        self.stat_chars.setText(f"{stats.today_chars:,} chars")
        self.stat_speed.setText(f"{stats.chars_per_minute} c/m")
    
    def _load_history_items(self):
        for item in reversed(self.controller.history.get_today_items()):
            self._add_history_widget(item["raw"], item["processed"], item["timestamp"])
    
    def _add_history_widget(self, raw: str, proc: str, timestamp: str = None):
        if timestamp is None:
            timestamp = datetime.datetime.now().strftime("%I:%M %p")
        widget = HistoryItemWidget(raw, proc, timestamp)
        widget.clicked.connect(self._show_detail)
        self.history_layout.insertWidget(0, widget)
    
    @Slot(str, str)
    def _show_detail(self, raw: str, proc: str):
        dlg = DetailDialog(self, raw, proc)
        dlg.exec()
    
    def _clear_history(self):
        self.controller.history.clear()
        while self.history_layout.count():
            item = self.history_layout.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
    
    def add_transcription(self, raw: str, processed: str, duration: float = 0):
        """Called by controller when new transcription is ready"""
        self.controller.history.add(raw, processed, duration)
        self.controller.stats.add_transcription(processed if processed else raw, duration)
        self._add_history_widget(raw, processed)
        self._refresh_stats()
    
    @Slot(str)
    def _on_asr_changed(self, model: str):
        """Handle ASR model selection change"""
        self.controller.config["model"] = model
        logger.info(f"ASR model changed to: {model}")
        # Note: Model reload requires app restart for now
    
    @Slot(str)
    def _on_llm_changed(self, model: str):
        """Handle LLM model selection change"""
        self.controller.config["ollama_model"] = model
        # Also update the worker if running
        if hasattr(self.controller, 'worker') and self.controller.worker.ollama_processor:
            self.controller.worker.ollama_model = model
            self.controller.worker.ollama_processor.model = model
        logger.info(f"LLM model changed to: {model}")
    
    def _open_hotkey_dialog(self):
        """Open dialog to capture new hotkey"""
        dlg = HotkeyCaptureDialog(self, self.controller.config.get("ptt_key", ""))
        dlg.hotkey_captured.connect(self._on_hotkey_changed)
        dlg.exec()
    
    @Slot(str)
    def _on_hotkey_changed(self, key_str: str):
        """Handle hotkey change - update config and restart listener"""
        self.controller.config["ptt_key"] = key_str
        
        # Update button display
        display_key = key_str.replace("keyboard.Key.", "").replace("_", " ").title()
        if key_str.startswith("'"):
            display_key = key_str.strip("'").upper()
        self.hotkey_btn.setText(display_key)
        
        # Restart hotkey listener with new key
        if hasattr(self.controller, 'listener'):
            self.controller.listener.stop()
        self.controller._start_hotkey()
        
        logger.info(f"Hotkey changed to: {key_str}")

# =============================================================================
# HUD WINDOW (Modern Minimal Floating Panel)
# =============================================================================
class HUDWindow(QWidget):
    """Modern minimal voice HUD"""
    
    def __init__(self):
        super().__init__()
        self.setObjectName("HUDWindow")
        self.setWindowFlags(Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setFixedSize(380, 56)
        
        # Animation states
        self._is_recording = False
        self._dot_scale = 1.0
        self._dot_direction = 1
        self._animation_timer = QTimer(self)
        self._animation_timer.timeout.connect(self._animate)
        
        # Layout
        layout = QHBoxLayout(self)
        layout.setContentsMargins(20, 0, 20, 0)
        layout.setSpacing(14)
        
        # Recording indicator (custom painted, no label needed)
        self._indicator_widget = QWidget()
        self._indicator_widget.setFixedSize(12, 56)
        layout.addWidget(self._indicator_widget)
        
        # Status label
        self.lbl = QLabel("Ready")
        self.lbl.setStyleSheet(f"""
            font-size: 14px; 
            font-weight: 500; 
            color: {COLOR_TEXT_PRIMARY};
            font-family: 'Inter', 'Segoe UI', sans-serif;
        """)
        layout.addWidget(self.lbl)
        
        layout.addStretch()
        
        # Minimal waveform (smaller)
        self.waveform = WaveformWidget(self, bar_count=16)
        self.waveform.setFixedSize(100, 24)
        layout.addWidget(self.waveform)
        
        self._move_to_bottom()
        self.hide()
    
    def _animate(self):
        """Smooth breathing animation for recording dot"""
        self._dot_scale += 0.08 * self._dot_direction
        if self._dot_scale >= 1.3:
            self._dot_direction = -1
        elif self._dot_scale <= 0.8:
            self._dot_direction = 1
        self.update()
    
    def paintEvent(self, event):
        """Modern glass panel with subtle shadow"""
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        
        rect = self.rect().adjusted(6, 6, -6, -6)
        
        # Soft shadow
        shadow = QColor(0, 0, 0, 40)
        for i in range(3, 0, -1):
            shadow.setAlpha(15 * i)
            p.setBrush(QBrush(shadow))
            p.setPen(Qt.NoPen)
            p.drawRoundedRect(rect.adjusted(-i, -i+2, i, i+2), 16, 16)
        
        # Glass background (dark, subtle)
        glass = QColor(20, 20, 28, 245)
        p.setBrush(QBrush(glass))
        p.setPen(Qt.NoPen)
        p.drawRoundedRect(rect, 14, 14)
        
        # Subtle top highlight
        highlight = QLinearGradient(rect.topLeft(), rect.bottomLeft())
        highlight.setColorAt(0, QColor(255, 255, 255, 12))
        highlight.setColorAt(0.5, QColor(255, 255, 255, 0))
        p.setBrush(QBrush(highlight))
        p.drawRoundedRect(rect, 14, 14)
        
        # Thin border
        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(QColor(255, 255, 255, 20), 1))
        p.drawRoundedRect(rect, 14, 14)
        
        # Recording indicator dot
        dot_x = 26
        dot_y = rect.center().y()
        
        if self._is_recording:
            # Animated red recording dot
            dot_color = QColor("#FF4D4D")
            glow = QColor("#FF4D4D")
            glow.setAlpha(int(60 * self._dot_scale))
            p.setBrush(QBrush(glow))
            p.setPen(Qt.NoPen)
            p.drawEllipse(QPoint(dot_x, dot_y), int(8 * self._dot_scale), int(8 * self._dot_scale))
            
            p.setBrush(QBrush(dot_color))
            p.drawEllipse(QPoint(dot_x, dot_y), 5, 5)
        else:
            # Subtle gray dot when idle/processing
            p.setBrush(QBrush(QColor(100, 100, 120)))
            p.setPen(Qt.NoPen)
            p.drawEllipse(QPoint(dot_x, dot_y), 4, 4)
    
    def _move_to_bottom(self):
        screen = QApplication.primaryScreen().geometry()
        self.move((screen.width() - self.width()) // 2, screen.height() - 90)
    
    def set_active(self, active: bool):
        if active:
            self._is_recording = True
            self._move_to_bottom()
            self._animation_timer.start(40)
            self.show()
            self.lbl.setText("Listening...")
            self.lbl.setStyleSheet(f"""
                font-size: 14px; font-weight: 600; color: #FFFFFF;
                font-family: 'Inter', 'Segoe UI', sans-serif;
            """)
        else:
            self._is_recording = False
            self._animation_timer.stop()
            self._dot_scale = 1.0
            self.update()
            self.lbl.setText("Processing...")
            self.lbl.setStyleSheet(f"""
                font-size: 14px; font-weight: 500; color: {COLOR_TEXT_SECONDARY};
                font-family: 'Inter', 'Segoe UI', sans-serif;
            """)
            QTimer.singleShot(1200, self.hide)
    
    def update_text(self, text: str):
        """Update with transcribed text (smart truncation)"""
        metrics = QFontMetrics(self.lbl.font())
        elided = metrics.elidedText(text, Qt.ElideMiddle, 180)
        self.lbl.setText(elided)
    
    def update_amplitude(self, amplitude: float):
        self.waveform.update_level(amplitude)

# =============================================================================
# APPLICATION CONTROLLER
# =============================================================================
class OmniDictateApp(QApplication):
    """主应用控制器"""
    ptt = Signal(bool)
    amplitude = Signal(float)
    
    def __init__(self, argv):
        super().__init__(argv)
        logger.info(f"Starting OmniDictate {VERSION}")
        
        # Persistent data
        self.stats = TranscriptionStats()
        self.history = TranscriptionHistory()
        
        # Config
        self.config = {
            "model": "large-v3-turbo",
            "ptt_key": "keyboard.Key.shift_r",
            "ollama_enabled": True,
            "ollama_model": "qwen3:8b"
        }
        
        # Windows
        self.main_win = MainWindow(self)
        self.hud = HUDWindow()
        
        # Recording state
        self._recording_start = None
        self._current_raw = ""
        
        # Worker thread
        self.worker_thread = QThread()
        self.worker = DictationWorker(
            gui_wid=int(self.main_win.winId()),
            model_size=self.config["model"],
            language=None,
            vad_enabled=False,
            char_delay=0.02,
            ollama_enabled=True,
            ollama_model="qwen3:8b"
        )
        self.worker.moveToThread(self.worker_thread)
        
        # Connections
        self.worker.raw_transcription_ready.connect(self._on_raw)
        self.worker.transcription_ready.connect(self._on_processed)
        if hasattr(self.worker, 'amplitude_update'):
            self.worker.amplitude_update.connect(self.hud.update_amplitude)
        self.ptt.connect(self.worker.set_ptt_state)
        self.ptt.connect(self.hud.set_active)
        
        self.worker_thread.started.connect(self.worker.start_processing)
        self.worker_thread.start()
        
        # Hotkey
        self._start_hotkey()
        
        # UI
        self.main_win.show()
        
        # System tray
        self._setup_tray()
        
        logger.info("Application initialized successfully")
    
    @Slot(str)
    def _on_raw(self, text: str):
        self._current_raw = text
        self.hud.update_text(text)
    
    @Slot(str)
    def _on_processed(self, text: str):
        duration = 0
        if self._recording_start:
            duration = time.time() - self._recording_start
            self._recording_start = None
        
        raw = self._current_raw if self._current_raw else text
        self.main_win.add_transcription(raw, text, duration)
        self.hud.update_text(text)
        self._current_raw = ""
    
    def _start_hotkey(self):
        key_str = self.config["ptt_key"]
        
        def on_press(key):
            try:
                key_id = f"keyboard.Key.{key.name}" if hasattr(key, 'name') else str(key)
                if key_id == key_str or str(key) == key_str:
                    self._recording_start = time.time()
                    self.ptt.emit(True)
            except Exception as e:
                logger.warning(f"Hotkey press error: {e}")
        
        def on_release(key):
            try:
                key_id = f"keyboard.Key.{key.name}" if hasattr(key, 'name') else str(key)
                if key_id == key_str or str(key) == key_str:
                    self.ptt.emit(False)
            except Exception as e:
                logger.warning(f"Hotkey release error: {e}")
        
        self.listener = keyboard.Listener(on_press=on_press, on_release=on_release)
        self.listener.start()
        logger.info(f"Hotkey listener started: {key_str}")
    
    def _setup_tray(self):
        self.tray = QSystemTrayIcon(QIcon(ICON_PATH) if os.path.exists(ICON_PATH) else QIcon(), self)
        menu = QMenu()
        menu.addAction("Show", self.main_win.show)
        menu.addSeparator()
        menu.addAction("Quit", self._quit)
        self.tray.setContextMenu(menu)
        self.tray.activated.connect(lambda r: self.main_win.show() if r == QSystemTrayIcon.DoubleClick else None)
        self.tray.show()
    
    def _quit(self):
        logger.info("Application shutting down...")
        if hasattr(self, 'listener'):
            self.listener.stop()
        self.worker.stop_processing()
        self.worker_thread.quit()
        self.worker_thread.wait(3000)
        self.quit()

# =============================================================================
# ENTRY POINT
# =============================================================================
if __name__ == "__main__":
    # Set AppUserModelID BEFORE creating QApplication for proper taskbar grouping
    try:
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("OmniDictate.Pro.8.0")
    except Exception:
        pass
    
    app = OmniDictateApp(sys.argv)
    
    # Set application-wide icon (fixes Windows taskbar icon)
    if os.path.exists(ICON_PATH):
        app.setWindowIcon(QIcon(ICON_PATH))
        logger.info(f"Application icon set: {ICON_PATH}")
    
    # Load theme
    if os.path.exists(THEME_PATH):
        with open(THEME_PATH, 'r', encoding='utf-8') as f:
            app.setStyleSheet(f.read())
        logger.info(f"Loaded theme: {THEME_PATH}")
    
    sys.exit(app.exec())
