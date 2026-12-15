from system_readings import MAC

"""Visual components for the desktop workspace."""
from PySide6.QtCore import QPointF, QRectF, QSize, Qt
from PySide6.QtGui import (
    QColor,
    QFont,
    QIcon,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
)
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import QStyle, QStyledItemDelegate, QStyleOptionViewItem, QWidget

paths = {
    "overview": "M3 3h7v8H3z M14 3h7v5h-7z M3 15h7v6H3z M14 12h7v9h-7z",
    "history": "M3 5v5h5 M3 10a9 9 0 1 1 1 7 M12 7v5l3 2",
    "tickets": "M3 5h18v5a2 2 0 0 0 0 4v5H3v-5a2 2 0 0 0 0-4Z M15 5v2m0 4v2m0 4v2",
    "guide": "M12 6Q8 3 2 5v14q6-2 10 1 4-3 10-1V5q-6-2-10 1v14",
    "repair": "M15 3a6 6 0 0 0-6 8L3 17q-2 2 0 4t4 0l6-6a6 6 0 0 0 8-7l-4 4-5-5 4-4Z",
    "moon": "M20 15A9 9 0 0 1 9 3a9 9 0 1 0 11 12Z",
    "play": "M7 4l13 8-13 8Z",
    "monitor": "M3 4h18v13H3z M12 17v3m-4 0h8",
    "plus": "M12 4v16M4 12h16",
    "scan": "M8 3H3v5m13-5h5v5M3 16v5h5m13-5v5h-5M2 12h20",
    "download": "M12 3v12m-5-5 5 5 5-5M4 16v5h16v-5",
    "cpu": "M5 5h14v14H5z M9 9h6v6H9z M9 2v3m6-3v3M9 19v3m6-3v3M2 9h3m-3 6h3m14-6h3m-3 6h3",
    "ram": "M2 5h20v12H2z M6 9v4m4-4v4m4-4v4m4-4v4 M5 17v3m4-3v3m6-3v3m4-3v3",
    "disk": "M2 13l4-9h12l4 9v6H2zM2 13h20m-5 3h1m-5 0h1",
}


def graphic(svg, w, h):
    pm = QPixmap(w * 2, h * 2)
    pm.fill(Qt.transparent)
    qp = QPainter(pm)
    QSvgRenderer(svg.encode()).render(qp)
    qp.end()
    pm.setDevicePixelRatio(2)
    return pm


def glyph(name, color="#c7dce6", size=20):
    return graphic(
        f'<svg viewBox="0 0 24 24"><path d="{paths[name]}" stroke="{color}" stroke-width="1.7" stroke-linejoin="round" stroke-linecap="round" fill="none"/></svg>',
        size,
        size,
    )


def decorate(btn, name, color="#c7dce6"):
    btn.setIcon(QIcon(glyph(name, color)))
    btn.setIconSize(QSize(18, 18))
    return btn


def beacon():
    return graphic(
        """<svg viewBox="0 0 48 48"><rect width="48" height="48" rx="13" fill="#83e4cb"/>
    <g stroke="#0b2a3c" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round" fill="none">
    <path d="M7 34q4-4 9 0t9 0t9 0 7 0M19 31l2-12h7l2 12M18 18h13m-10-1v-5l3.5-3 3.5 3v5M9 13l6 2m18 0 6-2"/>
    <path d="M22 24h6" /></g></svg>""",
        43,
        43,
    )


def shoreline():
    return graphic(
        """<svg viewBox="0 0 188 89"><g fill="none" stroke="#56849b" stroke-width="1.15">
    <path d="M0 71l34-6 13-9 32-4 10-5 24 3 18 9 30 4 27 7M62 54l4-28h13l4 24M63 26h19v-3H63zm5-3v-8h9v8M65 15l7-6 8 6zM72 9V5M66 33h14m-15 7h16M96 49V37l10-6 11 6v13M93 38l13-9 14 9M8 74h77m25 0h65m-159 6h22m10 0h77m12 0h32m-133 6h29m27 0h62"/>
    <path d="M19 49a19 19 0 0 1 38 0M0 49h59m65 0h64M140 25q5-2 9 2 4-5 10-4M153 38q3-2 6 1 3-4 7-3" stroke="#83c6c6"/>
    </g></svg>""",
        174,
        82,
    )


def theme(light):
    bg, card, ink, dim, line, accent, sel, hover = (
        ("#f4f7f9", "#ffffff", "#122f42", "#516a7b", "#d6e0e7", "#076758", "#d9f3ec", "#edf5f5")
        if light
        else (
            "#0c1824",
            "#142638",
            "#edf7fa",
            "#aec4d5",
            "#2b4257",
            "#83e4cb",
            "#204940",
            "#20374b",
        )
    )
    primary = "#076858" if light else "#83e4cb"
    on = "#ffffff" if light else "#092c28"
    return f"""
    QWidget {{color:{ink};font:14px 'DejaVu Sans';background:{bg};}}
    QLabel,QCheckBox {{background:transparent;}}
    QFrame#panel {{background:{card};border:1px solid {line};border-radius:10px;}}
    QFrame#rail {{background:#102c40;border:0;}}
    QFrame#rail QLabel {{color:#f5fafb;background:transparent;}}
    QFrame#rail QLabel#muted {{color:#a5c1d1;font-size:13px;}}
    QFrame#rail QLabel#brand {{font:normal 27px 'Georgia';}}
    QFrame#rail QLabel#wordmark {{font:600 11px 'DejaVu Sans';color:#91e3cf;letter-spacing:1px;}}
    QLabel#title {{font:normal 32px 'Georgia';}}
    QLabel#number {{font:normal 27px 'Coastal Metrics';}}
    QLabel#sub {{font:normal 16px 'Coastal Metrics';}}
    QLabel#scanid {{font:normal 15px 'Coastal Metrics';}}
    QLabel#dim {{color:{dim};font-size:13px;}}
    QLabel#tag {{color:{accent};font-weight:600;}}
    QLabel#mode {{background:{sel};color:{accent};border-radius:5px;padding:5px 10px;font:600 13px 'DejaVu Sans';}}
    QPushButton {{font-weight:600;padding:8px 12px;background:{card};border:1px solid {line};border-radius:6px;}}
    QPushButton:hover {{color:{accent};background:{hover};}}
    QPushButton#nav {{background:transparent;border:1px solid transparent;padding:11px 6px;font-size:13px;color:#c8dce8;text-align:left;}}
    QPushButton#nav:hover {{background:#193e56;color:white;}}
    QPushButton#nav:checked {{background:#215366;color:#a2f5df;border-color:#35697a;}}
    QPushButton#primary {{background:{primary};color:{on};border:1px solid {primary};}}
    QPushButton#primary:hover {{background:#095647;color:white;}}
    QPushButton#filter {{background:transparent;border-color:transparent;padding:6px 9px;color:{dim};}}
    QPushButton#filter:checked,QPushButton#filter:hover {{background:{sel};color:{accent};}}
    QPushButton:disabled,QPushButton#primary:disabled {{background:{bg};color:{dim};border-color:{line};}}
    QPushButton:focus,QPushButton#nav:focus,QPushButton#filter:focus,QLineEdit:focus,QPlainTextEdit:focus,QComboBox:focus {{border:1px solid #36a99e;}}
    QHeaderView::section {{background:{card};color:{dim};font:600 13px 'DejaVu Sans';padding:9px;border:0;border-bottom:1px solid {line};}}
    QTabWidget::pane {{border:1px solid {line};border-radius:8px;background:{bg};}}
    QTabBar::tab {{background:{bg};color:{dim};border-radius:5px;padding:8px 16px;margin:0 3px 6px 0;font-weight:600;}}
    QTabBar::tab:selected {{color:{accent};background:{sel};}}
    QTabBar::tab:hover {{background:{hover};}}
    QTableWidget,QLineEdit,QComboBox,QTextEdit,QPlainTextEdit,QListWidget {{border:1px solid {line};background:{card};padding:7px;border-radius:8px;selection-color:{accent};selection-background-color:{sel};}}
    QTableWidget {{padding:3px;gridline-color:{line};}}
    QTableWidget::item {{border-bottom:1px solid {line};}}
    QTableWidget::item:hover,QListWidget::item:hover {{background:{hover};}}
    QListWidget::item {{padding:10px;}}
    QTableWidget::item:selected,QListWidget::item:selected {{color:{ink};background:{sel};}}
    QScrollBar:vertical {{background:{card};width:10px;}}
    QScrollBar::handle:vertical {{background:{line};border-radius:4px;min-height:30px;}}
    QScrollBar::add-line:vertical,QScrollBar::sub-line:vertical {{height:0;}}
    QCheckBox::indicator {{width:14px;height:14px;border:1px solid {dim};border-radius:4px;background:{card};}}
    QCheckBox::indicator:checked {{background:{accent};border:2px solid {accent};}}
    QComboBox::down-arrow {{image:none;}}
    QComboBox::drop-down {{border:none;width:26px;}}
    QToolTip {{background:{card};color:{ink};border:1px solid {line};padding:6px;}}
    """


class Badge(QStyledItemDelegate):
    def paint(self, p, option, index):
        txt = str(index.data()).strip()
        opt = QStyleOptionViewItem(option)
        self.initStyleOption(opt, index)
        opt.text = ""
        p.save()
        opt.widget.style().drawControl(QStyle.CE_ItemViewItem, opt, p, opt.widget)
        colors = {
            "Review": ("#fff0d9", "#8d440b"),
            "OK": ("#d9f4e9", "#05664e"),
            "Unknown": ("#ebe9ff", "#513f91"),
            "Resolved": ("#d9f4e9", "#05664e"),
            "Investigating": ("#e1edfe", "#174d91"),
            "Awaiting verification": ("#fff0d9", "#8d440b"),
        }
        bg, fg = colors.get(txt, ("#e6eef4", "#385469"))
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(bg))
        font = QFont("Helvetica Neue" if MAC else "DejaVu Sans")
        font.setPixelSize(13)
        font.setWeight(QFont.DemiBold)
        p.setFont(font)
        width = min(option.rect.width() - 8, p.fontMetrics().horizontalAdvance(txt) + 21)
        rect = QRectF(option.rect.left() + 6, option.rect.center().y() - 11, width, 23)
        p.drawRoundedRect(rect, 6, 6)
        p.setPen(QColor(fg))
        p.drawText(rect, Qt.AlignCenter, txt)
        p.restore()

    def sizeHint(self, option, index):
        size = super().sizeHint(option, index)
        return QSize(size.width() + 24, 39)


class Trace(QWidget):
    def __init__(self, color):
        super().__init__()
        self.color = color
        self.points = []
        self.setMinimumHeight(40)
        self.setMaximumHeight(66)

    def push(self, v):
        self.points = (self.points + [v])[-60:]
        self.update()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        w, h = self.width() - 5, self.height() - 7
        p.setPen(QPen(QColor(114, 148, 169, 46), 1))
        for i in range(3):
            p.drawLine(QPointF(0, 3 + i * h / 2), QPointF(w, 3 + i * h / 2))
        color = QColor(self.color)
        grad = QLinearGradient(0, 0, 0, h + 4)
        color.setAlpha(90)
        grad.setColorAt(0, color)
        color.setAlpha(8)
        grad.setColorAt(1, color)
        segment = []
        for i, v in enumerate(self.points + [None]):
            if v is not None:
                segment.append(
                    QPointF(1 + w * (60 - len(self.points) + i) / 59, 3 + h * (1 - v / 100))
                )
                continue
            if not segment:
                continue
            curve = QPainterPath(segment[0])
            for xy in segment[1:]:
                curve.lineTo(xy)
            fill = QPainterPath(curve)
            fill.lineTo(segment[-1].x(), h + 4)
            fill.lineTo(segment[0].x(), h + 4)
            p.fillPath(fill, grad)
            p.setPen(QPen(QColor(self.color), 2))
            p.drawPath(curve)
            p.setBrush(QColor(self.color))
            p.drawEllipse(segment[-1], 2.3, 2.3)
            segment = []
        p.end()
