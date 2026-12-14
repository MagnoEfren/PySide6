"""Prueba de servicios sin interfaz (usa una carpeta temporal)."""
from __future__ import annotations
import os, sys, tempfile
from pathlib import Path
os.environ["FILEDPY_HOME"] = tempfile.mkdtemp()
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from datetime import date, timedelta
from PySide6.QtGui import QGuiApplication, QImage, QColor
app = QGuiApplication([])
from models.entities import LineItem
from services import (client_service as cs, technician_service as ts, order_service as os_, visit_service as vs,
                      quote_service as qs, report_service as rs, pdf_service, backup_service, search_service)
from services.base import ServiceError

def expect_error(fn, *a, **k):
    try:
        fn(*a, **k)
    except ServiceError as e:
        return str(e)
    raise AssertionError("se esperaba ServiceError")

c = cs.save_client({"name": "Minera Andina SAC", "doc_type": "RUC", "doc_number": "20123456789", "email": "ops@andina.pe", "phone": "01 4455667"})
print(expect_error(cs.save_client, {"name": "X", "doc_type": "RUC", "doc_number": "20123456789"}))
print(expect_error(cs.save_client, {"name": "X", "doc_type": "DNI", "doc_number": "123"}))
i = cs.save_installation(c, {"name": "Planta Norte", "location": "Av. Industrial 123", "contact_name": "Luis"})
cs.save_equipment(i, {"name": "Tablero TG-01", "brand": "Schneider", "serial": "SN1"})
print(expect_error(cs.save_equipment, i, {"name": "Otro", "serial": "SN1"}))
t1 = ts.save_technician({"name": "Carlos Ruiz", "doc_number": "45678912", "phone": "987654321", "specialties": "Electricidad"})
t2 = ts.save_technician({"name": "Ana Torres", "doc_number": "45678913", "phone": "987654322", "specialties": "Climatización"})
tomorrow = (date.today() + timedelta(days=1)).isoformat()
o = os_.save_order({"client_id": c, "installation_id": i, "type": "Mantenimiento preventivo", "description": "Revisión de tablero", "priority": "alta", "scheduled_date": tomorrow}, technician_ids=[t1])
print("orden", os_.get_order(o)["number"], os_.get_order(o)["status"])
assert ts.get_technician(t1)["status"] == "asignado"
os_.set_materials(o, [LineItem("Cable 4mm", 10, 3.5), LineItem("Breaker 32A", 2, 45, 10)])
os_.add_activity(o, "Medición de aislamiento")
v = vs.save_visit({"order_id": o, "date": tomorrow, "start_time": "09:00", "end_time": "11:00"}, [t1])
print(expect_error(vs.save_visit, {"order_id": o, "date": tomorrow, "start_time": "10:00", "end_time": "12:00"}, [t1]))
v2 = vs.reschedule(v, tomorrow, "10:00", "12:00")
assert vs.get_visit(v)["status"] == "reprogramada"
vs.set_status(v2, "realizada")
os_.change_status(o, "en_ejecucion")
print(expect_error(os_.change_status, o, "pendiente"))
img = QImage(400, 300, QImage.Format.Format_RGB32); img.fill(QColor("#88aaff"))
p = Path(os.environ["FILEDPY_HOME"]) / "foto.png"; assert img.save(str(p))
os_.add_attachment(o, str(p), "antes"); os_.add_attachment(o, str(p), "despues")
q = qs.save_quote({"client_id": c, "title": "Cambio de tablero", "issue_date": date.today().isoformat(), "valid_until": tomorrow, "tax_rate": 18},
                  [LineItem("Tablero", 1, 1200), LineItem("Mano de obra", 8, 45, 0, "h", "Mano de obra")])
print("cot", qs.get_quote(q)["totals"])
qs.set_status(q, "enviada"); qs.set_status(q, "aprobada")
o2 = qs.convert_to_order(q, "Instalación")
print(expect_error(qs.convert_to_order, q, "Instalación"))
print("orden2 materiales", len(os_.get_order(o2)["materials"]))
r = rs.create_report(o)
rs.save_report(r, {"diagnosis": "Contactos sulfatados", "results": "OK", "closing_date": date.today().isoformat(), "execution_date": date.today().isoformat()})
print(expect_error(rs.finalize, r))
sig = Path(os.environ["FILEDPY_HOME"]) / "signatures" / "s.png"; img.save(str(sig))
rs.save_report(r, {"tech_signature": str(sig), "client_conformity": 1, "client_name": "Luis"})
rs.finalize(r)
assert os_.get_order(o)["status"] == "completado"
print(pdf_service.export_quote(q), pdf_service.export_report(r))
print(len(search_service.global_search("andina")), "resultados")
b = backup_service.create_backup(); print("backup", b.name)
cs.save_client({"name": "Temporal", "doc_type": "DNI", "doc_number": "12345678"})
backup_service.restore_backup(str(b))
assert len(cs.list_clients()) == 1
print(expect_error(cs.delete_client, c))
print(os_.monthly(), vs.summary()["per_day"][:3], qs.summary()["rate"], rs.summary())
print("OK servicios")
