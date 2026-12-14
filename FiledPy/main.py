"""FiledPy: gestión integral de servicios técnicos (PySide6)."""
from __future__ import annotations

import sys
from pathlib import Path
from typing import Dict, List, Optional

sys.path.insert(0, str(Path(__file__).resolve().parent))

from PySide6.QtCore import (QEasingCurve, QEvent, QParallelAnimationGroup, QPoint, QPropertyAnimation, QRectF, Qt,
                            QTimer)
from PySide6.QtGui import QColor, QGuiApplication, QIcon, QLinearGradient, QPainter, QPixmap
from PySide6.QtWidgets import (QApplication, QDialog, QFrame, QGraphicsOpacityEffect, QHBoxLayout, QLineEdit,
                               QListWidget, QListWidgetItem, QMainWindow, QMenu, QStackedWidget, QVBoxLayout,
                               QWidget)

import theme
from components.controls import ComboField, FieldLabel, IconButton, NavPill, SearchField, Toast
from components.dialogs import BaseDialog
from components.icons import paint_icon
from database.db import get_db
from models.app_state import AppState
from services import backup_service, dashboard_service, search_service, settings_service
from services.base import set_session_user
from theme import Palette, font, sp, spf

NAV_ITEMS = [("dashboard", "Panel", "dashboard"), ("clients", "Clientes", "clients"),
             ("technicians", "Técnicos", "technicians"), ("orders", "Órdenes", "orders"),
             ("agenda", "Agenda", "calendar"), ("quotes", "Cotizaciones", "quotes"), ("reports", "Informes", "reports")]


def _view_class(route: str):
    # Importación diferida: cada vista se crea solo cuando se visita
    if route == "dashboard":
        from views.dashboard_view import DashboardView
        return DashboardView
    if route == "clients":
        from views.clients_view import ClientsView
        return ClientsView
    if route == "technicians":
        from views.technicians_view import TechniciansView
        return TechniciansView
    if route == "orders":
        from views.orders_view import OrdersView
        return OrdersView
    if route == "agenda":
        from views.agenda_view import AgendaView
        return AgendaView
    if route == "quotes":
        from views.quotes_view import QuotesView
        return QuotesView
    if route == "reports":
        from views.reports_view import ReportsView
        return ReportsView
    from views.settings_view import SettingsView
    return SettingsView


def paint_logo(p: QPainter, rect: QRectF):
    g = QLinearGradient(rect.topLeft(), rect.bottomRight())
    g.setColorAt(0, QColor(Palette.PRIMARY_LIGHT))
    g.setColorAt(1, QColor(Palette.PRIMARY))
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(g)
    p.drawRoundedRect(rect, rect.width() * 0.3, rect.width() * 0.3)
    s = rect.width() * 0.58
    paint_icon(p, "tools", QRectF(rect.center().x() - s / 2, rect.center().y() - s / 2, s, s), "#FFFFFF", 2.2)


def app_icon() -> QIcon:
    pm = QPixmap(128, 128)
    pm.fill(Qt.GlobalColor.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    paint_logo(p, QRectF(4, 4, 120, 120))
    p.end()
    return QIcon(pm)


class Logo(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedSize(sp(160), sp(44))

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        paint_logo(p, QRectF(0, spf(4), spf(36), spf(36)))
        p.setPen(QColor(Palette.TEXT))
        p.setFont(font(18, "bold"))
        p.drawText(QRectF(spf(46), 0, spf(140), spf(26)), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignBottom, "FiledPy")
        p.setPen(QColor(Palette.MUTED))
        p.setFont(font(10))
        p.drawText(QRectF(spf(46), spf(25), spf(140), spf(16)), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                   "Servicios técnicos")


class SearchPopup(QFrame):
    """Resultados de la búsqueda global."""

    def __init__(self, parent, on_pick):
        super().__init__(parent)
        self.on_pick = on_pick
        self.setStyleSheet(f"QFrame {{ background: white; border: 1px solid {Palette.BORDER}; border-radius: {sp(12)}px; }}")
        lay = QVBoxLayout(self)
        lay.setContentsMargins(sp(6), sp(6), sp(6), sp(6))
        self.results = QListWidget()
        self.results.setStyleSheet("QListWidget { border: none; }")
        self.results.itemClicked.connect(self._pick)
        self.results.itemActivated.connect(self._pick)
        lay.addWidget(self.results)
        self.hide()

    def show_results(self, items: List[dict], anchor: QWidget):
        self.results.clear()
        for r in items:
            it = QListWidgetItem(f"{r['group']} · {r['title']}\n{r['sub'] or ''}")
            it.setData(Qt.ItemDataRole.UserRole, (r["route"], r["id"]))
            self.results.addItem(it)
        if not items:
            it = QListWidgetItem("Sin resultados")
            it.setFlags(Qt.ItemFlag.NoItemFlags)
            self.results.addItem(it)
        pos = anchor.mapTo(self.parentWidget(), QPoint(0, anchor.height() + sp(6)))
        h = min(sp(360), sp(16) + max(1, len(items)) * sp(48))
        self.setGeometry(pos.x(), pos.y(), max(anchor.width(), sp(340)), h)
        self.show()
        self.raise_()

    def _pick(self, it: QListWidgetItem):
        data = it.data(Qt.ItemDataRole.UserRole)
        if data:
            self.hide()
            self.on_pick(*data)


class TopBar(QWidget):
    def __init__(self, window: "MainWindow"):
        super().__init__()
        self.window_ref = window
        self.setFixedHeight(sp(64))
        lay = QHBoxLayout(self)
        lay.setContentsMargins(sp(22), sp(10), sp(22), sp(6))
        lay.setSpacing(sp(10))
        lay.addWidget(Logo())
        lay.addStretch(1)
        self.nav = NavPill(NAV_ITEMS)
        self.nav.changed.connect(window.go_to)
        lay.addWidget(self.nav)
        lay.addStretch(1)
        self.search = SearchField("Buscar en FiledPy…")
        self.search.setFixedWidth(sp(184))
        self.search.setAccessibleName("Búsqueda global")
        lay.addWidget(self.search)
        self.bell = IconButton("bell", "Alertas y notificaciones", "light", 40)
        self.bell.clicked.connect(window.show_alerts)
        lay.addWidget(self.bell)
        self.gear = IconButton("settings", "Configuración", "light", 40)
        self.gear.clicked.connect(lambda: window.go_to("settings"))
        lay.addWidget(self.gear)
        self.avatar_btn = IconButton("user", "Usuario", "primary", 40)
        self.avatar_btn.clicked.connect(window.show_user_menu)
        lay.addWidget(self.avatar_btn)


class LoginDialog(BaseDialog):
    def __init__(self, parent=None, switching: bool = False):
        super().__init__(parent, "Cambiar usuario" if switching else "Iniciar sesión",
                         "Seleccione su usuario e ingrese su contraseña si la tiene configurada.", 420, "lock")
        self.user = None
        self.combo = ComboField()
        users = [u for u in settings_service.list_users() if u["active"]]
        self.combo.set_options([(f"{u['name']} · {u['role']}", u["id"]) for u in users], keep=False)
        self.pin = QLineEdit()
        self.pin.setEchoMode(QLineEdit.EchoMode.Password)
        self.pin.setPlaceholderText("Contraseña (si corresponde)")
        self.pin.returnPressed.connect(self._ok)
        self.body.addWidget(FieldLabel("Usuario"))
        self.body.addWidget(self.combo)
        self.body.addWidget(FieldLabel("Contraseña"))
        self.body.addWidget(self.pin)
        self.add_button("Cancelar" if switching else "Salir", "secondary", slot=self.reject)
        self.add_button("Ingresar", "primary", "check", self._ok)

    def _ok(self):
        u = settings_service.authenticate(self.combo.value(), self.pin.text())
        if not u:
            self.show_error("Contraseña incorrecta o usuario inactivo.")
            self.pin.selectAll()
            return
        self.user = u
        self.accept()


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.app_state = AppState.get()
        self.setWindowTitle("FiledPy — Gestión de servicios técnicos")
        self.setWindowIcon(app_icon())
        self.views: Dict[str, QWidget] = {}
        self.history: List[str] = []
        self._anim: Optional[QParallelAnimationGroup] = None
        self._scale_timer = QTimer(self)
        self._scale_timer.setSingleShot(True)
        self._scale_timer.setInterval(180)
        self._scale_timer.timeout.connect(self._check_scale)
        self._search_timer = QTimer(self)
        self._search_timer.setSingleShot(True)
        self._search_timer.setInterval(220)
        self._search_timer.timeout.connect(self._run_search)
        self.app_state.navigate_requested.connect(self._on_navigate)
        self.app_state.toast_requested.connect(self._on_toast)
        self.app_state.data_changed.connect(self._on_data)
        self.app_state.user_changed.connect(self._on_user)
        self._build()
        self.go_to(self.app_state.route, animate=False)

    def _build(self):
        central = QWidget()
        central.setObjectName("central")
        central.setStyleSheet(f"#central {{ background: {Palette.BG}; }}")
        lay = QVBoxLayout(central)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)
        self.topbar = TopBar(self)
        self.topbar.search.textChanged.connect(lambda _t: self._search_timer.start())
        self.topbar.search.installEventFilter(self)
        lay.addWidget(self.topbar)
        self.stack = QStackedWidget()
        lay.addWidget(self.stack, 1)
        self.setCentralWidget(central)
        self.toast = Toast(central)
        self.search_popup = SearchPopup(central, lambda route, rid: self.app_state.navigate(route, rid))
        self._refresh_badges()

    # --- Navegación ---
    def _get_view(self, route: str) -> QWidget:
        if route not in self.views:
            view = _view_class(route)()
            self.views[route] = view
            self.stack.addWidget(view)
        return self.views[route]

    def go_to(self, route: str, record_id: int = 0, animate: bool = True):
        if route == "back":
            if len(self.history) > 1:
                self.history.pop()
                route = self.history.pop()
            else:
                route = "dashboard"
        prev = self.stack.currentWidget()
        view = self._get_view(route)
        if not self.history or self.history[-1] != route:
            self.history.append(route)
            self.history = self.history[-20:]
        self.app_state.route = route
        self.topbar.nav.set_current(route, animate)
        if view is not prev:
            self.stack.setCurrentWidget(view)
            if animate:
                self._transition(view)
        if record_id and hasattr(view, "select_record"):
            view.select_record(record_id)

    def _transition(self, view: QWidget):
        # Fade + desplazamiento de 24 px; el efecto se quita al terminar
        effect = QGraphicsOpacityEffect(view)
        view.setGraphicsEffect(effect)
        end = view.pos()
        fade = QPropertyAnimation(effect, b"opacity", self)
        fade.setDuration(theme.Anim.PAGE)
        fade.setStartValue(0.0)
        fade.setEndValue(1.0)
        slide = QPropertyAnimation(view, b"pos", self)
        slide.setDuration(theme.Anim.PAGE)
        slide.setStartValue(end + QPoint(0, sp(24)))
        slide.setEndValue(end)
        slide.setEasingCurve(QEasingCurve.Type.OutCubic)
        group = QParallelAnimationGroup(self)
        group.addAnimation(fade)
        group.addAnimation(slide)
        group.finished.connect(lambda v=view: (v.setGraphicsEffect(None), v.move(end)))
        if self._anim is not None:
            self._anim.stop()
        self._anim = group
        group.start()

    def _on_navigate(self, route: str, record_id: int):
        self.go_to(route, record_id)

    # --- Escala responsive ---
    def resizeEvent(self, e):
        super().resizeEvent(e)
        self._scale_timer.start()
        self.search_popup.hide()

    def _check_scale(self):
        new = theme.scale_for(self.width(), self.height())
        if abs(new - theme.scale()) < 1e-6:
            return
        theme.set_scale(new)
        theme.apply(QApplication.instance())
        route = self.app_state.route
        for v in self.views.values():
            v.dispose()
            self.stack.removeWidget(v)
            v.deleteLater()
        self.views.clear()
        old = self.takeCentralWidget()
        self._build()
        if old is not None:
            old.deleteLater()
        self.history = []
        self.go_to(route, animate=False)

    # --- Búsqueda global ---
    def eventFilter(self, obj, ev):
        if obj is self.topbar.search and ev.type() == QEvent.Type.KeyPress and ev.key() == Qt.Key.Key_Escape:
            self.search_popup.hide()
            self.topbar.search.clear()
            return True
        if obj is self.topbar.search and ev.type() == QEvent.Type.KeyPress and ev.key() == Qt.Key.Key_Down:
            if self.search_popup.isVisible():
                self.search_popup.results.setFocus()
                self.search_popup.results.setCurrentRow(0)
                return True
        return super().eventFilter(obj, ev)

    def _run_search(self):
        text = self.topbar.search.text().strip()
        if len(text) < 2:
            self.search_popup.hide()
            return
        self.search_popup.show_results(search_service.global_search(text), self.topbar.search)

    def mousePressEvent(self, e):
        self.search_popup.hide()
        super().mousePressEvent(e)

    # --- Alertas, usuario y avisos ---
    def _refresh_badges(self):
        self.topbar.bell.set_badge(len(dashboard_service.alerts()))
        u = self.app_state.current_user
        self.topbar.avatar_btn.setToolTip(f"{u.get('name', '')} · {u.get('role', '')}")

    def _on_data(self, _entity: str):
        self._refresh_badges()

    def _on_user(self):
        set_session_user(self.app_state.user_name)
        self._refresh_badges()
        self.app_state.notify("all")

    def show_alerts(self):
        menu = QMenu(self)
        items = dashboard_service.alerts()
        if not items:
            act = menu.addAction("Sin alertas pendientes")
            act.setEnabled(False)
        for a in items[:10]:
            act = menu.addAction(f"{a['title']} — {a['detail']}")
            act.triggered.connect(lambda _=False, r=a["route"], i=a["record_id"]: self.app_state.navigate(r, i))
        menu.addSeparator()
        all_act = menu.addAction("Ver todas las alertas")
        all_act.triggered.connect(self._all_alerts)
        btn = self.topbar.bell
        menu.exec(btn.mapToGlobal(QPoint(btn.width() - sp(360), btn.height() + sp(6))))

    def _all_alerts(self):
        self.app_state.view_state["dashboard"] = {"tab": "alerts"}
        if "dashboard" in self.views:
            v = self.views["dashboard"]
            v.tabs.set_current("alerts")
            v._on_tab("alerts")
        self.go_to("dashboard")

    def show_user_menu(self):
        u = self.app_state.current_user
        menu = QMenu(self)
        head = menu.addAction(f"{u.get('name', '')} · {u.get('role', '')}")
        head.setEnabled(False)
        menu.addSeparator()
        menu.addAction("Cambiar usuario", self._switch_user)
        menu.addAction("Configuración", lambda: self.go_to("settings"))
        backup = menu.addAction("Crear copia de seguridad", self._quick_backup)
        backup.setEnabled(self.app_state.can("backup"))
        btn = self.topbar.avatar_btn
        menu.exec(btn.mapToGlobal(QPoint(btn.width() - sp(220), btn.height() + sp(6))))

    def _switch_user(self):
        dlg = LoginDialog(self, switching=True)
        if dlg.exec() == QDialog.DialogCode.Accepted:
            self.app_state.set_user(dlg.user)
            self.app_state.toast(f"Sesión iniciada como {dlg.user['name']}.")

    def _quick_backup(self):
        try:
            path = backup_service.create_backup()
        except Exception as e:  # p. ej. carpeta sin permisos
            self.app_state.toast(f"No se pudo crear la copia: {e}", "error")
            return
        self.app_state.notify("settings")
        self.app_state.toast(f"Copia creada: {path.name}")

    def _on_toast(self, message: str, kind: str):
        self.toast.show_message(message, kind)


def setup_window(win: MainWindow):
    screen = QGuiApplication.primaryScreen().availableGeometry()
    w, h = min(1280, screen.width()), min(720, screen.height())
    win.setMinimumSize(min(1000, screen.width()), min(720, screen.height()))
    win.resize(w, h)
    win.move(screen.x() + (screen.width() - w) // 2, screen.y() + (screen.height() - h) // 2)


def main():
    app = QApplication(sys.argv)
    app.setApplicationName("FiledPy")
    app.setOrganizationName("FiledPy")
    theme.load_fonts()
    theme.set_scale(1.0)
    theme.apply(app)
    app.setWindowIcon(app_icon())
    get_db()
    state = AppState.get()
    if settings_service.needs_login():
        dlg = LoginDialog()
        if dlg.exec() != QDialog.DialogCode.Accepted:
            return 0
        state.current_user = dlg.user
    else:
        state.current_user = settings_service.default_user()
    set_session_user(state.user_name)
    try:
        backup_service.auto_backup_if_needed()
    except Exception:  # la copia automática nunca debe impedir abrir la app
        pass
    win = MainWindow()
    setup_window(win)
    win.show()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
