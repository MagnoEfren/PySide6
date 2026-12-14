"""Tema visual de FiledPy: paleta, tamaños, fuentes, escala y QSS."""
from __future__ import annotations

from pathlib import Path

from PySide6.QtGui import QColor, QFont, QFontDatabase

ASSETS = Path(__file__).resolve().parent / "assets"
FONT_FAMILY = "Poppins"

# Escala global (1.0 = diseño a 1280x720)
_SCALE = 1.0


class Palette:
    BG = "#EFEEF7"
    SURFACE = "#FFFFFF"
    SURFACE_2 = "#F7F6FC"
    BORDER = "#E8E6F2"
    PRIMARY = "#5B4CE6"
    PRIMARY_HOVER = "#4B3DD4"
    PRIMARY_SOFT = "#ECEAFE"
    PRIMARY_LIGHT = "#8F85F2"
    DARK = "#1E1C2B"
    DARK_2 = "#2A2839"
    DARK_3 = "#353347"
    DETAIL_A = "#5F53E3"
    DETAIL_B = "#8C83EF"
    TEXT = "#17162A"
    TEXT_2 = "#55546A"
    MUTED = "#9897AC"
    ON_DARK = "#FFFFFF"
    ON_DARK_MUTED = "#A9A7BE"
    SUCCESS = "#22A55B"
    WARNING = "#E8930C"
    DANGER = "#E5484D"
    INFO = "#3B82F6"
    ORANGE = "#F2711C"
    GRAY = "#8B8A9C"
    AVATARS = ["#7C6CF2", "#F2994A", "#2BB673", "#3B82F6", "#E5484D", "#C058D8", "#14A3B8"]


def qcolor(hex_value: str, alpha: float = 1.0) -> QColor:
    """Crea un QColor con transparencia (Qt no admite #RRGGBBAA)."""
    c = QColor(hex_value)
    c.setAlphaF(alpha)
    return c


def scale() -> float:
    return _SCALE


def scale_for(w: int, h: int) -> float:
    # Escalón hacia abajo para garantizar que todo entre
    raw = min(w / 1280, h / 720)
    return max(0.75, min(1.35, int(raw / 0.05 + 1e-6) * 0.05))


def sp(v: float) -> int:
    return max(1, round(v * _SCALE)) if v > 0 else 0


def spf(v: float) -> float:
    return v * _SCALE


class Size:
    TOPBAR_H = 56
    RADIUS = 18
    RADIUS_SM = 12
    GAP = 14
    PAD = 18
    BTN_H = 38
    INPUT_H = 36
    STAT_H = 132
    ROW_H = 58

    @classmethod
    def refresh(cls):
        cls.TOPBAR_H = sp(56)
        cls.RADIUS = sp(18)
        cls.RADIUS_SM = sp(12)
        cls.GAP = sp(14)
        cls.PAD = sp(18)
        cls.BTN_H = sp(38)
        cls.INPUT_H = sp(36)
        cls.STAT_H = sp(132)
        cls.ROW_H = sp(58)


class Anim:
    FAST = 140
    NORMAL = 220
    SLOW = 380
    PAGE = 260


def set_scale(value: float):
    global _SCALE
    _SCALE = value
    Size.refresh()


def load_fonts():
    for path in sorted((ASSETS / "fonts").glob("*.ttf")):
        QFontDatabase.addApplicationFont(str(path))


def font(px: float, weight: str = "regular") -> QFont:
    return font_px(px * _SCALE, weight)


def font_px(px: float, weight: str = "regular") -> QFont:
    f = QFont(FONT_FAMILY)
    # Tamaño en puntos (px * 0.75 a 96 dpi): con setPixelSize el estilo de Windows avisa
    # «QFont::setPointSize: Point size <= 0 (-1)»
    f.setPointSizeF(max(5.0, px * 0.75))
    weights = {
        "regular": QFont.Weight.Normal,
        "medium": QFont.Weight.Medium,
        "semibold": QFont.Weight.DemiBold,
        "bold": QFont.Weight.Bold,
    }
    f.setWeight(weights.get(weight, QFont.Weight.Normal))
    return f


def _arrow_path() -> str:
    """Genera (una vez) la flecha de los combos como PNG temporal."""
    import tempfile
    from components.icons import icon_pixmap
    folder = Path(tempfile.gettempdir()) / "filedpy_ui"
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / "chevron_down.png"
    if not path.exists():
        pm = icon_pixmap("chevron_down", 24, Palette.TEXT_2, 2.2)
        pm.setDevicePixelRatio(1.0)
        pm.save(str(path))
    return path.as_posix()


def apply(app):
    """Aplica estilo Fusion, fuente base y hoja de estilos según la escala actual."""
    app.setStyle("Fusion")
    app.setFont(font(13))
    app.setStyleSheet(stylesheet())


def stylesheet() -> str:
    P = Palette
    return f"""
    QWidget {{ color: {P.TEXT}; }}
    QMainWindow, QDialog {{ background: {P.BG}; }}
    QToolTip {{ background: {P.DARK}; color: white; border: none; padding: {sp(5)}px {sp(8)}px;
               border-radius: {sp(6)}px; font-size: {spf(12) * 0.75:.1f}pt; }}
    QLabel {{ background: transparent; }}
    QLineEdit, QComboBox, QDateEdit, QTimeEdit, QSpinBox, QDoubleSpinBox, QDateTimeEdit {{
        background: {P.SURFACE}; border: 1px solid {P.BORDER}; border-radius: {sp(10)}px;
        padding: 0 {sp(10)}px; min-height: {sp(34)}px; selection-background-color: {P.PRIMARY};
    }}
    QTextEdit, QPlainTextEdit {{
        background: {P.SURFACE}; border: 1px solid {P.BORDER}; border-radius: {sp(10)}px;
        padding: {sp(6)}px; selection-background-color: {P.PRIMARY};
    }}
    QLineEdit:focus, QComboBox:focus, QDateEdit:focus, QTimeEdit:focus, QSpinBox:focus,
    QDoubleSpinBox:focus, QTextEdit:focus, QPlainTextEdit:focus {{ border: 1px solid {P.PRIMARY}; }}
    QLineEdit[invalid="true"], QComboBox[invalid="true"], QTextEdit[invalid="true"],
    QPlainTextEdit[invalid="true"] {{ border: 1px solid {P.DANGER}; background: #FFF6F6; }}
    QLineEdit:disabled, QComboBox:disabled {{ background: {P.SURFACE_2}; color: {P.MUTED}; }}
    QComboBox::drop-down, QDateEdit::drop-down {{ border: none; width: {sp(24)}px; }}
    QComboBox::down-arrow, QDateEdit::down-arrow {{ image: url({_arrow_path()}); width: {sp(12)}px; height: {sp(12)}px;
        margin-right: {sp(8)}px; }}
    QComboBox QAbstractItemView {{ background: white; border: 1px solid {P.BORDER}; border-radius: {sp(8)}px;
        selection-background-color: {P.PRIMARY_SOFT}; selection-color: {P.TEXT}; outline: none; padding: {sp(4)}px; }}
    QSpinBox::up-button, QSpinBox::down-button, QDoubleSpinBox::up-button, QDoubleSpinBox::down-button,
    QTimeEdit::up-button, QTimeEdit::down-button {{ width: 0; border: none; }}
    QCheckBox {{ spacing: {sp(8)}px; background: transparent; }}
    QCheckBox::indicator {{ width: {sp(16)}px; height: {sp(16)}px; border-radius: {sp(5)}px;
        border: 1px solid {P.MUTED}; background: white; }}
    QCheckBox::indicator:checked {{ background: {P.PRIMARY}; border: 1px solid {P.PRIMARY}; }}
    QScrollArea {{ background: transparent; border: none; }}
    QScrollBar:vertical {{ background: transparent; width: {sp(8)}px; margin: 2px; }}
    QScrollBar::handle:vertical {{ background: rgba(120,115,160,0.35); border-radius: {sp(3)}px; min-height: {sp(24)}px; }}
    QScrollBar:horizontal {{ background: transparent; height: {sp(8)}px; margin: 2px; }}
    QScrollBar::handle:horizontal {{ background: rgba(120,115,160,0.35); border-radius: {sp(3)}px; min-width: {sp(24)}px; }}
    QScrollBar::add-line, QScrollBar::sub-line {{ width: 0; height: 0; }}
    QScrollBar::add-page, QScrollBar::sub-page {{ background: transparent; }}
    QMenu {{ background: white; border: 1px solid {P.BORDER}; border-radius: {sp(10)}px; padding: {sp(6)}px; }}
    QMenu::item {{ padding: {sp(7)}px {sp(18)}px; border-radius: {sp(6)}px; }}
    QMenu::item:selected {{ background: {P.PRIMARY_SOFT}; color: {P.PRIMARY}; }}
    QMenu::item:disabled {{ color: {P.MUTED}; }}
    QMenu::separator {{ height: 1px; background: {P.BORDER}; margin: {sp(4)}px {sp(6)}px; }}
    QTableWidget {{ background: white; border: 1px solid {P.BORDER}; border-radius: {sp(10)}px;
        gridline-color: {P.BORDER}; selection-background-color: {P.PRIMARY_SOFT}; selection-color: {P.TEXT}; }}
    QHeaderView::section {{ background: {P.SURFACE_2}; color: {P.TEXT_2}; border: none;
        border-bottom: 1px solid {P.BORDER}; padding: {sp(6)}px; font-weight: 600; }}
    QTabWidget::pane {{ border: none; }}
    QTabBar::tab {{ background: transparent; color: {P.TEXT_2}; padding: {sp(8)}px {sp(16)}px;
        border-radius: {sp(10)}px; margin-right: {sp(4)}px; }}
    QTabBar::tab:selected {{ background: {P.PRIMARY}; color: white; }}
    QListWidget {{ background: white; border: 1px solid {P.BORDER}; border-radius: {sp(10)}px; outline: none; padding: {sp(4)}px; }}
    QListWidget::item {{ padding: {sp(6)}px; border-radius: {sp(6)}px; }}
    QListWidget::item:selected {{ background: {P.PRIMARY_SOFT}; color: {P.TEXT}; }}
    QCalendarWidget QWidget {{ alternate-background-color: {P.SURFACE_2}; }}
    QCalendarWidget QToolButton {{ color: {P.TEXT}; background: transparent; padding: {sp(4)}px; }}
    QCalendarWidget QAbstractItemView:enabled {{ selection-background-color: {P.PRIMARY}; selection-color: white; }}
    QMessageBox QLabel {{ min-width: {sp(280)}px; }}
    """
