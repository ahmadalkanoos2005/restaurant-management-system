"""نظام إدارة مطعم - Fluent UI (PyQt6 + PyQt6-Fluent-Widgets + SQLite)."""
import sys

from PyQt6.QtCore import QVariantAnimation
from PyQt6.QtWidgets import QBoxLayout

import auth
import database as db
import services as sv
from ui.common import *
from ui.login import LoginDialog
from ui.dashboard import DashboardScreen
from ui.orders import OrdersScreen
from ui.kitchen import KitchenScreen
from ui.menu import MenuScreen
from ui.inventory import InventoryScreen
from ui.staff import StaffScreen
from ui.users import UsersScreen
from ui.invoices import InvoicesScreen
from ui.accounting import AccountingScreen
from ui.settings import SettingsScreen

# (المفتاح، العنوان، أيقونات بديلة، لون الأيقونة، الشاشة)
SCREENS = [
    ("dashboard", "الرئيسية", ("HOME",), "#f5c26b", DashboardScreen),
    ("orders", "الطلبات", ("SHOPPING_CART", "CART"), "#ff9f7a", OrdersScreen),
    ("kitchen", "المطبخ", ("CAFE", "FOOD"), "#f2d479", KitchenScreen),
    ("menu", "القائمة", ("BOOK_SHELF", "TAG"), "#f4a6b8", MenuScreen),
    ("inventory", "المخزون", ("ALBUM", "TAG", "FOLDER"), "#e8b4a0", InventoryScreen),
    ("staff", "الموظفون", ("PEOPLE",), "#ffc98b", StaffScreen),
    ("users", "المستخدمون", ("FINGERPRINT", "CERTIFICATE", "PEOPLE"), "#ff8fa3", UsersScreen),
    ("invoices", "الفواتير", ("DOCUMENT",), "#fbe3c3", InvoicesScreen),
    ("accounting", "المحاسبة", ("PIE_SINGLE", "CALENDAR"), "#ffd166", AccountingScreen),
    ("settings", "الإعدادات", ("SETTING",), "#e9d8d0", SettingsScreen),
]


def colored_icon(ico, color):
    """أيقونة Fluent بلون محدد (بتجرب أكتر من طريقة حسب إصدار المكتبة)."""
    c = QColor(color)
    for make in (lambda: ico.icon(Theme.DARK, c), lambda: ico.colored(c, c).icon(),
                 lambda: ico.icon(Theme.DARK)):
        try:
            return make()
        except Exception:
            continue
    return QIcon()


class MainWindow(QMainWindow):
    def __init__(self, show_alert=True):
        super().__init__()
        self.action = None          # "logout" أو None
        self.collapsed = False         # القائمة الجانبية مطوية؟
        self.setMinimumSize(980, 600)
        self.build_ui(0)
        if show_alert:
            QTimer.singleShot(700, self.stock_alert)

    def build_ui(self, index=0):
        """بيبني الواجهة كاملة جوا نفس النافذة (بنستدعيه كمان وقت تبديل اللغة أو الثيم)."""
        user = auth.current["user"]
        self.setWindowTitle(tr("نظام إدارة المطعم"))
        dark = is_dark()
        bg = "#202020" if dark else "#f3f3f3"
        self.setStyleSheet(f"QWidget#root{{background:{bg};}} QStackedWidget#pages{{background:{bg};}}")

        self.stack = QStackedWidget()
        self.stack.setObjectName("pages")
        self.screens, self.nav_buttons = [], []
        nav_host = QWidget()
        nav_lay = QVBoxLayout(nav_host)
        nav_lay.setContentsMargins(10, 0, 10, 0)
        nav_lay.setSpacing(3)
        for key, title, icons, color, cls in SCREENS:
            if key == "dashboard" or auth.can(key):
                screen = cls()
                self.stack.addWidget(screen)
                self.screens.append(screen)
                b = QPushButton(" " + tr(title))
                b.setObjectName("navBtn")
                b.setCheckable(True)
                b.setFixedHeight(42)
                b.setCursor(Qt.CursorShape.PointingHandCursor)
                b.setIcon(colored_icon(icon(*icons), color))
                b.setIconSize(QSize(20, 20))
                b.full = b.text()
                b.setToolTip(tr(title))
                index = len(self.screens) - 1
                b.clicked.connect(lambda _=False, i=index: self.open_screen(i))
                self.nav_buttons.append(b)
                nav_lay.addWidget(b)
        nav_lay.addStretch(1)

        brand = QLabel(sv.RESTAURANT_NAME)
        brand.setWordWrap(True)
        brand.setObjectName("brand")
        sub = QLabel(tr("نظام إدارة المطعم"))
        sub.setObjectName("brandSub")
        lead(brand)
        lead(sub)
        chip = QFrame()
        chip.setObjectName("userChip")
        cl = QVBoxLayout(chip)
        cl.setContentsMargins(14, 8, 14, 8)
        cl.setSpacing(0)
        who = QLabel(user["username"])
        who.setObjectName("userName")
        role = QLabel(tr(user["role"]))
        role.setObjectName("userRole")
        lead(who)
        lead(role)
        cl.addWidget(who)
        cl.addWidget(role)

        theme_btn = self._side_btn(tr("الوضع الفاتح" if dark else "الوضع الداكن"),
                                   icon("CONSTRACT", "BRIGHTNESS", "SETTING"), self.toggle_theme)
        lang_btn = self._side_btn("English" if language() == "ar" else "العربية",
                                  icon("LANGUAGE", "GLOBE", "FONT"), self.toggle_language)
        logout_btn = self._side_btn(tr("تسجيل الخروج"), icon("POWER_BUTTON", "CLOSE", "RETURN"),
                                    self.logout, "logout")
        controls = QBoxLayout(QBoxLayout.Direction.LeftToRight)
        controls.setSpacing(6)
        controls.addWidget(theme_btn, 1)
        controls.addWidget(lang_btn, 1)
        self.controls = controls
        self.fold_widgets = [brand, sub, chip]              # بتختفي لما القائمة تنطوي
        self.text_buttons = self.nav_buttons + [theme_btn, lang_btn, logout_btn]

        side = QFrame()
        side.setObjectName("side")
        self.side = side
        side.setFixedWidth(250)
        align = "left"   # بـ Qt هاد معناه بداية الاتجاه: يمين بالعربي ويسار بالإنجليزي
        side.setStyleSheet(f"""
            QFrame#side {{ background:qlineargradient(x1:0,y1:0,x2:0,y2:1,stop:0 #4a121c,stop:1 #2a0a10); }}
            QLabel#brand {{ color:white; font-size:22px; font-weight:800; background:transparent; }}
            QLabel#brandSub {{ color:rgba(255,255,255,150); font-size:12px; background:transparent; }}
            QFrame#userChip {{ background:rgba(255,255,255,22); border-radius:12px; }}
            QLabel#userName {{ color:white; font-weight:700; font-size:14px; background:transparent; }}
            QLabel#userRole {{ color:rgba(255,255,255,165); font-size:12px; background:transparent; }}
            QPushButton#navBtn {{ color:#f1dcd6; background:transparent; border:none; border-radius:10px;
                                  padding:0 14px; font-size:14px; text-align:{align}; }}
            QPushButton#navBtn:hover {{ background:rgba(255,255,255,24); }}
            QPushButton#navBtn:checked {{ background:#a62b42; color:white; font-weight:700; }}
            QPushButton#sideBtn, QPushButton#logout {{ color:#f5e6e1; background:rgba(255,255,255,26); border:none;
                                   border-radius:10px; padding:9px 8px; font-size:12px; }}
            QPushButton#sideBtn:hover, QPushButton#logout:hover {{ background:rgba(255,255,255,46); }}
            QPushButton#logout {{ color:#ffb4ae; background:rgba(214,69,65,56); }}
            QPushButton#logout:hover {{ background:rgba(214,69,65,96); }}
        """)
        sl = QVBoxLayout(side)
        sl.setContentsMargins(0, 20, 0, 14)
        sl.setSpacing(6)
        head = QVBoxLayout()
        head.setContentsMargins(20, 0, 20, 0)
        head.setSpacing(0)
        head.addWidget(brand)
        head.addWidget(sub)
        self.toggle_btn = QPushButton()
        self.toggle_btn.setFixedSize(40, 32)
        self.toggle_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.toggle_btn.setToolTip(tr("طي القائمة"))
        self.toggle_btn.setStyleSheet(
            "QPushButton{color:white;background:rgba(255,255,255,30);border:none;border-radius:10px;"
            "font-size:16px;font-weight:700;} QPushButton:hover{background:rgba(255,255,255,60);}")
        self.toggle_btn.clicked.connect(lambda _=False: self.toggle_sidebar())
        self.toggle_row = QHBoxLayout()
        self.toggle_row.addWidget(self.toggle_btn)
        self.toggle_row.addStretch(1)
        sl.addLayout(self.toggle_row)
        sl.addLayout(head)
        sl.addSpacing(14)
        chip_row = QHBoxLayout()
        chip_row.setContentsMargins(10, 0, 10, 0)
        chip_row.addWidget(chip)
        sl.addLayout(chip_row)
        sl.addSpacing(8)
        sl.addWidget(scroll_area(nav_host), 1)
        bottom = QVBoxLayout()
        bottom.setContentsMargins(10, 4, 10, 0)
        bottom.setSpacing(6)
        bottom.addLayout(controls)
        bottom.addWidget(logout_btn)
        sl.addLayout(bottom)

        root = QWidget()
        root.setObjectName("root")
        lay = QHBoxLayout(root)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)
        lay.addWidget(side)
        lay.addWidget(self.stack, 1)
        old = self.takeCentralWidget()
        self.setCentralWidget(root)
        if old is not None:
            old.deleteLater()
        self.apply_collapse(animate=False)
        self.open_screen(index)

    # ---------------- طي القائمة الجانبية ----------------
    EXPANDED_W, COLLAPSED_W = 250, 76

    def toggle_sidebar(self):
        self.collapsed = not self.collapsed
        self.apply_collapse(animate=True)

    def _set_folded(self, folded):
        """وضع الأيقونات فقط (مطوية) أو الوضع الكامل."""
        for w in self.fold_widgets:
            w.setVisible(not folded)
        for b in self.text_buttons:
            b.setText("" if folded else b.full)
        self.controls.setDirection(QBoxLayout.Direction.TopToBottom if folded
                                   else QBoxLayout.Direction.LeftToRight)
        m = 16 if folded else 14
        self.toggle_row.setContentsMargins(m, 0, m, 4)
        rtl = QApplication.layoutDirection() == Qt.LayoutDirection.RightToLeft
        out_arrow, in_arrow = ("»", "«") if rtl else ("«", "»")   # السهم بيشاور ناحية الحافة وهي مفتوحة
        self.toggle_btn.setText(in_arrow if folded else out_arrow)
        self.toggle_btn.setToolTip(tr("فتح القائمة") if folded else tr("طي القائمة"))

    def apply_collapse(self, animate=True):
        folded = self.collapsed
        target = self.COLLAPSED_W if folded else self.EXPANDED_W
        if not animate:
            self._set_folded(folded)
            self.side.setFixedWidth(target)
            return
        if folded:
            self._set_folded(True)          # بنخفي النصوص أول، وبعدين بتضيق القائمة
        anim = QVariantAnimation(self)
        anim.setDuration(180)
        anim.setStartValue(self.side.width())
        anim.setEndValue(target)
        anim.valueChanged.connect(lambda v: self.side.setFixedWidth(int(v)))

        def done():
            self.side.setFixedWidth(target)
            if not folded:
                self._set_folded(False)     # بنرجّع النصوص بعد ما تتسع القائمة
        anim.finished.connect(done)
        anim.start()
        self._anim = anim

    def rebuild(self):
        index = self.stack.currentIndex()
        apply_direction(QApplication.instance())
        apply_theme()
        self.build_ui(index)

    def _side_btn(self, text, ico, fn, name="sideBtn"):
        b = QPushButton(" " + text)
        b.setObjectName(name)
        b.full = b.text()
        b.setToolTip(text)
        b.setCursor(Qt.CursorShape.PointingHandCursor)
        b.setIcon(colored_icon(ico, "#ffb4ae" if name == "logout" else "#f5e6e1"))
        b.clicked.connect(lambda _=False: fn())
        return b

    def open_screen(self, i):
        if i < 0 or i >= len(self.screens):
            return
        for n, b in enumerate(self.nav_buttons):
            b.setChecked(n == i)
        self.stack.setCurrentIndex(i)
        self.screens[i].refresh()

    def toggle_theme(self):
        save_theme(not is_dark())
        QTimer.singleShot(0, self.rebuild)      # مؤجّل حتى ما نمسح الزر وهو شغّال

    def toggle_language(self):
        set_language("en" if language() == "ar" else "ar")
        QTimer.singleShot(0, self.rebuild)

    def logout(self):
        self.action = "logout"
        self.close()

    def stock_alert(self):
        if auth.can("inventory"):
            expired, soon = sv.inventory_alerts()
            if expired or soon:
                InfoBar.warning(
                    title=tr("تنبيه المخزون"),
                    content=f"{tr('مواد منتهية الصلاحية')}: {expired}   |   {tr('مواد قريبة من الانتهاء')}: {soon}",
                    duration=8000, position=InfoBarPosition.TOP, parent=self)


if __name__ == "__main__":
    db.init()
    app = QApplication(sys.argv)
    setup_app(app)
    while True:
        apply_direction(app)
        apply_theme()
        if LoginDialog().exec() != QDialog.DialogCode.Accepted:
            break
        window = MainWindow(True)
        window.showMaximized()          # يعبّي الشاشة كاملة
        app.exec()
        if window.action == "logout":
            auth.current["user"] = None
        else:
            break
