#!/usr/bin/env python3
"""
PISHO STUDIO — UI THEMES (Light & Dark)
Estilos limpos e consistentes inspirados em editores profissionais de documentos.
"""

LIGHT_QSS = """
QMainWindow, QDialog, QWidget {
    background-color: #F4F5F7;
    color: #1E242B;
    font-family: "Segoe UI", Arial, sans-serif;
    font-size: 10pt;
}
QLabel, QCheckBox, QRadioButton {
    background-color: transparent;
    color: #1E242B;
}
QMenuBar {
    background-color: #FFFFFF;
    color: #1E242B;
    border-bottom: 1px solid #DDE1E6;
    padding: 2px 6px;
}
QMenuBar::item {
    background-color: transparent;
    color: #1E242B;
    padding: 5px 10px;
    border-radius: 4px;
}
QMenuBar::item:selected {
    background-color: #E8F0FE;
    color: #173F73;
}
QMenu {
    background-color: #FFFFFF;
    color: #1E242B;
    border: 1px solid #D0D7DE;
    padding: 4px;
}
QMenu::item {
    color: #1E242B;
    padding: 6px 24px 6px 12px;
    border-radius: 4px;
}
QMenu::item:selected {
    background-color: #E8F0FE;
    color: #173F73;
}
QToolBar {
    background-color: #FFFFFF;
    border-bottom: 1px solid #DDE1E6;
    spacing: 4px;
    padding: 4px 8px;
}
QToolButton, QPushButton {
    background-color: #F8F9FA;
    border: 1px solid #D0D7DE;
    border-radius: 5px;
    padding: 5px 10px;
    color: #1E242B;
}
QToolButton:hover, QPushButton:hover {
    background-color: #E8F0FE;
    border-color: #9BB8E8;
}
QToolButton:checked, QPushButton:checked {
    background-color: #173F73;
    color: #FFFFFF;
    border-color: #173F73;
}
QPushButton#primaryBtn {
    background-color: #173F73;
    color: #FFFFFF;
    border: 1px solid #173F73;
    font-weight: 600;
}
QPushButton#primaryBtn:hover {
    background-color: #1F5194;
}
QComboBox, QSpinBox, QDoubleSpinBox, QLineEdit {
    background-color: #FFFFFF;
    border: 1px solid #CFD5DC;
    border-radius: 4px;
    padding: 4px 6px;
    color: #1E242B;
}
QPlainTextEdit#documentEditor {
    background-color: #FFFFFF;
    color: #1E242B;
    border: 1px solid #DDE1E6;
    border-radius: 6px;
    padding: 18px 22px;
    selection-background-color: #CFE2FF;
    selection-color: #0D294D;
}
QScrollArea#previewScroll {
    background-color: #E5E8EC;
    border: 1px solid #DDE1E6;
    border-radius: 6px;
}
QStatusBar {
    background-color: #FFFFFF;
    border-top: 1px solid #DDE1E6;
    color: #4A5568;
}
QStatusBar QLabel {
    color: #374151;
}
QSplitter::handle {
    background-color: #DDE1E6;
    width: 4px;
}
QSplitter::handle:hover {
    background-color: #173F73;
}
QGroupBox {
    font-weight: 600;
    border: 1px solid #DDE1E6;
    border-radius: 6px;
    margin-top: 10px;
    padding-top: 10px;
}
QGroupBox::title {
    subcontrol-origin: margin;
    left: 10px;
    padding: 0 4px;
}
"""

DARK_QSS = """
QMainWindow, QDialog, QWidget {
    background-color: #1B1F24;
    color: #E6EDF3;
    font-family: "Segoe UI", Arial, sans-serif;
    font-size: 10pt;
}
QLabel, QCheckBox, QRadioButton {
    background-color: transparent;
    color: #E6EDF3;
}
QMenuBar {
    background-color: #22272E;
    border-bottom: 1px solid #373E47;
    padding: 2px 6px;
    color: #E6EDF3;
}
QMenuBar::item {
    background-color: transparent;
    color: #E6EDF3;
    padding: 5px 10px;
    border-radius: 4px;
}
QMenuBar::item:selected {
    background-color: #2D394B;
}
QMenu {
    background-color: #22272E;
    border: 1px solid #373E47;
    color: #E6EDF3;
    padding: 4px;
}
QMenu::item:selected {
    background-color: #2D394B;
}
QToolBar {
    background-color: #22272E;
    border-bottom: 1px solid #373E47;
    spacing: 4px;
    padding: 4px 8px;
}
QToolButton, QPushButton {
    background-color: #2D333B;
    border: 1px solid #444C56;
    border-radius: 5px;
    padding: 5px 10px;
    color: #E6EDF3;
}
QToolButton:hover, QPushButton:hover {
    background-color: #374151;
    border-color: #6B8EC2;
}
QToolButton:checked, QPushButton:checked {
    background-color: #2B6CB0;
    color: #FFFFFF;
    border-color: #2B6CB0;
}
QPushButton#primaryBtn {
    background-color: #2B6CB0;
    color: #FFFFFF;
    border: 1px solid #2B6CB0;
    font-weight: 600;
}
QComboBox, QSpinBox, QDoubleSpinBox, QLineEdit {
    background-color: #22272E;
    border: 1px solid #444C56;
    border-radius: 4px;
    padding: 4px 6px;
    color: #E6EDF3;
}
QPlainTextEdit#documentEditor {
    background-color: #22272E;
    color: #E6EDF3;
    border: 1px solid #373E47;
    border-radius: 6px;
    padding: 18px 22px;
    selection-background-color: #2B6CB0;
    selection-color: #FFFFFF;
}
QScrollArea#previewScroll {
    background-color: #14181C;
    border: 1px solid #373E47;
    border-radius: 6px;
}
QStatusBar {
    background-color: #22272E;
    border-top: 1px solid #373E47;
    color: #ADBAC7;
}
QSplitter::handle {
    background-color: #373E47;
    width: 4px;
}
QSplitter::handle:hover {
    background-color: #539BF5;
}
QGroupBox {
    font-weight: 600;
    border: 1px solid #373E47;
    border-radius: 6px;
    margin-top: 10px;
    padding-top: 10px;
}
QGroupBox::title {
    subcontrol-origin: margin;
    left: 10px;
    padding: 0 4px;
}
"""


def get_stylesheet(theme: str) -> str:
    return DARK_QSS if theme == "dark" else LIGHT_QSS
