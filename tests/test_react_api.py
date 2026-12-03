"""La interfaz React reutiliza la lógica de cálculo sin devolver páginas HTML."""
import importlib
import io
import os
import tempfile
import unittest
from unittest.mock import patch

import pandas as pd


class ReactApiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.carpeta = tempfile.TemporaryDirectory()
        cls.entorno = patch.dict(os.environ, {
            "DATABASE_URL": "sqlite:///" + os.path.join(cls.carpeta.name, "test.db").replace("\\", "/"),
            "PAYROLL_PROXY_SECRET": "", "SECRET_KEY": "react-api-test",
        })
        cls.entorno.start()
        cls.modulo = importlib.import_module("app")
        cls.modulo.app.config["TESTING"] = True
        cls.modulo.PENDING_DIR = os.path.join(cls.carpeta.name, "pending")
        os.makedirs(cls.modulo.PENDING_DIR, exist_ok=True)

    @classmethod
    def tearDownClass(cls):
        with cls.modulo.app.app_context():
            cls.modulo.db.session.remove()
            cls.modulo.db.engine.dispose()
        cls.entorno.stop()
        cls.carpeta.cleanup()

    def setUp(self):
        self.client = self.modulo.app.test_client()
        self.headers = {"Accept": "application/json"}

    def test_configuracion_validacion_y_resultado_json(self):
        self.assertEqual(self.client.get("/api/react/config", headers=self.headers).json["ok"], True)
        invalido = self.client.post("/procesar", data={"employee_id": "1"}, headers=self.headers)
        self.assertEqual(invalido.status_code, 400)
        self.assertEqual(invalido.json["ok"], False)

        tabla = pd.DataFrame([{
            "Empleado": "Paz", "Fecha": "2026-11-03", "Entrada": "09:00", "Salida": "17:00",
            "Descuento Inventario": None, "Descuento Caja": "", "Retiro": " ",
        }])
        archivo = io.BytesIO()
        tabla.to_excel(archivo, index=False)
        archivo.seek(0)
        respuesta = self.client.post("/procesar", data={"employee_id": "1", "file_type": "excel",
            "valor_por_hora": "14000", "excel_file": (archivo, "asistencia.xlsx")},
            content_type="multipart/form-data", headers=self.headers)
        self.assertEqual(respuesta.status_code, 200, respuesta.get_data(as_text=True))
        self.assertEqual(respuesta.json["data"]["paso"], "resultado")
        run_id = respuesta.json["data"]["run_id"]
        detalle = self.client.get(f"/resultado/{run_id}", headers=self.headers)
        self.assertEqual(detalle.status_code, 200)
        self.assertEqual(detalle.json["data"]["run"]["total_registros"], 1)
        self.assertEqual(len(detalle.json["data"]["records"]), 1)
        self.assertEqual(detalle.json["data"]["records"][0]["descuento_inventario"], 0)
        self.assertEqual(detalle.json["data"]["records"][0]["descuento_caja"], 0)
        self.assertEqual(detalle.json["data"]["records"][0]["retiro"], 0)

        repetido = io.BytesIO()
        tabla.to_excel(repetido, index=False)
        repetido.seek(0)
        conflicto = self.client.post("/procesar", data={"employee_id": "1", "file_type": "excel",
            "valor_por_hora": "14000", "excel_file": (repetido, "repetido.xlsx")},
            content_type="multipart/form-data", headers=self.headers)
        self.assertEqual(conflicto.json["data"]["paso"], "reemplazo")
        self.assertEqual(len(conflicto.json["data"]["registros"]), 1)
        reemplazo = self.client.post("/actualizar-mes", headers=self.headers)
        self.assertEqual(reemplazo.status_code, 200)
        self.assertEqual(reemplazo.json["data"]["paso"], "resultado")

        incompleta = tabla.copy()
        incompleta["Fecha"] = "2026-12-03"
        incompleta["Salida"] = None
        pendiente = io.BytesIO()
        incompleta.to_excel(pendiente, index=False)
        pendiente.seek(0)
        correccion = self.client.post("/procesar", data={"employee_id": "1", "file_type": "excel",
            "valor_por_hora": "14000", "excel_file": (pendiente, "incompleto.xlsx")},
            content_type="multipart/form-data", headers=self.headers)
        self.assertEqual(correccion.json["data"]["paso"], "correcciones")
        idx = correccion.json["data"]["incompletos"][0]["idx"]
        corregido = self.client.post("/correcciones", headers=self.headers,
            data={f"tipo_{idx}": "Entrada", f"hora_{idx}": "17:00"})
        self.assertEqual(corregido.status_code, 200, corregido.get_data(as_text=True))
        self.assertEqual(corregido.json["data"]["paso"], "resultado")

    def test_salarios_y_liquidaciones_json(self):
        salario = self.client.post("/empleado/1/historial-salarial", headers=self.headers,
            data={"fecha_inicio": "2026-11-01", "valor_hora": "15000", "motivo_cambio": "Ajuste"})
        self.assertEqual(salario.status_code, 200, salario.get_data(as_text=True))
        historial = self.client.get("/empleado/1/historial-salarial", headers=self.headers).json["data"]
        self.assertEqual(historial["historial"][0]["valor_hora"], 15000)
        liquidaciones = self.client.get("/empleado/1/liquidaciones", headers=self.headers)
        self.assertEqual(liquidaciones.status_code, 200, liquidaciones.get_data(as_text=True))
        self.assertIn("historial", liquidaciones.json["data"])
        nueva = self.client.post("/empleado/1/liquidaciones", headers=self.headers,
            data={"liq_tipo": "renuncia-voluntaria", "liq_salida": "2026-12-31",
                  "ultimo_sueldo_pagado": "si", "vacaciones_usadas": "0"})
        self.assertEqual(nueva.status_code, 200, nueva.get_data(as_text=True))
        self.assertIsInstance(nueva.json["data"]["id"], int)
        historial_nuevo = self.client.get("/empleado/1/liquidaciones", headers=self.headers).json["data"]
        self.assertTrue(historial_nuevo["historial"])


if __name__ == "__main__":
    unittest.main()
