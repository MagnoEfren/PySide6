"""Abre cada diálogo y cada detalle de todos los módulos para detectar errores en tiempo de ejecución."""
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
sys.excepthook = lambda t, v, tb: ERRORS.append("".join(traceback.format_exception(t, v, tb)))

from PySide6.QtCore import QTimer  # noqa: E402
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
from models.app_state import AppState  # noqa: E402
from services import pdf_service, settings_service  # noqa: E402
from views import editors, managers  # noqa: E402
from views.settings_view import StatusDialog, TypesDialog, UsersDialog  # noqa: E402

opened = []


def closer():
    # Cierra diálogos y menús que se abran durante la prueba
    w = QApplication.activePopupWidget()
    if w is not None:
        w.close()
    d = QApplication.activeModalWidget()
    if d is not None:
        opened.append(type(d).__name__)
        d.reject()


timer = QTimer()
timer.timeout.connect(closer)
timer.start(80)

state = AppState.get()
state.current_user = settings_service.default_user()
win = M.MainWindow()
win.setMinimumSize(1000, 720)
win.resize(1280, 720)
win.show()
QTest.qWait(200)

details = 0
for route, _, _ in M.NAV_ITEMS + [("settings", "", "")]:
    win.go_to(route, animate=False)
    QTest.qWait(50)
    v = win.views[route]
    for tab, _ in v.tabs_spec:
        v.tabs.set_current(tab)
        v._on_tab(tab)
        QTest.qWait(20)
        for i in range(v.list.count()):
            v.list.setCurrentRow(i)
            details += 1
            # Activa cada mosaico y cada acción sin menú del detalle
            if hasattr(v.detail, "tiles"):
                for t in v.detail.tiles + [v.detail.add_tile]:
                    if t.isEnabled():
                        t.click()
                        QTest.qWait(10)
            QTest.qWait(5)

for fn in (lambda: editors.edit_order(win), lambda: editors.edit_order(win, DATA["orders"][0]),
           lambda: editors.assign_technicians(win, DATA["orders"][0]),
           lambda: editors.edit_materials(win, DATA["orders"][0]),
           lambda: editors.edit_quote(win), lambda: editors.edit_quote(win, DATA["quotes"][0]),
           lambda: editors.edit_quote_items(win, DATA["quotes"][0]), lambda: editors.convert_quote(win, DATA["quotes"][2]),
           lambda: editors.edit_client(win, DATA["clients"][0]), lambda: editors.edit_technician(win, DATA["techs"][0]),
           lambda: editors.edit_catalog_item(win), lambda: managers.VisitDialog(win).exec(),
           lambda: managers.VisitDialog(win, order_id=DATA["orders"][4]).exec(),
           lambda: managers.AttachmentsDialog(win, DATA["orders"][0]).exec(),
           lambda: managers.InstallationsDialog(win, DATA["clients"][0]).exec(),
           lambda: managers.CatalogDialog(win).exec(), lambda: managers.ReportEditorDialog(win, DATA["report"]).exec(),
           lambda: managers.PdfViewerDialog(win, pdf_service.export_quote(DATA["quotes"][0])).exec(),
           lambda: TypesDialog(win).exec(), lambda: StatusDialog(win).exec(), lambda: UsersDialog(win).exec(),
           lambda: M.LoginDialog(win, True).exec(), lambda: win.show_alerts(), lambda: win.show_user_menu()):
    try:
        fn()
    except Exception:
        ERRORS.append(traceback.format_exc())
    QTest.qWait(30)

agenda = win.views["agenda"]
for mode in ("day", "week", "month"):
    agenda.tabs.set_current(mode)
    agenda._on_tab(mode)
    agenda.card.grid.grab()
    for k in ("edit", "resched"):
        agenda.visit_action(k)
        QTest.qWait(30)

print(f"Detalles mostrados: {details}")
print(f"Diálogos abiertos y cerrados: {len(opened)} -> {sorted(set(opened))}")
print(f"Errores: {len(ERRORS)}")
for e in ERRORS:
    print(e)
sys.exit(1 if ERRORS else 0)
