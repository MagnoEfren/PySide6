"""Configuración: empresa, moneda e impuestos, catálogo, tipos/estados, usuarios, numeración y copias."""
from __future__ import annotations

from pathlib import Path
from typing import Dict, List, Optional

from PySide6.QtCore import QUrl, Qt
from PySide6.QtGui import QColor, QDesktopServices
from PySide6.QtWidgets import (QAbstractItemView, QColorDialog, QDialog, QFileDialog, QHBoxLayout, QHeaderView,
                               QLineEdit, QListWidget, QListWidgetItem, QTableWidget, QTableWidgetItem)

from components.controls import PillButton
from components.dialogs import BaseDialog, FormDialog, confirm
from models.entities import ROLES, Filters, ListRow
from services import backup_service, catalog_service, order_service, settings_service
from services.base import ServiceError, setting
from theme import Palette, sp
from views.base_view import ModuleView
from views.managers import CatalogDialog

SECTIONS = [
    ("company", "Datos de la empresa", "Nombre, RUC, contacto y logotipo", "building"),
    ("finance", "Moneda e impuestos", "Símbolo, impuesto y validez de cotizaciones", "quotes"),
    ("catalog", "Catálogo", "Materiales, repuestos y servicios", "box"),
    ("types", "Tipos y estados", "Tipos de servicio y colores de estados", "orders"),
    ("users", "Usuarios y permisos", "Accesos por rol y contraseña", "user"),
    ("numbering", "Numeración de documentos", "Prefijos y correlativos", "list_check"),
    ("backup", "Copias de seguridad", "Respaldo y restauración de datos", "database"),
]


class TypesDialog(BaseDialog):
    def __init__(self, parent):
        super().__init__(parent, "Tipos de servicio", "Los tipos en uso se desactivan en lugar de eliminarse.", 520, "orders")
        row = QHBoxLayout()
        self.input = QLineEdit()
        self.input.setPlaceholderText("Nuevo tipo de servicio")
        self.input.returnPressed.connect(self._add)
        row.addWidget(self.input, 1)
        add = PillButton("Agregar", "plus", "soft", 34)
        add.clicked.connect(self._add)
        row.addWidget(add)
        self.body.addLayout(row)
        self.list = QListWidget()
        self.list.setMinimumHeight(sp(260))
        self.list.itemChanged.connect(self._changed)
        self.body.addWidget(self.list)
        rm = PillButton("Eliminar seleccionado", "trash", "danger", 34)
        rm.clicked.connect(self._delete)
        self.footer.insertWidget(0, rm)
        self.add_button("Cerrar", "primary", slot=self.accept)
        self._reload()

    def _reload(self):
        self.list.blockSignals(True)
        self.list.clear()
        for t in order_service.order_types(include_inactive=True):
            it = QListWidgetItem(t["name"])
            it.setData(Qt.ItemDataRole.UserRole, t["id"])
            it.setFlags(Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsEditable | Qt.ItemFlag.ItemIsUserCheckable |
                        Qt.ItemFlag.ItemIsSelectable)
            it.setCheckState(Qt.CheckState.Checked if t["active"] else Qt.CheckState.Unchecked)
            it.setToolTip("Doble clic para renombrar · Casilla: activo")
            self.list.addItem(it)
        self.list.blockSignals(False)

    def _add(self):
        try:
            settings_service.save_order_type(self.input.text())
        except ServiceError as e:
            self.show_error(str(e))
            return
        self.clear_error()
        self.input.clear()
        AppStateNotify("settings")
        self._reload()

    def _changed(self, it: QListWidgetItem):
        try:
            settings_service.save_order_type(it.text(), it.data(Qt.ItemDataRole.UserRole),
                                             it.checkState() == Qt.CheckState.Checked)
        except ServiceError as e:
            self.show_error(str(e))
        AppStateNotify("settings")
        self._reload()

    def _delete(self):
        it = self.list.currentItem()
        if it and confirm(self, "Eliminar tipo", f"¿Eliminar el tipo «{it.text()}»?"):
            removed = settings_service.delete_order_type(it.data(Qt.ItemDataRole.UserRole))
            if not removed:
                self.show_error("El tipo tiene órdenes asociadas: se desactivó.")
            AppStateNotify("settings")
            self._reload()


class StatusDialog(BaseDialog):
    def __init__(self, parent):
        super().__init__(parent, "Estados de las órdenes", "El flujo es fijo; puede ajustar la etiqueta y el color.", 520, "flag")
        self.table = QTableWidget(0, 2)
        self.table.setHorizontalHeaderLabels(["Etiqueta", "Color"])
        self.table.verticalHeader().hide()
        self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self.table.setMinimumHeight(sp(270))
        self.table.verticalHeader().setDefaultSectionSize(sp(40))
        self.body.addWidget(self.table)
        self.add_button("Cancelar", "secondary", slot=self.reject)
        self.add_button("Guardar", "primary", "check", self._save)
        self._rows = settings_service.list_statuses()
        self.table.setRowCount(len(self._rows))
        self._colors: Dict[str, str] = {}
        for r, s in enumerate(self._rows):
            self.table.setItem(r, 0, QTableWidgetItem(s["label"]))
            self._colors[s["key"]] = s["color"]
            btn = PillButton(s["color"], "", "secondary", 32)
            btn.clicked.connect(lambda _=False, k=s["key"], b=btn: self._pick(k, b))
            self._paint(btn, s["color"])
            self.table.setCellWidget(r, 1, btn)

    def _paint(self, btn, color):
        btn.setText(color)
        btn.STYLES = dict(btn.STYLES)
        btn.STYLES["secondary"] = (color, QColor(color).darker(110).name(), "#FFFFFF", None)
        btn.update()

    def _pick(self, key, btn):
        c = QColorDialog.getColor(QColor(self._colors[key]), self, "Color del estado")
        if c.isValid():
            self._colors[key] = c.name()
            self._paint(btn, c.name())

    def _save(self):
        try:
            for r, s in enumerate(self._rows):
                settings_service.save_status(s["key"], self.table.item(r, 0).text(), self._colors[s["key"]])
        except ServiceError as e:
            self.show_error(str(e))
            return
        AppStateNotify("all")
        self.accept()


class UsersDialog(BaseDialog):
    def __init__(self, parent):
        super().__init__(parent, "Usuarios y permisos",
                         "Administrador: todo · Supervisor: eliminar y aprobar · Técnico: operar sin eliminar. "
                         "Con contraseña, la app pide iniciar sesión al abrir.", 760, "user")
        bar = QHBoxLayout()
        for text, icon_name, slot, variant in (("Nuevo usuario", "plus", self._new, "soft"), ("Editar", "edit", self._edit, "secondary"),
                                               ("Eliminar", "trash", self._delete, "danger")):
            b = PillButton(text, icon_name, variant, 34)
            b.clicked.connect(slot)
            bar.addWidget(b)
        bar.addStretch(1)
        self.body.addLayout(bar)
        self.table = QTableWidget(0, 5)
        self.table.setHorizontalHeaderLabels(["Nombre", "Correo", "Rol", "Contraseña", "Estado"])
        self.table.verticalHeader().hide()
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.table.doubleClicked.connect(self._edit)
        self.table.setMinimumHeight(sp(260))
        self.body.addWidget(self.table)
        self.add_button("Cerrar", "primary", slot=self.accept)
        self._reload()

    def _reload(self):
        self._rows = settings_service.list_users()
        self.table.setRowCount(len(self._rows))
        for r, u in enumerate(self._rows):
            for c, v in enumerate((u["name"], u["email"] or "—", u["role"], "Sí" if u["has_pin"] else "No",
                                   "Activo" if u["active"] else "Inactivo")):
                self.table.setItem(r, c, QTableWidgetItem(v))

    def _current(self):
        r = self.table.currentRow()
        return self._rows[r] if 0 <= r < len(self._rows) else None

    def _form(self, user: Optional[dict]):
        fields = [{"key": "name", "label": "Nombre", "required": True},
                  {"key": "email", "label": "Correo (opcional)"},
                  {"key": "role", "label": "Rol", "type": "combo", "options": [(r, r) for r in ROLES]},
                  {"key": "password", "label": "Nueva contraseña (vacío = sin cambio)", "password": True, "max_length": 64},
                  {"key": "confirm", "label": "Repetir contraseña", "password": True, "max_length": 64},
                  {"key": "active", "label": "Usuario activo", "type": "check", "default": True},
                  {"key": "clear_password", "label": "Quitar contraseña", "type": "check"}]
        uid = user["id"] if user else None

        def save(v):
            password, confirm_pw = v.pop("password"), v.pop("confirm")
            clear = v.pop("clear_password")
            if password != confirm_pw:
                raise ServiceError("Las contraseñas no coinciden.", "confirm")
            new_id = settings_service.save_user(v, uid, "" if clear else (password or None))
            # Si es el usuario en sesión, se actualiza su nombre en la interfaz
            from models.app_state import AppState
            st = AppState.get()
            if st.current_user.get("id") == new_id:
                st.set_user({**st.current_user, "name": v["name"], "email": v["email"] or None, "role": v["role"]})
            return new_id

        dlg = FormDialog(self, "Editar usuario" if user else "Nuevo usuario", fields, user or {"role": "Técnico", "active": 1},
                         save, icon_name="user", width=560)
        if dlg.exec() == QDialog.DialogCode.Accepted:
            AppStateNotify("users")
            self._reload()

    def _new(self):
        self._form(None)

    def _edit(self, *_):
        u = self._current()
        if u:
            self._form(u)

    def _delete(self):
        u = self._current()
        if not u:
            return
        from models.app_state import AppState
        if confirm(self, "Eliminar usuario", f"¿Eliminar al usuario «{u['name']}»?"):
            try:
                settings_service.delete_user(u["id"], AppState.get().current_user.get("id", 0))
            except ServiceError as e:
                self.show_error(str(e))
                return
            AppStateNotify("users")
            self._reload()


def AppStateNotify(entity: str):
    from models.app_state import AppState
    AppState.get().notify(entity)


class SettingsView(ModuleView):
    route = "settings"
    watch = ("settings", "users", "catalog", "all")
    page_title = "Configuración"
    subtitle = "Personaliza FiledPy para tu empresa."
    primary_text = ""
    list_title = "Secciones"
    tabs_spec = (("all", "General"),)
    stat_specs = (("Empresa", "building", Palette.PRIMARY, ""),
                  ("Usuarios", "user", Palette.INFO, ""),
                  ("Catálogo", "box", Palette.SUCCESS, "tiles"),
                  ("Última copia", "database", Palette.ORANGE, ""))
    filters_spec = ()
    search_hint = "Buscar sección…"

    def update_stats(self):
        s = settings_service.get_all()
        a, b, c, d = self.stat_cards
        a.set_value(s["company_name"] or "—", f"RUC {s['company_ruc'] or 'no registrado'}")
        a.value_label.setToolTip(s["company_name"])
        users = settings_service.list_users()
        b.set_value(str(len(users)), f"{sum(1 for u in users if u['active'])} activos · rol actual: "
                                     f"{self.app_state.current_user.get('role', '—')}")
        items = catalog_service.list_items()
        c.set_value(str(len(items)), "ítems")
        c.set_chart([(str(sum(1 for i in items if i['kind'] in ('Material', 'Repuesto'))), "Materiales"),
                     (str(sum(1 for i in items if i['kind'] in ('Servicio', 'Mano de obra'))), "Servicios"),
                     (str(sum(1 for i in items if not i['active'])), "Inactivos")])
        d.set_value(s["last_backup"][:10] or "Nunca", "copia automática " + ("activada" if s["auto_backup"] == "1" else "desactivada"))

    def load_rows(self, f: Filters) -> List[ListRow]:
        text = f.text.lower()
        return [ListRow(id=i, title=title, subtitle=sub, initials=title[:2].upper(), avatar_color=Palette.AVATARS[i % 7])
                for i, (key, title, sub, _icon) in enumerate(SECTIONS, 1) if not text or text in (title + sub).lower()]

    def tab_counts(self):
        return {"all": len(SECTIONS)}

    def _guard(self, perm="settings") -> bool:
        return self.allowed(perm, "modificar la configuración")

    def detail_spec(self, record_id: int) -> Optional[Dict]:
        key = SECTIONS[record_id - 1][0]
        s = settings_service.get_all()
        cur = s["currency_symbol"]
        title = SECTIONS[record_id - 1][1]
        spec = {"caption": "Configuración", "title": title, "subtitle": SECTIONS[record_id - 1][2],
                "col3": ("Usuario actual", self.app_state.user_name, self.app_state.current_user.get("role", ""),
                         self.app_state.user_name[:2].upper(), Palette.PRIMARY_LIGHT)}
        if key == "company":
            logo = s["company_logo"]
            spec.update({
                "col2": ("Empresa", s["company_name"], s["company_address"] or "Sin dirección"),
                "tiles": [{"value": s["company_ruc"] or "—", "label": "RUC", "icon": "edit", "action": self._company},
                          {"value": s["company_phone"] or "—", "label": "Teléfono", "icon": "phone", "action": self._company},
                          {"value": s["company_email"] or "—", "label": "Correo", "icon": "mail", "action": self._company}],
                "add": ("Cambiar logotipo" if logo else "Subir logotipo", self._logo, "image"),
                "footer": [("Web", s["company_web"] or "—"), ("Color de documentos", s["pdf_color"]),
                           ("Logotipo", Path(logo).name if logo else "No cargado")],
                "icons": [("trash", "Quitar logotipo", self._clear_logo, bool(logo))],
                "primary": ("Editar datos", self._company, "edit")})
        elif key == "finance":
            spec.update({
                "col2": ("Moneda", f"{s['currency_code']} ({cur})", "Usada en cotizaciones e informes"),
                "tiles": [{"value": cur, "label": "Símbolo de moneda", "action": self._finance},
                          {"value": f"{s['tax_rate']}%", "label": f"Impuesto ({s['tax_name']})", "action": self._finance},
                          {"value": f"{s['quote_validity_days']} días", "label": "Validez de cotizaciones", "action": self._finance}],
                "footer": [("Código", s["currency_code"]), ("Impuesto", s["tax_name"]), ("Ejemplo", f"{cur} 1,180.00")],
                "primary": ("Editar", self._finance, "edit")})
        elif key == "catalog":
            items = catalog_service.list_items()
            spec.update({
                "col2": ("Catálogo", f"{len(items)} ítems", "Precios configurables"),
                "tiles": [{"value": str(sum(1 for i in items if i["kind"] == k)), "label": k, "icon": "box",
                           "action": self._catalog} for k in ("Material", "Repuesto", "Servicio")],
                "add": ("Nuevo ítem", self._new_item, "plus"),
                "footer": [("Mano de obra", str(sum(1 for i in items if i["kind"] == "Mano de obra"))),
                           ("Activos", str(sum(1 for i in items if i["active"]))),
                           ("Inactivos", str(sum(1 for i in items if not i["active"])))],
                "primary": ("Abrir catálogo", self._catalog, "box")})
        elif key == "types":
            types = order_service.order_types(True)
            sts = settings_service.list_statuses()
            spec.update({
                "col2": ("Flujo de trabajo", f"{len(sts)} estados", " → ".join(x["label"] for x in sts[:5])),
                "tiles": [{"value": str(sum(1 for t in types if t["active"])), "label": "Tipos activos", "icon": "orders",
                           "action": self._types},
                          {"value": str(len(sts)), "label": "Estados de orden", "icon": "flag", "action": self._statuses},
                          {"value": str(sum(1 for t in types if not t["active"])), "label": "Tipos inactivos",
                           "action": self._types}],
                "footer": [("Primer estado", sts[0]["label"]), ("Cierre", sts[4]["label"]), ("Anulación", sts[5]["label"])],
                "icons": [("flag", "Colores de estados", self._statuses)],
                "primary": ("Gestionar tipos", self._types, "edit")})
        elif key == "users":
            users = settings_service.list_users()
            spec.update({
                "col2": ("Usuarios", f"{len(users)} registrados", "Contraseña opcional"),
                "tiles": [{"value": str(sum(1 for u in users if u["role"] == r)), "label": r + ("es" if r.endswith("r") else "s"),
                           "icon": "user", "action": self._users} for r in ROLES],
                "add": ("Nuevo usuario", self._users, "plus"),
                "footer": [("Activos", str(sum(1 for u in users if u["active"]))),
                           ("Con contraseña", str(sum(1 for u in users if u["has_pin"]))),
                           ("Inicio de sesión", "Requerido" if settings_service.needs_login() else "Automático")],
                "primary": ("Gestionar usuarios", self._users, "user")})
        elif key == "numbering":
            digits, wy = int(s["number_digits"]), s["number_with_year"] == "1"
            pv = {k: settings_service.preview_number(s[f"{k}_prefix"], int(s[f"{k}_next"]), digits, wy)
                  for k in ("order", "quote", "report")}
            spec.update({
                "col2": ("Formato", f"{digits} dígitos", "Con año" if wy else "Sin año"),
                "tiles": [{"value": pv["order"], "label": "Próxima orden", "action": self._numbering},
                          {"value": pv["quote"], "label": "Próxima cotización", "action": self._numbering},
                          {"value": pv["report"], "label": "Próximo informe", "action": self._numbering}],
                "footer": [("Órdenes", s["order_prefix"]), ("Cotizaciones", s["quote_prefix"]), ("Informes", s["report_prefix"])],
                "primary": ("Editar numeración", self._numbering, "edit")})
        else:
            backups = backup_service.list_backups()
            spec.update({
                "col2": ("Ubicación", str(backup_service.backup_dir().name), str(backup_service.backup_dir())),
                "tiles": [{"value": s["last_backup"] or "Nunca", "label": "Última copia", "icon": "clock",
                           "action": self._backup_now},
                          {"value": str(len(backups)), "label": "Copias disponibles", "icon": "folder",
                           "action": self._open_backups},
                          {"value": "Activada" if s["auto_backup"] == "1" else "Desactivada", "label": "Copia diaria automática",
                           "icon": "refresh", "action": self._toggle_auto}],
                "add": ("Crear copia ahora", self._backup_now, "database"),
                "footer": [("Tamaño última", f"{backups[0].stat().st_size / 1024:,.0f} KB" if backups else "—"),
                           ("Incluye", "Base y adjuntos"), ("Retención", "15 copias")],
                "icons": [("folder", "Cambiar ubicación", self._backup_location),
                          ("upload", "Restaurar desde archivo", self._restore)],
                "primary": ("Restaurar copia", self._restore, "refresh")})
        return spec

    # --- Acciones ---
    def _company(self):
        if not self._guard():
            return
        fields = [{"key": "company_name", "label": "Nombre de la empresa", "required": True, "span": 2},
                  {"key": "company_ruc", "label": "RUC", "max_length": 11},
                  {"key": "company_phone", "label": "Teléfono"},
                  {"key": "company_email", "label": "Correo"},
                  {"key": "company_web", "label": "Sitio web"},
                  {"key": "company_address", "label": "Dirección", "span": 2},
                  {"key": "pdf_color", "label": "Color de documentos (hex)", "max_length": 7},
                  {"key": "report_footer", "label": "Pie de página de documentos"}]
        dlg = FormDialog(self, "Datos de la empresa", fields, settings_service.get_all(), settings_service.save_company,
                         icon_name="building")
        if dlg.exec() == QDialog.DialogCode.Accepted:
            self.app_state.notify("settings")
            self.app_state.toast("Datos de la empresa actualizados.")

    def _logo(self):
        if not self._guard():
            return
        path, _ = QFileDialog.getOpenFileName(self, "Seleccionar logotipo", str(Path.home()), "Imágenes (*.png *.jpg *.jpeg *.bmp)")
        if path:
            self.run(settings_service.set_logo, path, success="Logotipo actualizado.", entity="settings")

    def _clear_logo(self):
        if self._guard() and confirm(self, "Quitar logotipo", "¿Quitar el logotipo de la empresa?", "Quitar"):
            self.run(settings_service.clear_logo, success="Logotipo eliminado.", entity="settings")

    def _finance(self):
        if not self._guard():
            return
        fields = [{"key": "currency_symbol", "label": "Símbolo de moneda", "required": True, "max_length": 4},
                  {"key": "currency_code", "label": "Código (ISO)", "max_length": 3},
                  {"key": "tax_name", "label": "Nombre del impuesto", "required": True},
                  {"key": "tax_rate", "label": "Impuesto (%)", "type": "number", "decimals": 2, "max": 100},
                  {"key": "quote_validity_days", "label": "Validez de cotizaciones (días)", "type": "number", "max": 365, "min": 1}]
        dlg = FormDialog(self, "Moneda e impuestos", fields, settings_service.get_all(), settings_service.save_finance,
                         icon_name="quotes", width=520)
        if dlg.exec() == QDialog.DialogCode.Accepted:
            self.app_state.notify("settings")
            self.app_state.toast("Moneda e impuestos actualizados.")

    def _numbering(self):
        if not self._guard():
            return
        fields = []
        for k, label in (("order", "órdenes"), ("quote", "cotizaciones"), ("report", "informes")):
            fields += [{"key": f"{k}_prefix", "label": f"Prefijo de {label}", "max_length": 8},
                       {"key": f"{k}_next", "label": f"Siguiente número de {label}", "type": "number", "min": 1, "max": 999999}]
        fields += [{"key": "number_digits", "label": "Cantidad de dígitos", "type": "number", "min": 2, "max": 8},
                   {"key": "number_with_year", "label": "Incluir el año (OS-2026-0001)", "type": "check"}]
        vals = settings_service.get_all()
        dlg = FormDialog(self, "Numeración de documentos", fields, vals,
                         lambda v: settings_service.save_numbering({k: (int(x) if isinstance(x, float) else x) for k, x in v.items()}),
                         icon_name="list_check")
        if dlg.exec() == QDialog.DialogCode.Accepted:
            self.app_state.notify("settings")
            self.app_state.toast("Numeración actualizada.")

    def _catalog(self):
        CatalogDialog(self).exec()
        self.app_state.notify("catalog")

    def _new_item(self):
        from views.editors import edit_catalog_item
        edit_catalog_item(self)

    def _types(self):
        if self._guard():
            TypesDialog(self).exec()

    def _statuses(self):
        if self._guard():
            StatusDialog(self).exec()

    def _users(self):
        if self._guard("users"):
            UsersDialog(self).exec()

    def _backup_now(self):
        if not self._guard("backup"):
            return
        path = self.run(backup_service.create_backup, entity="settings")
        if path:
            self.app_state.toast(f"Copia creada: {Path(path).name}")

    def _open_backups(self):
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(backup_service.backup_dir())))

    def _toggle_auto(self):
        if self._guard("backup"):
            from services.base import set_setting
            set_setting("auto_backup", "0" if setting("auto_backup", "1") == "1" else "1")
            self.app_state.notify("settings")

    def _backup_location(self):
        if not self._guard("backup"):
            return
        folder = QFileDialog.getExistingDirectory(self, "Carpeta de copias de seguridad", str(backup_service.backup_dir()))
        if folder:
            from services.base import set_setting
            set_setting("backup_dir", folder)
            self.app_state.notify("settings")
            self.app_state.toast("Ubicación de copias actualizada.")

    def _restore(self):
        if not self._guard("backup"):
            return
        path, _ = QFileDialog.getOpenFileName(self, "Seleccionar copia de seguridad", str(backup_service.backup_dir()),
                                              "Copias de FiledPy (*.zip)")
        if not path:
            return
        if not confirm(self, "Restaurar copia", "Se reemplazarán todos los datos actuales por los de la copia. "
                                                "Antes se creará una copia de seguridad del estado actual. ¿Continuar?",
                       "Restaurar", danger=True):
            return
        if self.run(backup_service.restore_backup, path):
            self.app_state.notify("all")
            self.app_state.toast("Datos restaurados correctamente.")

    def on_create(self):
        pass

    def empty_detail(self):
        return ("Selecciona una sección para configurarla.", None)
