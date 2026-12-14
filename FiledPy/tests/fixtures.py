"""Datos de prueba creados mediante los servicios reales (solo para las pruebas automáticas)."""
from __future__ import annotations

from datetime import date, timedelta

from models.entities import LineItem
from services import (catalog_service, client_service, order_service, quote_service, report_service,
                      technician_service, visit_service)


def d(n: int) -> str:
    return (date.today() + timedelta(days=n)).isoformat()


def populate():
    clients = [("Minera Andina SAC", "RUC", "20123456789"), ("Clínica San Gabriel SA", "RUC", "20456789123"),
               ("Hotel Costa Verde EIRL", "RUC", "20567891234"), ("Agroexport del Sur SAC", "RUC", "20678912345"),
               ("María Fernández", "DNI", "45612378"), ("Colegio Santa Rosa", "RUC", "20789123456")]
    cids, iids = [], []
    for i, (n, t, doc) in enumerate(clients):
        cid = client_service.save_client({"name": n, "doc_type": t, "doc_number": doc, "phone": f"98765432{i}",
                                          "email": f"contacto{i}@cliente.pe", "address": f"Av. Principal {100 + i}, Lima"})
        cids.append(cid)
        iid = client_service.save_installation(cid, {"name": "Sede principal", "location": f"Av. Principal {100 + i}",
                                                     "contact_name": "Jorge Salas", "contact_phone": "987111222"})
        iids.append(iid)
        client_service.save_equipment(iid, {"name": "Tablero general", "brand": "Schneider", "model": "Prisma", "serial": f"TG{i}"})
        client_service.save_equipment(iid, {"name": "Aire acondicionado", "brand": "Carrier", "model": "X-Power", "serial": f"AC{i}"})
    techs = []
    for i, (n, sp_) in enumerate([("Carlos Ruiz", "Electricidad industrial"), ("Ana Torres", "Climatización"),
                                  ("Luis Paredes", "Automatización y PLC"), ("Rosa Quispe", "Mantenimiento mecánico"),
                                  ("Diego Ramos", "Electricidad")]):
        techs.append(technician_service.save_technician({"name": n, "doc_number": f"4567891{i}", "phone": f"91234567{i}",
                                                         "email": f"tec{i}@filedpy.pe", "specialties": sp_}))
    catalog_service.save_item({"code": "MAT-001", "name": "Cable THW 4 mm²", "kind": "Material", "unit": "m", "price": 3.5})
    catalog_service.save_item({"code": "REP-001", "name": "Interruptor termomagnético 32A", "kind": "Repuesto", "unit": "und", "price": 48})
    types = ["Instalación", "Mantenimiento preventivo", "Mantenimiento correctivo", "Inspección", "Reparación"]
    orders = []
    for i in range(12):
        oid = order_service.save_order({"client_id": cids[i % 6], "installation_id": iids[i % 6], "type": types[i % 5],
                                        "description": f"Servicio técnico {i + 1}: revisión y ajuste de equipos",
                                        "priority": ["normal", "alta", "urgente", "baja"][i % 4],
                                        "scheduled_date": d(i - 3) if i % 3 else ""}, technician_ids=[techs[i % 5]] if i % 3 else [])
        orders.append(oid)
        order_service.set_materials(oid, [LineItem("Cable THW 4 mm²", 10 + i, 3.5), LineItem("Interruptor 32A", 1, 48)])
        order_service.add_activity(oid, "Inspección visual")
    for oid in (orders[1], orders[2], orders[4], orders[5]):
        order_service.change_status(oid, "en_ejecucion")
    for oid in orders[1:3]:
        order_service.change_status(oid, "completado")
    for k, oid in enumerate(orders[4:9]):
        o = order_service.get_order(oid)
        if o["status"] in ("completado", "cancelado") or not o["technician_ids"]:
            continue
        visit_service.save_visit({"order_id": oid, "date": d(k % 4), "start_time": f"{8 + k:02d}:00",
                                  "end_time": f"{10 + k:02d}:00"}, o["technician_ids"])
    q1 = quote_service.save_quote({"client_id": cids[0], "title": "Cambio de tablero eléctrico", "issue_date": d(0),
                                   "valid_until": d(15), "tax_rate": 18},
                                  [LineItem("Tablero 24 polos", 1, 1450), LineItem("Mano de obra", 16, 45, 5, "h", "Mano de obra"),
                                   LineItem("Cableado", 40, 3.5)])
    q2 = quote_service.save_quote({"client_id": cids[1], "title": "Mantenimiento de chillers", "issue_date": d(-2),
                                   "valid_until": d(2), "tax_rate": 18}, [LineItem("Servicio de mantenimiento", 2, 950)])
    quote_service.set_status(q2, "enviada")
    q3 = quote_service.save_quote({"client_id": cids[2], "title": "Instalación de CCTV", "issue_date": d(-5),
                                   "valid_until": d(10), "tax_rate": 18}, [LineItem("Cámara IP", 8, 320)])
    quote_service.set_status(q3, "enviada")
    quote_service.set_status(q3, "aprobada")
    r = report_service.create_report(orders[1])
    report_service.save_report(r, {"diagnosis": "Contactos sulfatados en el tablero", "results": "Operación normal",
                                   "closing_date": d(0)})
    return {"clients": cids, "techs": techs, "orders": orders, "quotes": [q1, q2, q3], "report": r}
