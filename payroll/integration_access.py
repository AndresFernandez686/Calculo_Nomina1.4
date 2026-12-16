"""Acceso a la calculadora a través del proxy administrativo de Ninvento."""
import base64
import binascii
import hashlib
import hmac
import json
import os
import time

from flask import abort, g, request
from sqlalchemy import bindparam, text
from werkzeug.middleware.proxy_fix import ProxyFix

from payroll.models import CalculationRun, db


def integrado():
    return bool(os.getenv("PAYROLL_PROXY_SECRET"))


def empleado_permitido(empleado_id):
    return not integrado() or empleado_id in getattr(g, "nomina_empleados_permitidos", set())


def instalar_acceso_integrado(app):
    if not integrado():
        return
    if len(os.environ["PAYROLL_PROXY_SECRET"]) < 32:
        raise RuntimeError("PAYROLL_PROXY_SECRET debe tener al menos 32 caracteres.")
    app.config["SESSION_COOKIE_NAME"] = "nomina_session"
    app.config["SESSION_COOKIE_PATH"] = "/api/admin/nomina/app"
    app.config["SESSION_COOKIE_SAMESITE"] = "Lax"
    app.config["SESSION_COOKIE_SECURE"] = os.getenv("PAYROLL_COOKIE_SECURE", "").strip().lower() in {"1", "true", "yes"}
    app.wsgi_app = ProxyFix(app.wsgi_app, x_prefix=1, x_host=1, x_proto=1)

    @app.before_request
    def comprobar_proxy_y_alcance():
        contexto_b64 = request.headers.get("X-Nomina-Context", "")
        timestamp = request.headers.get("X-Nomina-Timestamp", "")
        firma = request.headers.get("X-Nomina-Signature", "")
        try:
            if request.headers.get("X-Forwarded-Prefix") != "/api/admin/nomina/app":
                abort(403)
            if len(contexto_b64) > 8192 or abs(time.time() - int(timestamp)) > 300:
                abort(403)
            cuerpo = request.get_data(cache=True)
            mensaje = "\n".join((timestamp, request.method, request.path,
                request.query_string.decode("latin-1"), contexto_b64,
                hashlib.sha256(cuerpo).hexdigest())).encode()
            esperado = hmac.new(os.environ["PAYROLL_PROXY_SECRET"].encode(), mensaje, hashlib.sha256).hexdigest()
            if not hmac.compare_digest(esperado, firma):
                abort(403)
            contexto = json.loads(base64.urlsafe_b64decode(contexto_b64 + "=" * (-len(contexto_b64) % 4)))
            cliente_id = contexto["cliente_id"]
            usuarios = contexto["usuario_ids"]
            csrf = contexto["csrf"]
            if not isinstance(cliente_id, str) or not 1 <= len(cliente_id) <= 10 or not isinstance(usuarios, list) or len(usuarios) > 1000 or not isinstance(csrf, str):
                abort(403)
            if any(type(uid) is not int or uid < 1 for uid in usuarios):
                abort(403)
        except (ValueError, TypeError, KeyError, OverflowError, binascii.Error):
            abort(403)
        g.proxy_csrf_token = csrf
        g.nomina_cliente_id = cliente_id
        consulta = text("""SELECT nomina_empleado_id FROM public.nomina_empleado_vinculos
            WHERE cliente_id=:cliente AND usuario_id IN :usuarios""").bindparams(bindparam("usuarios", expanding=True))
        g.nomina_empleados_permitidos = set(db.session.execute(consulta,
            {"cliente": cliente_id, "usuarios": usuarios}).scalars()) if usuarios else set()
        if request.endpoint in ("api_crear_empleado", "eliminar_empleado"):
            abort(403)
        argumentos = request.view_args or {}
        empleado_id = argumentos.get("empleado_id")
        if empleado_id is not None and not empleado_permitido(empleado_id):
            abort(404)
        run_id = argumentos.get("run_id")
        if run_id is not None:
            run = db.session.get(CalculationRun, run_id)
            if not run or not empleado_permitido(run.employee_id):
                abort(404)
        if request.endpoint == "procesar":
            try:
                elegido = int(request.form.get("employee_id", ""))
            except ValueError:
                abort(400)
            if not empleado_permitido(elegido):
                abort(404)

    @app.context_processor
    def token_formulario_integrado():
        return {"proxy_csrf_token": getattr(g, "proxy_csrf_token", ""), "integrado": True}
