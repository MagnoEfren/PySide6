"""Vistas base: ciclo de vida (build/refresh/listen/dispose) y plantilla de módulo."""
from __future__ import annotations

from typing import Callable, Dict, List, Optional, Sequence, Tuple

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QScrollArea, QVBoxLayout, QWidget

from components.cards import DarkPanel, StatCard
from components.controls import (ComboField, DateField, FieldLabel, IconButton, PillButton, SearchField,
                                 SegmentedTabs)
from components.detail_panel import DetailPanel
from components.dialogs import show_error
from components.record_list import RecordList
from models.app_state import AppState
from models.entities import Filters, ListRow
from services import client_service, technician_service
from services.base import ServiceError
from theme import Palette, font, sp

LIST_RATIO, DETAIL_RATIO = 38, 62  # proporción fija del panel inferior


class BaseView(QScrollArea):
    route = ""
    watch: Tuple[str, ...] = ()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.app_state = AppState.get()
        self._connections: List[tuple] = []
        self._dirty = False
        self.setWidgetResizable(True)
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        self.content = QWidget()
        self.content.setObjectName("viewContent")
        self.content.setStyleSheet("#viewContent { background: transparent; }")
        self.setWidget(self.content)
        self.viewport().setStyleSheet("background: transparent;")
        self.build()
        self.listen(self.app_state.data_changed, self._on_data_changed)
        self.refresh()

    # --- Ciclo de vida ---
    def build(self):
        raise NotImplementedError

    def refresh(self):
        pass

    def listen(self, signal, slot):
        signal.connect(slot)
        self._connections.append((signal, slot))

    def dispose(self):
        for signal, slot in self._connections:
            try:
                signal.disconnect(slot)
            except (RuntimeError, TypeError):
                pass
        self._connections.clear()

    def _on_data_changed(self, entity: str):
        if entity == "all" or entity in self.watch:
            if self.isVisible():
                self.refresh()
            else:
                self._dirty = True

    def showEvent(self, e):
        super().showEvent(e)
        if self._dirty:
            self._dirty = False
            self.refresh()

    # --- Utilidades de acción ---
    def run(self, fn: Callable, *args, success: str = "", entity: str = "", **kwargs):
        """Ejecuta una acción de negocio con manejo de errores, aviso y sincronización."""
        try:
            result = fn(*args, **kwargs)
        except ServiceError as e:
            show_error(self, str(e))
            return None
        except Exception as e:  # error inesperado: se informa sin cerrar la app
            show_error(self, f"Ocurrió un error inesperado:\n{e}")
            return None
        if success:
            self.app_state.toast(success)
        if entity:
            self.app_state.notify(entity)
        return result if result is not None else True

    def allowed(self, perm: str, action: str = "esta acción") -> bool:
        if self.app_state.can(perm):
            return True
        show_error(self, f"Su rol ({self.app_state.current_user.get('role', '—')}) no tiene permiso para {action}.",
                   "Permiso insuficiente")
        return False


class PageHeader(QWidget):
    def __init__(self, title: str, subtitle: str, on_back: Callable, parent=None):
        super().__init__(parent)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(sp(14))
        back = IconButton("back", "Volver", "light", 40)
        back.clicked.connect(on_back)
        lay.addWidget(back, 0, Qt.AlignmentFlag.AlignVCenter)
        tv = QVBoxLayout()
        tv.setSpacing(0)
        t = QLabel(title)
        t.setFont(font(26, "semibold"))
        t.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        s = FieldLabel(subtitle, 12, "regular", Palette.MUTED)
        tv.addWidget(t)
        tv.addWidget(s)
        lay.addLayout(tv, 1)
        self.action_row = QHBoxLayout()
        self.action_row.setSpacing(sp(10))
        lay.addLayout(self.action_row)


class ModuleView(BaseView):
    """Plantilla común: cabecera, 4 indicadores, filtros y panel lista/detalle."""

    page_title = ""
    subtitle = ""
    primary_text = ""
    list_title = ""
    tabs_spec: Sequence[Tuple[str, str]] = (("all", "Todos"),)
    stat_specs: Sequence[Tuple[str, str, str, str]] = ()
    filters_spec: Sequence[str] = ("client", "status", "dates")
    status_options: Sequence[Tuple[str, str]] = ()
    status_label = "Todos los estados"
    search_hint = "Buscar…"
    empty_list = "No hay registros. Usa el botón superior para crear el primero."

    def build(self):
        self._ready = False
        self.filters = Filters(**self.app_state.view_state.get(self.route, {}))
        root = QVBoxLayout(self.content)
        root.setContentsMargins(sp(22), sp(14), sp(22), sp(16))
        root.setSpacing(sp(12))
        self.header = PageHeader(self.page_title, self.subtitle, lambda: self.app_state.navigate("back"))
        for btn in self.header_buttons():
            self.header.action_row.addWidget(btn)
        reset = IconButton("filter", "Restablecer filtros", "light", 40)
        reset.clicked.connect(self.reset_filters)
        self.header.action_row.addWidget(reset)
        if self.primary_text:
            self.primary_btn = PillButton(self.primary_text, "plus", "primary", 42)
            self.primary_btn.clicked.connect(self.on_create)
            self.header.action_row.addWidget(self.primary_btn)
        root.addWidget(self.header)
        # Indicadores
        stats = QHBoxLayout()
        stats.setSpacing(sp(14))
        self.stat_cards: List[StatCard] = []
        for title, icon_name, color, chart in self.stat_specs:
            c = StatCard(title, icon_name, color, chart)
            c.setFixedHeight(sp(132))
            self.stat_cards.append(c)
            stats.addWidget(c, 1)
        root.addLayout(stats)
        # Filtros
        root.addLayout(self._build_filters())
        # Panel inferior
        self.tabs = SegmentedTabs(self.tabs_spec)
        self.tabs.set_current(self.filters.tab if self.filters.tab in dict(self.tabs_spec) else self.tabs_spec[0][0])
        self.filters.tab = self.tabs.current
        self.tabs.changed.connect(self._on_tab)
        self.panel = DarkPanel(self.tabs)
        pl = QVBoxLayout(self.panel)
        pl.setContentsMargins(sp(16), sp(12), sp(16), sp(16))
        pl.setSpacing(sp(10))
        ph = QHBoxLayout()
        ph.setSpacing(sp(8))
        self.list_title_label = QLabel(self.list_title)
        self.list_title_label.setFont(font(14, "semibold"))
        self.list_title_label.setStyleSheet("color: white;")
        self.list_title_label.setFixedHeight(sp(36))
        ph.addWidget(self.list_title_label)
        self.count_label = FieldLabel("", 12, "regular", Palette.ON_DARK_MUTED)
        ph.addWidget(self.count_label)
        ph.addStretch(1)
        for btn in self.panel_buttons():
            ph.addWidget(btn)
        refresh_btn = IconButton("refresh", "Actualizar", "dark", 34)
        refresh_btn.clicked.connect(self.refresh)
        ph.addWidget(refresh_btn)
        pl.addLayout(ph)
        body = QHBoxLayout()
        body.setSpacing(sp(16))
        self.list = RecordList(self.empty_list)
        self.list.selected_id.connect(self._on_select)
        self.detail = self.make_detail()
        body.addWidget(self.list, LIST_RATIO)
        body.addWidget(self.detail, DETAIL_RATIO)
        pl.addLayout(body, 1)
        root.addWidget(self.panel, 1)
        self.panel.setMinimumHeight(sp(330))
        self._ready = True

    def _build_filters(self) -> QHBoxLayout:
        row = QHBoxLayout()
        row.setSpacing(sp(10))
        self.active_label = FieldLabel("Filtros activos", 12.5, "medium", Palette.TEXT)
        self.active_count = QLabel("0")
        self.active_count.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.active_count.setFixedSize(sp(24), sp(24))
        self.active_count.setFont(font(11, "semibold"))
        self.active_count.setStyleSheet(f"background: {Palette.DARK}; color: white; border-radius: {sp(12)}px;")
        row.addWidget(self.active_label)
        row.addWidget(self.active_count)
        row.addSpacing(sp(6))
        self.client_filter = self.tech_filter = self.status_filter = None
        self.date_from = self.date_to = None
        if "client" in self.filters_spec:
            self.client_filter = ComboField("Todos los clientes")
            self.client_filter.currentIndexChanged.connect(self._filters_changed)
            row.addWidget(self.client_filter, 3)
        if "technician" in self.filters_spec:
            self.tech_filter = ComboField("Todos los técnicos")
            self.tech_filter.currentIndexChanged.connect(self._filters_changed)
            row.addWidget(self.tech_filter, 3)
        if "status" in self.filters_spec:
            self.status_filter = ComboField(self.status_label)
            self.status_filter.set_options(list(self.status_options), keep=False)
            self.status_filter.set_value(self.filters.status or None)
            self.status_filter.currentIndexChanged.connect(self._filters_changed)
            row.addWidget(self.status_filter, 3)
        if "dates" in self.filters_spec:
            self.date_from = DateField("Desde")
            self.date_to = DateField("Hasta")
            self.date_from.set_value(self.filters.date_from)
            self.date_to.set_value(self.filters.date_to)
            self.date_from.dateChanged.connect(self._filters_changed)
            self.date_to.dateChanged.connect(self._filters_changed)
            row.addWidget(self.date_from, 2)
            row.addWidget(self.date_to, 2)
        self.search = SearchField(self.search_hint)
        self.search.setText(self.filters.text)
        self._search_timer = QTimer(self)
        self._search_timer.setSingleShot(True)
        self._search_timer.setInterval(260)
        self._search_timer.timeout.connect(self._filters_changed)
        self.search.textChanged.connect(lambda _t: self._search_timer.start())
        row.addWidget(self.search, 3)
        self._load_filter_options()
        return row

    def _load_filter_options(self):
        for w in (self.client_filter, self.tech_filter):
            if w is not None:
                w.blockSignals(True)
        self._fill_filter_options()
        for w in (self.client_filter, self.tech_filter):
            if w is not None:
                w.blockSignals(False)

    def _fill_filter_options(self):
        if self.client_filter is not None:
            self.client_filter.set_options([(c["name"], c["id"]) for c in client_service.client_options()], keep=True)
            if self.filters.client_id:
                self.client_filter.set_value(self.filters.client_id)
        if self.tech_filter is not None:
            self.tech_filter.set_options([(t["name"], t["id"]) for t in technician_service.technician_options(False)],
                                         keep=True)
            if self.filters.technician_id:
                self.tech_filter.set_value(self.filters.technician_id)

    def _filters_changed(self, *_):
        if not getattr(self, "_ready", False):
            return
        f = self.filters
        f.text = self.search.text().strip()
        f.client_id = self.client_filter.value() if self.client_filter is not None else None
        f.technician_id = self.tech_filter.value() if self.tech_filter is not None else None
        f.status = (self.status_filter.value() or "") if self.status_filter is not None else ""
        f.date_from = self.date_from.value() if self.date_from is not None else ""
        f.date_to = self.date_to.value() if self.date_to is not None else ""
        self._save_view_state()
        self.refresh()

    def reset_filters(self):
        for w in (self.client_filter, self.tech_filter, self.status_filter):
            if w is not None:
                w.blockSignals(True)
                w.setCurrentIndex(0)
                w.blockSignals(False)
        for w in (self.date_from, self.date_to):
            if w is not None:
                w.blockSignals(True)
                w.clear_value()
                w.blockSignals(False)
        self.search.blockSignals(True)
        self.search.clear()
        self.search.blockSignals(False)
        self._filters_changed()

    def _save_view_state(self):
        f = self.filters
        self.app_state.view_state[self.route] = {"text": f.text, "status": f.status, "client_id": f.client_id,
                                             "technician_id": f.technician_id, "date_from": f.date_from,
                                             "date_to": f.date_to, "tab": f.tab}

    def _on_tab(self, key: str):
        self.filters.tab = key
        self._save_view_state()
        self.refresh()

    # --- Datos ---
    def refresh(self):
        self._load_filter_options()
        self.active_count.setText(str(self.filters.active_count()))
        self.update_stats()
        rows = self.load_rows(self.filters)
        self.tabs.set_counts(self.tab_counts())
        self.panel._place()
        self.count_label.setText(f"{len(rows)} registro{'s' if len(rows) != 1 else ''}")
        self.list.set_rows(rows, self.app_state.selection.get(self.route))

    def _on_select(self, record_id: int):
        self.app_state.select(self.route, record_id or None)
        self.show_detail(record_id)

    def show_detail(self, record_id: int):
        spec = self.detail_spec(record_id) if record_id else None
        if spec:
            self.detail.set_data(spec)
        else:
            text, action = self.empty_detail()
            self.detail.show_empty(text, action)

    def current_id(self) -> Optional[int]:
        return self.list.current_id()

    def select_record(self, record_id: int):
        self.app_state.select(self.route, record_id)
        if not self.list.select_id(record_id):
            # Puede estar oculto por filtros: se limpian para mostrarlo
            self.reset_filters()
            self.tabs.set_current(self.tabs_spec[0][0])
            self._on_tab(self.tabs_spec[0][0])
            self.list.select_id(record_id)

    # --- A implementar por cada módulo ---
    def make_detail(self) -> QWidget:
        return DetailPanel()

    def header_buttons(self) -> List[QWidget]:
        return []

    def panel_buttons(self) -> List[QWidget]:
        return []

    def update_stats(self):
        pass

    def load_rows(self, f: Filters) -> List[ListRow]:
        return []

    def tab_counts(self) -> Dict[str, int]:
        return {}

    def detail_spec(self, record_id: int) -> Optional[Dict]:
        return None

    def empty_detail(self) -> Tuple[str, Optional[tuple]]:
        return ("Selecciona un registro para ver su detalle.",
                (self.primary_text, self.on_create) if self.primary_text else None)

    def on_create(self):
        pass
