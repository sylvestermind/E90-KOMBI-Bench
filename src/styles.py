"""
BMW Obsidian Studio Theme & Design System.

Original BMW-inspired dark diagnostic palette:
- Deep Obsidian / Carbon surfaces (#07090D, #0E131B, #141B26)
- Crisp hairline borders (#1E2A3A, #2B3B52)
- BMW Sapphire Blue (#1C69D4), Electric Cyan (#00A8FF), Amber (#FF9500), Red (#FF3B30), Emerald (#2ECC71)
- M-tricolor accent bar (#0066B1 / #1D2D5E / #E22718)
"""

BMW_PALETTE = {
    "bg_root": "#07090D",
    "bg_panel": "#0D121A",
    "bg_card": "#131A25",
    "bg_card_hover": "#192231",
    "bg_input": "#0A0E14",
    "border": "#1F2B3D",
    "border_bright": "#2D4059",
    "text_primary": "#F2F6FC",
    "text_secondary": "#94A5BD",
    "text_muted": "#5D708A",
    "bmw_blue": "#1C69D4",
    "bmw_cyan": "#00A8FF",
    "bmw_amber": "#FF9500",
    "bmw_red": "#FF3B30",
    "bmw_green": "#2ECC71",
    "bmw_m_blue": "#0066B1",
    "bmw_m_navy": "#1E2D5A",
    "bmw_m_red": "#E22718",
}

MAIN_STYLESHEET = """
QMainWindow, QDialog, QWidget {
    background-color: #07090D;
    color: #F2F6FC;
    font-family: "Segoe UI", "Inter", Arial, sans-serif;
    font-size: 13px;
}

QFrame#TopControlBar {
    background-color: #0B0F16;
    border-bottom: 1px solid #1F2B3D;
}

QFrame#SideNav {
    background-color: #0B0F16;
    border-right: 1px solid #1F2B3D;
}

QFrame#Card {
    background-color: #111722;
    border: 1px solid #1E2A3B;
    border-radius: 12px;
}

QFrame#HeroCard {
    background-color: qlineargradient(x1:0, y1:0, x2:1, y2:1,
        stop:0 #0E1522, stop:0.6 #121A28, stop:1 #0B1018);
    border: 1px solid #263850;
    border-radius: 14px;
}

QLabel#SectionTitle {
    color: #F2F6FC;
    font-size: 15px;
    font-weight: 700;
    letter-spacing: 0.6px;
}

QLabel#MutedLabel {
    color: #8EA1BC;
    font-size: 12px;
}

QLabel#BadgeOk {
    background-color: rgba(46, 204, 113, 0.16);
    color: #3FE082;
    border: 1px solid rgba(46, 204, 113, 0.45);
    border-radius: 10px;
    padding: 3px 10px;
    font-weight: 700;
    font-size: 11px;
}

QLabel#BadgeWarn {
    background-color: rgba(255, 149, 0, 0.16);
    color: #FFB340;
    border: 1px solid rgba(255, 149, 0, 0.45);
    border-radius: 10px;
    padding: 3px 10px;
    font-weight: 700;
    font-size: 11px;
}

QLabel#BadgeCrit {
    background-color: rgba(255, 59, 48, 0.18);
    color: #FF6961;
    border: 1px solid rgba(255, 59, 48, 0.5);
    border-radius: 10px;
    padding: 3px 10px;
    font-weight: 700;
    font-size: 11px;
}

QPushButton#NavBtn {
    text-align: left;
    padding: 12px 14px;
    margin: 2px 8px;
    border-radius: 9px;
    background-color: transparent;
    color: #9BB0C9;
    font-size: 13px;
    font-weight: 600;
    border: 1px solid transparent;
}
QPushButton#NavBtn:hover {
    background-color: #151E2B;
    color: #F2F6FC;
}
QPushButton#NavBtn:checked {
    background-color: qlineargradient(x1:0, y1:0, x2:1, y2:0,
        stop:0 rgba(28, 105, 212, 0.28), stop:1 rgba(0, 168, 255, 0.10));
    color: #FFFFFF;
    border: 1px solid #1C69D4;
    border-left: 4px solid #00A8FF;
}

QPushButton#ActionPrimary {
    background-color: #1C69D4;
    color: #FFFFFF;
    border: 1px solid #2E80F2;
    border-radius: 9px;
    padding: 9px 16px;
    font-weight: 700;
}
QPushButton#ActionPrimary:hover { background-color: #2577EA; }
QPushButton#ActionPrimary:pressed { background-color: #1553AA; }

QPushButton#ActionHero {
    background-color: qlineargradient(x1:0, y1:0, x2:1, y2:0,
        stop:0 #1C69D4, stop:1 #0095EB);
    color: #FFFFFF;
    border: 1px solid #4BB8FF;
    border-radius: 10px;
    padding: 12px 20px;
    font-size: 14px;
    font-weight: 800;
}
QPushButton#ActionHero:hover {
    background-color: qlineargradient(x1:0, y1:0, x2:1, y2:0,
        stop:0 #287AE8, stop:1 #1AB2FF);
}

QPushButton#ActionDanger {
    background-color: #3A1215;
    color: #FF7B74;
    border: 1px solid #CC2E26;
    border-radius: 9px;
    padding: 9px 15px;
    font-weight: 800;
}
QPushButton#ActionDanger:hover { background-color: #56181D; color: #FFFFFF; }
QPushButton#ActionDanger:checked { background-color: #D92B22; color: #FFFFFF; border-color: #FF6B63; }

QPushButton#ActionAmber {
    background-color: #2E200B;
    color: #FFB340;
    border: 1px solid #B86B00;
    border-radius: 9px;
    padding: 9px 15px;
    font-weight: 700;
}
QPushButton#ActionAmber:hover { background-color: #46300E; color: #FFD085; }
QPushButton#ActionAmber:checked { background-color: #D97E00; color: #07090D; border-color: #FFC066; }

QPushButton#ActionGreen {
    background-color: #0D291A;
    color: #54E892;
    border: 1px solid #1E8A4C;
    border-radius: 9px;
    padding: 9px 15px;
    font-weight: 700;
}
QPushButton#ActionGreen:hover { background-color: #143D26; }
QPushButton#ActionGreen:checked { background-color: #1FA858; color: #07090D; border-color: #6AF0A2; }

QPushButton#BigTile {
    background-color: #141C28;
    color: #DCE7F5;
    border: 1px solid #263549;
    border-radius: 12px;
    padding: 12px 14px;
    min-height: 58px;
    font-size: 13px;
    font-weight: 700;
    text-align: center;
}
QPushButton#BigTile:hover {
    background-color: #1B2738;
    border-color: #3A5577;
}
QPushButton#BigTile[accent="blue"]:checked {
    background-color: rgba(28, 105, 212, 0.35);
    border: 2px solid #00A8FF;
    color: #FFFFFF;
}
QPushButton#BigTile[accent="amber"]:checked {
    background-color: rgba(255, 149, 0, 0.28);
    border: 2px solid #FF9500;
    color: #FFE1B0;
}
QPushButton#BigTile[accent="green"]:checked {
    background-color: rgba(46, 204, 113, 0.26);
    border: 2px solid #2ECC71;
    color: #D8FFE8;
}
QPushButton#BigTile[accent="red"]:checked {
    background-color: rgba(255, 59, 48, 0.30);
    border: 2px solid #FF3B30;
    color: #FFDAD8;
}

QPushButton#SmallPill {
    background-color: #161F2D;
    color: #C7D6EA;
    border: 1px solid #28384E;
    border-radius: 8px;
    padding: 6px 12px;
    font-weight: 600;
}
QPushButton#SmallPill:hover {
    background-color: #1F2C3F;
    border-color: #1C69D4;
    color: #FFFFFF;
}
QPushButton#SmallPill:checked {
    background-color: #1C69D4;
    border-color: #00A8FF;
    color: #FFFFFF;
}

QLineEdit, QComboBox, QSpinBox, QDoubleSpinBox, QDateEdit, QTimeEdit, QPlainTextEdit, QTextEdit {
    background-color: #0A0E14;
    color: #F2F6FC;
    border: 1px solid #253347;
    border-radius: 8px;
    padding: 6px 10px;
    selection-background-color: #1C69D4;
}
QLineEdit:focus, QComboBox:focus, QSpinBox:focus, QPlainTextEdit:focus {
    border: 1px solid #00A8FF;
}

QSlider::groove:horizontal {
    border: 1px solid #1E2C3E;
    height: 8px;
    background: #0A0E14;
    border-radius: 4px;
}
QSlider::sub-page:horizontal {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #1C69D4, stop:1 #00A8FF);
    border-radius: 4px;
}
QSlider::handle:horizontal {
    background: #F2F6FC;
    border: 2px solid #00A8FF;
    width: 18px;
    margin: -6px 0;
    border-radius: 9px;
}

QTableWidget, QTableView {
    background-color: #0A0E15;
    alternate-background-color: #0F151F;
    gridline-color: #1B2534;
    border: 1px solid #1F2B3D;
    border-radius: 8px;
    selection-background-color: rgba(28, 105, 212, 0.35);
    selection-color: #FFFFFF;
}
QHeaderView::section {
    background-color: #121A26;
    color: #9EB3CE;
    padding: 7px 10px;
    border: none;
    border-bottom: 1px solid #25354B;
    border-right: 1px solid #192332;
    font-weight: 700;
    font-size: 12px;
}

QTabWidget::pane {
    border: 1px solid #1F2B3D;
    border-radius: 10px;
    background-color: #0D121A;
}
QTabBar::tab {
    background-color: #111722;
    color: #8EA1BC;
    padding: 8px 16px;
    margin-right: 4px;
    border-top-left-radius: 8px;
    border-top-right-radius: 8px;
    border: 1px solid #1F2B3D;
    font-weight: 600;
}
QTabBar::tab:selected {
    background-color: #182334;
    color: #FFFFFF;
    border-bottom: 2px solid #00A8FF;
}

QScrollBar:vertical {
    background: #090C11;
    width: 10px;
    border-radius: 5px;
}
QScrollBar::handle:vertical {
    background: #233145;
    min-height: 28px;
    border-radius: 5px;
}
QScrollBar::handle:vertical:hover { background: #334A69; }
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0; }
"""
