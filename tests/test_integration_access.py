"""El servicio integrado solo acepta solicitudes firmadas y empleados vinculados."""
import base64
import hashlib
import hmac
import json
import os
import time
import unittest
from unittest.mock import patch

from flask import Flask, g, jsonify
from sqlalchemy import text

from payroll.integration_access import instalar_acceso_integrado
from payroll.models import Employee, db


class IntegrationAccessTests(unittest.TestCase):
    def setUp(self):
        self.secret = "test-secret-with-at-least-thirty-two-characters"
        self.env = patch.dict(os.environ, {"PAYROLL_PROXY_SECRET": self.secret})
        self.env.start()
        self.app = Flask(__name__)
        self.app.config.update(TESTING=True, SECRET_KEY="test", SQLALCHEMY_DATABASE_URI="sqlite://")
        db.init_app(self.app)

        @self.app.get("/")
        def index():
            return jsonify(sorted(g.nomina_empleados_permitidos))

        @self.app.get("/empleado/<int:empleado_id>")
        def empleado(empleado_id):
            return jsonify(id=empleado_id)

        @self.app.post("/procesar")
        def procesar():
            return jsonify(ok=True)

        @self.app.post("/api/empleados/crear")
        def api_crear_empleado():
            return jsonify(ok=True)

        instalar_acceso_integrado(self.app)
        self.context = self.app.app_context()
        self.context.push()
        db.session.execute(text("ATTACH DATABASE ':memory:' AS public"))
        db.create_all()
        db.session.execute(text("""CREATE TABLE public.nomina_empleado_vinculos (
            cliente_id VARCHAR(10), usuario_id INTEGER, nomina_empleado_id INTEGER)"""))
        db.session.add_all([Employee(id=10, nombre="Propio"), Employee(id=11, nombre="Ajeno")])
        db.session.execute(text("""INSERT INTO public.nomina_empleado_vinculos
            (cliente_id, usuario_id, nomina_empleado_id) VALUES ('C001', 2, 10)"""))
        db.session.commit()
        self.client = self.app.test_client()

    def tearDown(self):
        db.session.remove()
        db.drop_all()
        db.engine.dispose()
        self.context.pop()
        self.env.stop()

    def headers(self, method, path, body=b"", ids=None):
        context = {"cliente_id": "C001", "usuario_ids": ids if ids is not None else [2], "csrf": "test"}
        encoded = base64.urlsafe_b64encode(json.dumps(context, separators=(",", ":")).encode()).decode().rstrip("=")
        timestamp = str(int(time.time()))
        message = "\n".join((timestamp, method, path, "", encoded, hashlib.sha256(body).hexdigest())).encode()
        signature = hmac.new(self.secret.encode(), message, hashlib.sha256).hexdigest()
        return {"X-Nomina-Context": encoded, "X-Nomina-Timestamp": timestamp,
                "X-Nomina-Signature": signature, "X-Forwarded-Prefix": "/api/admin/nomina/app"}

    def test_firma_y_alcance_por_id(self):
        self.assertEqual(self.client.get("/").status_code, 403)
        self.assertEqual(self.client.get("/", headers=self.headers("GET", "/")).json, [10])
        self.assertEqual(self.client.get("/empleado/10", headers=self.headers("GET", "/empleado/10")).status_code, 200)
        self.assertEqual(self.client.get("/empleado/11", headers=self.headers("GET", "/empleado/11")).status_code, 404)
        self.assertEqual(self.client.get("/", headers=self.headers("GET", "/", ids=[3])).json, [])

    def test_mutaciones_no_autorizadas(self):
        body = b"employee_id=11"
        self.assertEqual(self.client.post("/procesar", data=body,
            content_type="application/x-www-form-urlencoded",
            headers=self.headers("POST", "/procesar", body)).status_code, 404)
        self.assertEqual(self.client.post("/api/empleados/crear",
            headers=self.headers("POST", "/api/empleados/crear")).status_code, 403)


if __name__ == "__main__":
    unittest.main()
