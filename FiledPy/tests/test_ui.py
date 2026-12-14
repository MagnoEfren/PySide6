"""Pruebas de interfaz con QtTest: navegación, selección, filtros, diálogos, guardado y reescalado."""
from __future__ import annotations

import os
import sys
import tempfile
import traceback
from pathlib import Path

os.environ["FILEDPY_HOME"] = tempfile.mkdtemp()
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

ERRORS = []


def _hook(t, v, tb):
    ERRORS.append("".join(traceback.format_exception(t, v, tb)))
    print(ERRORS[-1])


sys.excepthook = _hook

from PySide6.QtCore import QPoint, Qt, QTimer  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

import theme  # noqa: E402

app = QApplication([])
theme.load_fonts()
theme.set_scale(1.0)
theme.apply(app)

from tests.fixtures import populate  # noqa: E402

DATA = populate()

import main as M  # noqa: E402
from components.dialogs import FormDialog  # noqa: E402
from models.app_state import AppState  # noqa: E402
from services import client_service, order_service, report_service, settings_service  # noqa: E402
from services.base import db  # noqa: E402

RESULTS = []


def check(name, cond):
    RESULTS.append((name, bool(cond)))
    print(("PASS " if cond else "FAIL ") + name)


def wait(ms=50):
    QTest.qWait(ms)


def on_dialog(fn, delay=60):
    """Ejecuta fn(dialog) cuando aparece el siguiente diálogo modal."""
    def run():
        d = QApplication.activeModalWidget()
        if d is None:
            QTimer.singleShot(40, run)
            return
        try:
            fn(d)
        except Exception:
            ERRORS.append(traceback.format_exc())
            print(ERRORS[-1])
            d.reject()
    QTimer.singleShot(delay, run)


state = AppState.get()
state.current_user = settings_service.default_user()
win = M.MainWindow()
win.setMinimumSize(1000, 720)
win.resize(1280, 720)
win.show()
wait(300)

# 1. Navegación con clics en la píldora
nav = win.topbar.nav
for i, (route, _, _) in enumerate(M.NAV_ITEMS):
    rect = nav._layout()[i]
    QTest.mouseClick(nav, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, rect.center().toPoint())
    wait(320)
    check(f"navegación a {route}", state.route == route and win.stack.currentWidget() is win.views[route])

# 2. Selección en la lista de órdenes y detalle
win.go_to("orders", animate=False)
wait()
ov = win.views["orders"]
lst = ov.list
QTest.mouseClick(lst.viewport(), Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier,
                 lst.visualItemRect(lst.item(2)).center())
wait()
sel = lst.current_id()
o = order_service.get_order(sel)
check("clic en fila selecciona la orden", ov.detail.title_label.text() == f"# {o['number']}")

# 3. Pestañas del panel (muesca)
tabs = ov.tabs
r_closed = tabs._rects()[3]
QTest.mouseClick(tabs, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, r_closed.center().toPoint())
wait()
check("pestaña «Cerradas» filtra", lst.count() == tabs.counts["closed"] and all(
    order_service.get_order(lst.item(i).data(Qt.ItemDataRole.UserRole + 1).id)["status"] in ("completado", "cancelado")
    for i in range(lst.count())))
QTest.mouseClick(tabs, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, tabs._rects()[0].center().toPoint())
wait()

# 4. Búsqueda con retardo
ov.search.setText("Minera")
wait(450)
check("filtro de texto", lst.count() > 0 and all("Minera" in lst.item(i).data(Qt.ItemDataRole.UserRole + 1).subtitle
                                                 for i in range(lst.count())))
check("contador de filtros activos", ov.active_count.text() == "1")
ov.reset_filters()
wait(100)
check("restablecer filtros", lst.count() == 12)

# 5. Sincronización entre vistas al cambiar datos
target = DATA["orders"][6]
lst.select_id(target)
wait()
order_service.set_technicians(target, [DATA["techs"][0]])
order_service.change_status(target, "en_ejecucion")
state.notify("orders")
wait()
row = next(lst.item(i).data(Qt.ItemDataRole.UserRole + 1) for i in range(lst.count())
           if lst.item(i).data(Qt.ItemDataRole.UserRole + 1).id == target)
check("lista refleja el nuevo estado", row.badge == "En ejecución")
check("selección conservada tras refrescar", lst.current_id() == target)

# 6. Formulario: validación y guardado de cliente
win.go_to("clients", animate=False)
wait()
cv = win.views["clients"]
before = len(client_service.list_clients())


def fill_invalid(d: FormDialog):
    d.widgets["name"].setText("Nuevo Cliente Prueba")
    d.widgets["doc_number"].setText("123")
    QTest.mouseClick(d.save_btn, Qt.MouseButton.LeftButton)
    wait(50)
    ok_error = d.error_label.isVisible() and "RUC" in d.error_label.text()
    RESULTS.append(("validación de RUC en formulario", ok_error))
    print(("PASS " if ok_error else "FAIL ") + "validación de RUC en formulario")
    d.widgets["doc_number"].setText("20999888777")
    QTest.mouseClick(d.save_btn, Qt.MouseButton.LeftButton)


on_dialog(fill_invalid)
QTest.mouseClick(cv.primary_btn, Qt.MouseButton.LeftButton)
wait(200)
check("cliente creado desde el formulario", len(client_service.list_clients()) == before + 1)
check("nuevo cliente seleccionado", cv.detail.title_label.text() == "Nuevo Cliente Prueba")


def fill_duplicate(d: FormDialog):
    d.widgets["name"].setText("Duplicado")
    d.widgets["doc_number"].setText("20999888777")
    QTest.mouseClick(d.save_btn, Qt.MouseButton.LeftButton)
    wait(50)
    ok = "Ya existe" in d.error_label.text()
    RESULTS.append(("evita RUC duplicado", ok))
    print(("PASS " if ok else "FAIL ") + "evita RUC duplicado")
    d.reject()


on_dialog(fill_duplicate)
QTest.mouseClick(cv.primary_btn, Qt.MouseButton.LeftButton)
wait(150)

# 7. Confirmación antes de eliminar (se cancela y luego se acepta)
new_id = cv.list.current_id()
on_dialog(lambda d: d.reject())
cv._delete(client_service.get_client(new_id))
wait(100)
check("cancelar eliminación conserva el cliente", client_service.get_client(new_id) is not None)
on_dialog(lambda d: d.accept())
cv._delete(client_service.get_client(new_id))
wait(150)
check("eliminación confirmada", client_service.get_client(new_id) is None)

# 8. Mosaico del detalle abre el diálogo de instalaciones
cv.list.select_id(DATA["clients"][0])
wait()
opened = []
on_dialog(lambda d: (opened.append(type(d).__name__), d.accept()))
QTest.mouseClick(cv.detail.tiles[0], Qt.MouseButton.LeftButton)
wait(150)
check("mosaico abre instalaciones", opened == ["InstallationsDialog"])

# 9. Actividades: marcar guarda automáticamente
from views.managers import ActivitiesDialog, ReportEditorDialog  # noqa: E402

oid = DATA["orders"][4]
dlg = ActivitiesDialog(win, oid)
dlg.list.item(0).setCheckState(Qt.CheckState.Checked)
wait()
check("actividad marcada se guarda", order_service.list_activities(oid)[0]["done"] == 1)
dlg.close()

# 10. Editor de informe con guardado automático
rid = DATA["report"]
ed = ReportEditorDialog(win, rid)
ed.show()
ed.edits["recommendations"].setPlainText("Revisar cada 6 meses")
wait(900)
check("informe guardado automáticamente", report_service.get_report(rid)["recommendations"] == "Revisar cada 6 meses")
QTest.mousePress(ed.tech_pad, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, QPoint(20, 20))
for x in range(20, 200, 10):
    QTest.mouseMove(ed.tech_pad, QPoint(x, 20 + x // 4))
QTest.mouseRelease(ed.tech_pad, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, QPoint(200, 70))
ed.close_date.set_value(ed.exec_date.value())
ed.conformity.setChecked(True)
ed.client_name.setText("Jorge Salas")
wait(900)
r = report_service.get_report(rid)
check("firma dibujada guardada como imagen", bool(r["tech_signature"]) and Path(r["tech_signature"]).exists())
ed.close()
report_service.finalize(rid)
check("finalizar informe completa la orden", order_service.get_order(r["order_id"])["status"] == "completado")

# 11. PDF de cotización desde el detalle (visor se cierra solo)
from services import pdf_service  # noqa: E402

pdf = pdf_service.export_quote(DATA["quotes"][0])
check("PDF de cotización generado", pdf.exists() and pdf.stat().st_size > 1000)
pdf2 = pdf_service.export_report(rid)
check("PDF de informe generado", pdf2.exists() and pdf2.stat().st_size > 1000)

# 12. Agenda: cambio de modo y navegación de periodos
win.go_to("agenda", animate=False)
wait()
av = win.views["agenda"]
QTest.mouseClick(av.tabs, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, av.tabs._rects()[2].center().toPoint())
wait()
check("agenda en modo mes", av.filters.tab == "month" and av.card.grid.mode == "month")
label_before = av.card.period_label.text()
av.shift(1)
wait()
check("navegar al mes siguiente", av.card.period_label.text() != label_before)
av.go_today()
wait()

# 13. Reescalado: reconstrucción de vistas y sincronización posterior
win.resize(1000, 720)
wait(400)
check("escala reducida al achicar la ventana", abs(theme.scale() - 0.75) < 1e-6)
win.go_to("orders", animate=False)
wait()
nv = win.views["orders"]
check("vista reconstruida conserva la selección", nv.list.current_id() == state.selection.get("orders"))
t2 = DATA["orders"][7]
order_service.set_technicians(t2, [DATA["techs"][1]])
order_service.change_status(t2, "en_ejecucion")
state.notify("orders")
wait()
row = next(nv.list.item(i).data(Qt.ItemDataRole.UserRole + 1) for i in range(nv.list.count())
           if nv.list.item(i).data(Qt.ItemDataRole.UserRole + 1).id == t2)
check("vista nueva se sincroniza tras reescalar", row.badge == "En ejecución")
win.resize(1920, 1040)
wait(400)
check("escala ampliada en pantalla grande", theme.scale() > 1.0)

# 14. Búsqueda global y navegación al resultado
win.topbar.search.setText("Clínica")
wait(400)
check("búsqueda global muestra resultados", win.search_popup.isVisible() and win.search_popup.results.count() > 0)
win.search_popup._pick(win.search_popup.results.item(0))
wait(350)
check("resultado navega al módulo", state.route == "clients")

# 15. Configuración: guardar datos de empresa
win.go_to("settings", animate=False)
wait()
sv = win.views["settings"]


def fill_company(d: FormDialog):
    d.widgets["company_name"].setText("Servicios Técnicos Andinos SAC")
    d.widgets["company_ruc"].setText("20111222333")
    QTest.mouseClick(d.save_btn, Qt.MouseButton.LeftButton)


on_dialog(fill_company)
sv._company()
wait(150)
check("datos de empresa guardados", settings_service.get_all()["company_name"] == "Servicios Técnicos Andinos SAC")

# 16. Permisos: rol técnico no puede eliminar
state.set_user({"id": 99, "name": "Técnico Prueba", "role": "Técnico", "email": "t@t.pe"})
wait()
check("rol técnico sin permiso de eliminar", not state.can("delete"))
on_dialog(lambda d: d.accept())
win.go_to("orders", animate=False)
wait()
win.views["orders"].allowed("delete")
wait(100)
state.set_user(settings_service.default_user())

# 17. Copia de seguridad y restauración desde la interfaz de servicios
from services import backup_service  # noqa: E402

zip_path = backup_service.create_backup()
n = db().scalar("SELECT COUNT(*) FROM orders")
order_service.delete_order(DATA["orders"][11])
backup_service.restore_backup(str(zip_path))
state.notify("all")
wait()
check("restauración recupera los datos", db().scalar("SELECT COUNT(*) FROM orders") == n)

wait(200)
print()
print(f"Resultados: {sum(1 for _, ok in RESULTS if ok)}/{len(RESULTS)} PASS")
print(f"Errores capturados: {len(ERRORS)}")
for e in ERRORS:
    print(e)
sys.exit(0 if all(ok for _, ok in RESULTS) and not ERRORS else 1)
