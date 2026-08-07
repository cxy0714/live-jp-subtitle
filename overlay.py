# -*- coding: utf-8 -*-
"""屏幕底部的置顶半透明字幕条。"""
from PySide6.QtCore import Qt, QPoint, QRectF
from PySide6.QtGui import (QColor, QFont, QFontMetrics, QPainter, QPainterPath,
                           QPen, QIcon, QPixmap)
from PySide6.QtWidgets import (QApplication, QMenu, QSystemTrayIcon, QVBoxLayout,
                               QWidget)

import config

FONT_JA = "Yu Gothic UI"
FONT_ZH = "Microsoft YaHei UI"


def _wrap(text, fm, max_w, max_lines=3):
    """CJK 没有空格，按字符宽度硬折行。"""
    lines, cur = [], ""
    for ch in text:
        if fm.horizontalAdvance(cur + ch) > max_w and cur:
            lines.append(cur)
            cur = ch
        else:
            cur += ch
    if cur:
        lines.append(cur)
    return lines[-max_lines:]


class Caption(QWidget):
    def __init__(self):
        super().__init__()
        self.ja = ""
        self.zh = ""
        self.live = ""          # 最新识别出的日文，可能比 ja/zh 这一对更新
        self.show_ja = config.SHOW_JA
        self.show_live = config.SHOW_LIVE_JA
        self.f_ja = QFont(FONT_JA, config.FONT_JA_PT)
        self.f_zh = QFont(FONT_ZH, config.FONT_ZH_PT, QFont.DemiBold)
        self.f_live = QFont(FONT_JA, max(9, config.FONT_JA_PT - 3))

    def set_text(self, ja=None, zh=None):
        if ja is not None:
            self.ja = ja
        if zh is not None:
            self.zh = zh
        self.update()

    def set_live(self, text):
        self.live = text
        self.update()

    def _draw(self, p, y, text, font, color, outline=3.0):
        """描边文字，压在视频画面上也看得清。"""
        p.setFont(font)
        fm = QFontMetrics(font)
        max_w = self.width() - 20
        for line in _wrap(text, fm, max_w):
            path = QPainterPath()
            x = (self.width() - fm.horizontalAdvance(line)) / 2
            path.addText(x, y + fm.ascent(), font, line)
            p.setPen(QPen(QColor(0, 0, 0, 220), outline, Qt.SolidLine,
                          Qt.RoundCap, Qt.RoundJoin))
            p.setBrush(Qt.NoBrush)
            p.drawPath(path)
            p.setPen(Qt.NoPen)
            p.setBrush(color)
            p.drawPath(path)
            y += fm.height()
        return y

    def paintEvent(self, _e):
        p = QPainter(self)
        p.setRenderHints(QPainter.Antialiasing | QPainter.TextAntialiasing)
        y = 0
        # 实时日文：比下面那一对更新，用暗色小字区分，表示"识别已经到这儿了"
        if self.show_live and self.live and self.live != self.ja:
            y = self._draw(p, y, self.live, self.f_live,
                           QColor(150, 155, 165), 2.0) + 3
        # 日文和中文成对显示，内容互相对应（整体滞后于 live）
        if self.show_ja and self.ja:
            y = self._draw(p, y, self.ja, self.f_ja, QColor(210, 214, 222), 2.4) + 4
        if self.zh:
            self._draw(p, y, self.zh, self.f_zh, QColor(255, 255, 255), 3.4)


class Overlay(QWidget):
    def __init__(self, on_quit=None):
        super().__init__()
        self.on_quit = on_quit
        self.locked = False
        self._drag = None
        self.setWindowFlags(Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.cap = Caption()
        lay = QVBoxLayout(self)
        lay.setContentsMargins(14, 8, 14, 8)
        lay.addWidget(self.cap)
        self._place()
        self._build_menu()
        self._tray()

    def _place(self):
        g = QApplication.primaryScreen().availableGeometry()
        w = int(g.width() * config.WIDTH_RATIO)
        h = 185      # 三段：实时日文 / 日文 / 中文，各自可能折成多行
        self.setGeometry(g.x() + (g.width() - w) // 2,
                         g.y() + g.height() - h - config.BOTTOM_MARGIN, w, h)

    def paintEvent(self, _e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(0, 0, 0, config.BG_ALPHA))
        p.drawRoundedRect(QRectF(self.rect()), 12, 12)

    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton:
            self._drag = e.globalPosition().toPoint() - self.frameGeometry().topLeft()

    def mouseMoveEvent(self, e):
        if self._drag and e.buttons() & Qt.LeftButton:
            self.move(e.globalPosition().toPoint() - self._drag)

    def mouseReleaseEvent(self, _e):
        self._drag = None

    def contextMenuEvent(self, e):
        self._menu.exec(e.globalPos())

    def _build_menu(self):
        """只建一次。窗口右键和托盘右键共用，弹出前同步勾选状态。"""
        m = QMenu(self)
        self.act_ja = m.addAction("显示日文原文")
        self.act_ja.setCheckable(True)
        self.act_ja.triggered.connect(lambda _c=False: self._toggle_ja())
        self.act_live = m.addAction("显示实时日文（翻译滞后时用）")
        self.act_live.setCheckable(True)
        self.act_live.triggered.connect(lambda _c=False: self._toggle_live())
        self.act_lock = m.addAction("锁定位置（鼠标穿透）")
        self.act_lock.setCheckable(True)
        self.act_lock.triggered.connect(lambda c: self.set_lock(c))
        m.addSeparator()
        m.addAction("中文字号 +2").triggered.connect(lambda _c=False: self._zoom(2))
        m.addAction("中文字号 -2").triggered.connect(lambda _c=False: self._zoom(-2))
        m.addAction("回到底部居中").triggered.connect(lambda _c=False: self._place())
        m.addSeparator()
        m.addAction("退出").triggered.connect(lambda _c=False: self._quit())
        m.aboutToShow.connect(self._sync_menu)
        self._menu = m

    def _sync_menu(self):
        self.act_ja.setChecked(self.cap.show_ja)
        self.act_live.setChecked(self.cap.show_live)
        self.act_lock.setChecked(self.locked)

    def _toggle_ja(self):
        self.cap.show_ja = not self.cap.show_ja
        self.cap.update()

    def _toggle_live(self):
        self.cap.show_live = not self.cap.show_live
        self.cap.update()

    def _zoom(self, d):
        f = self.cap.f_zh
        f.setPointSize(max(10, f.pointSize() + d))
        self.cap.f_zh = f
        g = self.cap.f_ja
        g.setPointSize(max(8, g.pointSize() + (1 if d > 0 else -1)))
        self.cap.f_ja = g
        self.cap.update()

    def set_lock(self, on):
        """穿透后鼠标点不到窗口，所以解锁入口放在托盘图标。"""
        self.locked = bool(on)
        self.setWindowFlag(Qt.WindowTransparentForInput, self.locked)
        self.show()

    def _tray(self):
        pm = QPixmap(16, 16)
        pm.fill(QColor(30, 144, 255))
        self.tray = QSystemTrayIcon(QIcon(pm), self)
        self.tray.setToolTip("日语实时字幕")
        self.tray.setContextMenu(self._menu)
        self.tray.show()

    def _quit(self):
        if self.on_quit:
            self.on_quit()
        QApplication.quit()
