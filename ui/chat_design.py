"""Shared visual components for Chat / Events; no service logic."""
from PySide6.QtCore import Qt, QSize, QRectF
from PySide6.QtGui import QPixmap, QPainter, QPen, QColor, QIcon, QPainterPath


def icon(kind, color):
    pix = QPixmap(32, 32)
    pix.fill(Qt.transparent)
    p = QPainter(pix)
    p.setRenderHint(QPainter.Antialiasing)
    p.scale(2, 2)
    p.setPen(QPen(QColor(color), 1.4, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
    path = QPainterPath()
    if kind == 'refresh':
        p.drawArc(QRectF(3, 3, 10, 10), 45*16, -290*16)
        path.moveTo(2, 2); path.lineTo(2, 7); path.lineTo(7, 7)
    elif kind == 'float':
        p.drawRoundedRect(1, 2, 14, 12, 2, 2)
        p.drawLine(1, 5, 15, 5)
        p.drawRoundedRect(7, 7, 6, 5, 1, 1)
    elif kind == 'send':
        path.moveTo(1, 2); path.lineTo(15, 8); path.lineTo(1, 14); path.lineTo(4, 8); path.closeSubpath()
        path.moveTo(4, 8); path.lineTo(15, 8)
    elif kind == 'trash':
        p.drawLine(2, 4, 14, 4); p.drawLine(6, 2, 10, 2)
        p.drawRoundedRect(4, 4, 8, 10, 1, 1)
        p.drawLine(7, 6, 7, 12); p.drawLine(9, 6, 9, 12)
    p.drawPath(path)
    p.end()
    pix.setDevicePixelRatio(2)
    return QIcon(pix)


def button_style(button, c, kind, primary=False):
    button.setIcon(icon(kind, 'white' if primary else c['accent_hover']))
    button.setIconSize(QSize(16, 16))
    button.setMinimumHeight(36)
    button.setCursor(Qt.PointingHandCursor)
    bg = c['accent'] if primary else c['surface']
    fg = 'white' if primary else c['text']
    hover = c['accent_hover'] if primary else c['background']
    button.setStyleSheet(f"""
        QPushButton {{ background: {bg}; color: {fg}; border: 1px solid {c['accent']}; border-radius: 7px; padding: 6px 10px; }}
        QPushButton:hover:!disabled, QPushButton:focus:!disabled {{ background: {hover}; border-color: {c['accent_hover']}; }}
        QPushButton:pressed {{ background: {c['accent']}; color: white; }}
        QPushButton:disabled {{ background: {c['background']}; color: {c['border']}; border-color: {c['border']}; }}
    """)


def filter_style(widget, c):
    widget.setMinimumHeight(36)
    widget.setStyleSheet(f"""
        QComboBox {{ background: {c['background']}; color: {c['text']}; border: 1px solid {c['border']}; border-radius: 7px; padding: 6px 9px; }}
        QComboBox:hover, QComboBox:focus {{ border-color: {c['accent_hover']}; }}
        QComboBox QAbstractItemView {{ background: {c['surface']}; color: {c['text']}; selection-background-color: {c['accent']}; selection-color: white; }}
    """)


def scroll_style(c):
    return f"""
        QScrollBar:vertical {{ background: {c['background']}; width: 10px; margin: 0; border: none; }}
        QScrollBar:horizontal {{ background: {c['background']}; height: 10px; margin: 0; border: none; }}
        QScrollBar::handle {{ background: {c['border']}; border-radius: 4px; min-height: 28px; min-width: 28px; }}
        QScrollBar::handle:hover {{ background: {c['accent_hover']}; }}
        QScrollBar::add-line, QScrollBar::sub-line {{ width: 0; height: 0; border: none; }}
        QScrollBar::add-page, QScrollBar::sub-page {{ background: transparent; }}
    """
