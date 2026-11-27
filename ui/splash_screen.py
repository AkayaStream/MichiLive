"""Lightweight, static startup splash using the official MichiLive logo."""
from pathlib import Path

from PySide6.QtCore import Qt, QRectF, QPointF
from PySide6.QtGui import QColor, QFont, QLinearGradient, QPainter, QPainterPath, QPixmap, QPen
from PySide6.QtWidgets import QSplashScreen


def create_splash(base_dir: Path, version: str) -> QSplashScreen:
    width, height = 560, 260
    pixmap = QPixmap(width, height)
    pixmap.fill(Qt.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.Antialiasing)
    painter.setRenderHint(QPainter.SmoothPixmapTransform)

    background = QPainterPath()
    background.addRoundedRect(QRectF(1, 1, width - 2, height - 2), 14, 14)
    gradient = QLinearGradient(QPointF(0, 0), QPointF(width, height))
    gradient.setColorAt(0, QColor('#211923'))
    gradient.setColorAt(0.55, QColor('#15131A'))
    gradient.setColorAt(1, QColor('#120F15'))
    painter.fillPath(background, gradient)
    painter.setPen(QPen(QColor('#64313F'), 1))
    painter.drawPath(background)

    # Accent strip, clipped inside the rounded rectangle.
    painter.save()
    painter.setClipPath(background)
    painter.fillRect(1, height - 5, width - 2, 4, QColor('#D82342'))
    painter.restore()

    logo_path = base_dir / 'assets' / 'michilive_logo.png'
    logo = QPixmap(str(logo_path))
    if not logo.isNull():
        logo = logo.scaled(224, 224, Qt.KeepAspectRatio, Qt.SmoothTransformation)
        painter.drawPixmap(18 + (224 - logo.width()) // 2,
                           (height - logo.height()) // 2, logo)

    painter.setPen(QColor('#FFFFFF'))
    title_font = QFont('Oxanium', 28)
    title_font.setWeight(QFont.DemiBold)
    painter.setFont(title_font)
    painter.drawText(QRectF(245, 67, 290, 48), Qt.AlignLeft | Qt.AlignVCenter, 'MichiLive')

    painter.setPen(QColor('#D9C5D0'))
    subtitle_font = QFont('Inter', 10)
    painter.setFont(subtitle_font)
    painter.drawText(QRectF(247, 116, 290, 25), Qt.AlignLeft | Qt.AlignVCenter,
                     'Your streaming companion')

    painter.setPen(QColor('#F09BAA'))
    version_font = QFont('Oxanium', 10)
    version_font.setWeight(QFont.DemiBold)
    painter.setFont(version_font)
    painter.drawText(QRectF(247, 152, 290, 25), Qt.AlignLeft | Qt.AlignVCenter,
                     f'VERSION {version}')

    painter.setPen(QColor('#B8A7B3'))
    painter.setFont(QFont('Inter', 9))
    painter.drawText(QRectF(247, 204, 290, 24), Qt.AlignLeft | Qt.AlignVCenter,
                     'Initialisation de MichiLive…')
    painter.end()

    splash = QSplashScreen(pixmap, Qt.WindowStaysOnTopHint)
    splash.setWindowFlag(Qt.FramelessWindowHint, True)
    return splash
