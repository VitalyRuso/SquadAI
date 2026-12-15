"""Small private pilot. One gateway process owns short-lived codes and sessions."""

import asyncio
from email.message import EmailMessage
import hashlib
import hmac
import json
import logging
import os
import re
import secrets
import smtplib
import ssl
import time
from typing import Annotated

from fastapi import BackgroundTasks, Depends, Header, HTTPException, Response
from pydantic import BaseModel, Field, SecretStr

from node_config import load_json, private_write

log = logging.getLogger("uvicorn.error")


class Address(BaseModel):
    email: Annotated[str, Field(min_length=3, max_length=254, pattern=r"^[^\s@]+@[^\s@]+\.[^\s@]+$")]


class Verification(Address):
    code: Annotated[str, Field(pattern=r"^[0-9]{8}$")]


class Sender(BaseModel):
    password: SecretStr


def digest(value):
    return hashlib.sha256(value.encode()).digest()


def mail(config, recipient=None, code=None):
    sender = config["email"]
    with smtplib.SMTP_SSL("smtp.gmail.com", 465, timeout=10, context=ssl.create_default_context()) as server:
        server.login(sender, config["password"])
        if recipient:
            message = EmailMessage()
            message["From"] = f"SquadAI <{sender}>"
            message["To"] = recipient
            message["Subject"] = "Tu código de acceso a SquadAI"
            message.set_content(f"Tu código de un solo uso es {code}. Caduca en 10 minutos.\n"
                                "No lo compartas. Si no pediste este código, ignora el mensaje.")
            server.send_message(message)


class Access:
    def __init__(self, path, users):
        self.sender = path.parent / "gmail.json"
        self.sender_email = os.getenv("CHAT_SENDER", "").strip().lower()
        self.users = users
        self.admin = os.getenv("CHAT_ADMIN", "")
        self.emails = json.loads(os.getenv("CHAT_EMAILS", "{}"))
        if (not isinstance(self.emails, dict) or (self.emails and not users)
                or any(not re.fullmatch(r"[^\s@<>]+@[^\s@<>]+\.[^\s@<>]+", email)
                       or email != email.lower() or not isinstance(owner, str) or not owner
                       for email, owner in self.emails.items())):
            raise ValueError("CHAT_EMAILS must map approved lowercase addresses to personal account IDs.")
        self.codes = {}
        self.sent = {}
        self.sessions = {}

    def ready(self):
        return bool(self.emails and self.sender_email and self.sender.is_file())

    def owner(self, authorization):
        if not authorization or not authorization.lower().startswith("bearer "):
            return None
        owner, expiry = self.sessions.get(digest(authorization[7:]), (None, 0))
        return owner if expiry > time.monotonic() else None

    def is_admin(self, authorization):
        token = self.users.get(self.admin)
        return bool(token and authorization and hmac.compare_digest(authorization.encode(), f"Bearer {token}".encode()))

    def issue(self, email):
        code = f"{secrets.randbelow(100_000_000):08}"
        self.codes[email] = [digest(code), time.monotonic() + 600, 5]
        return code

    async def deliver(self, email, code):
        try:
            config = load_json(self.sender)
            if config["email"] != self.sender_email:
                raise ValueError("Sender changed")
            await asyncio.to_thread(mail, config, email, code)
        except (OSError, ValueError, KeyError, smtplib.SMTPException):
            log.warning("SquadAI could not send a sign-in code. Check sender configuration.")

    def routes(self, app):
        async def admin(authorization: Annotated[str | None, Header()] = None):
            if not self.is_admin(authorization):
                raise HTTPException(403, "Se necesita el token de administración.")

        @app.get("/api/auth/options")
        async def options():
            return {"email": bool(self.emails), "delivery": self.ready()}

        @app.post("/api/auth/request", status_code=202)
        async def request_code(payload: Address, tasks: BackgroundTasks):
            if not self.ready():
                raise HTTPException(503, "El envío por correo aún no está configurado. Pide un código al administrador.")
            email = payload.email.lower()
            now = time.monotonic()
            if email in self.emails:
                sent = [t for t in self.sent.get(email, []) if now - t < 3600]
                if len(sent) < 5 and (not sent or now - sent[-1] >= 60):
                    self.sent[email] = [*sent, now]
                    tasks.add_task(self.deliver, email, self.issue(email))
            return {"accepted": True}

        @app.post("/api/auth/verify")
        async def verify(payload: Verification):
            email = payload.email.lower()
            record = self.codes.get(email)
            now = time.monotonic()
            if record and record[1] > now and record[2] > 0:
                record[2] -= 1
                if hmac.compare_digest(record[0], digest(payload.code)):
                    del self.codes[email]
                    token = secrets.token_urlsafe(32)
                    self.sessions = {key: v for key, v in self.sessions.items() if v[1] > now}
                    self.sessions[digest(token)] = (self.emails[email], now + 43200)
                    return {"token": token}
            raise HTTPException(400, "Código incorrecto, agotado o caducado. Solicita otro si lo necesitas.")

        @app.post("/api/auth/logout", status_code=204)
        async def logout(authorization: Annotated[str | None, Header()] = None):
            if authorization:
                self.sessions.pop(digest(authorization[7:]), None)
            return Response(status_code=204)

        @app.post("/api/admin/code", dependencies=[Depends(admin)])
        async def manual_code(payload: Address):
            email = payload.email.lower()
            if self.ready():
                raise HTTPException(403, "Usa el envío por correo.")
            if email not in self.emails:
                raise HTTPException(403, "Este correo no está en la lista de invitados.")
            return {"code": self.issue(email)}

        @app.put("/api/admin/sender", dependencies=[Depends(admin)], status_code=204)
        async def set_sender(payload: Sender):
            email = self.sender_email
            password = payload.password.get_secret_value().replace(" ", "")
            if not re.fullmatch(r"[a-z0-9.]+@gmail\.com", email) or not re.fullmatch(r"[a-zA-Z0-9]{16}", password):
                raise HTTPException(400, "Usa un Gmail dedicado y una contraseña de aplicación de 16 caracteres.")
            config = {"email": email, "password": password}
            try:
                await asyncio.to_thread(mail, config)
                private_write(self.sender, json.dumps(config))
            except (OSError, ValueError, smtplib.SMTPException):
                raise HTTPException(502, "No se pudo verificar y guardar el remitente. Revisa Gmail y su contraseña de aplicación.") from None
            return Response(status_code=204)
