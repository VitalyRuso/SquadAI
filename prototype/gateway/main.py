"""SquadAI gateway: persistent chats, authenticated heartbeats and single-flight GPU scheduling."""

import asyncio
import hmac
import ipaddress
import logging
import os
import time
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Annotated, Literal
from urllib.parse import urlsplit

import httpx
from dotenv import load_dotenv
from fastapi import Depends, FastAPI, Header, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ConfigDict, Field, model_validator

try:
    from .database import ChatNotFound, Database, PendingMessageError
except ImportError:
    from database import ChatNotFound, Database, PendingMessageError

ROOT = Path(__file__).resolve().parents[1]
load_dotenv(ROOT / ".env")
log = logging.getLogger("uvicorn.error")


class Heartbeat(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    node_id: Annotated[str, Field(min_length=1, max_length=80, pattern=r"^[A-Za-z0-9_.-]+$")]
    name: Annotated[str, Field(min_length=1, max_length=100)]
    gpu_model: Annotated[str, Field(min_length=1, max_length=100)]
    endpoint_url: Annotated[str, Field(min_length=1, max_length=300)]
    status: Literal["online", "in_game"]


class MessageInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    content: Annotated[str | None, Field(max_length=32000)] = None
    retry: bool = False

    @model_validator(mode="after")
    def validate_turn(self):
        if self.retry and self.content is not None:
            raise ValueError("A retry must not include content.")
        if not self.retry and (self.content is None or not self.content.strip()):
            raise ValueError("Message content must not be empty.")
        if self.content is not None:
            self.content = self.content.strip()
        return self


def authenticate(expected, authorization):
    if not expected or not authorization:
        return False
    scheme, _, supplied = authorization.partition(" ")
    return scheme.lower() == "bearer" and hmac.compare_digest(supplied.encode(), expected.encode())


def validate_endpoint(value, allowed_hosts):
    """Require an explicit HTTP origin; hosts must be configured by the operator."""
    try:
        parsed = urlsplit(value)
        host = parsed.hostname
        port = parsed.port
        if (parsed.scheme not in {"http", "https"} or not host or parsed.username is not None
                or parsed.password is not None or parsed.path not in {"", "/"}
                or parsed.query or parsed.fragment or port is None or port == 0
                or any(c.isspace() or c == "\\" for c in value)):
            raise ValueError
        address = ipaddress.ip_address(host)
        if address.is_unspecified or address.is_multicast or address.is_link_local:
            raise ValueError
    except (ValueError, UnicodeError):
        raise HTTPException(422, "Node endpoint must be an HTTP(S) origin with an explicit IP address and port.")
    if str(address) not in allowed_hosts:
        raise HTTPException(403, "Node endpoint IP is not in ALLOWED_NODE_HOSTS.")
    canonical_host = f"[{address}]" if address.version == 6 else str(address)
    return f"{parsed.scheme}://{canonical_host}:{port}"


def create_app(database_path=None, worker_token=None, chat_token=None, allowed_hosts=None,
               upstream_transport=None):
    path = database_path or os.getenv("DATABASE_PATH") or ROOT / "data" / "squadai.sqlite3"
    path = Path(path)
    if not path.is_absolute():
        path = ROOT / path
    db = Database(path)
    worker_token = os.getenv("AUTH_TOKEN", "") if worker_token is None else worker_token
    chat_token = os.getenv("CHAT_AUTH_TOKEN", "") if chat_token is None else chat_token
    allowed_hosts = (os.getenv("ALLOWED_NODE_HOSTS", "").split(",") if allowed_hosts is None else allowed_hosts)
    allowed_hosts = {str(ipaddress.ip_address(host.strip())) for host in allowed_hosts if host.strip()}
    model_override = os.getenv("LLM_MODEL", "").strip()
    upstream_key = os.getenv("LLM_API_KEY", "")
    inference_timeout = float(os.getenv("INFERENCE_TIMEOUT_SECONDS", "180"))
    max_history_chars = int(os.getenv("MAX_HISTORY_CHARS", "120000"))
    max_tokens = int(os.getenv("MAX_OUTPUT_TOKENS", "2048"))
    if inference_timeout <= 0 or max_history_chars < 32000 or max_tokens <= 0:
        raise ValueError("Invalid inference limits.")

    @asynccontextmanager
    async def lifespan(app):
        if not worker_token:
            raise RuntimeError("AUTH_TOKEN must be configured before starting the gateway.")
        if not allowed_hosts:
            raise RuntimeError("ALLOWED_NODE_HOSTS must contain the IP addresses of the GPU workers.")
        if not chat_token:
            log.warning("CHAT_AUTH_TOKEN is unset; anyone with network access can use the chat API.")
        await asyncio.to_thread(db.initialize)
        app.state.chat_locks = set()
        app.state.reservations = set()
        app.state.reserved_endpoints = set()
        app.state.last_assigned = {}
        app.state.scheduler_lock = asyncio.Lock()
        app.state.client = httpx.AsyncClient(
            timeout=httpx.Timeout(inference_timeout, connect=5.0),
            limits=httpx.Limits(max_connections=32, max_keepalive_connections=8),
            follow_redirects=False, trust_env=False, transport=upstream_transport,
            headers={"Authorization": f"Bearer {upstream_key}"} if upstream_key else {},
        )
        log.info("SquadAI gateway initialized with SQLite persistence.")
        try:
            yield
        finally:
            await app.state.client.aclose()

    app = FastAPI(title="SquadAI", version="0.1.0", lifespan=lifespan,
                  docs_url=None, redoc_url=None, openapi_url=None)

    async def require_worker(authorization: Annotated[str | None, Header()] = None):
        if not authenticate(worker_token, authorization):
            raise HTTPException(401, "Invalid worker token.", headers={"WWW-Authenticate": "Bearer"})

    async def require_chat_access(authorization: Annotated[str | None, Header()] = None):
        if chat_token and not authenticate(chat_token, authorization):
            raise HTTPException(401, "A valid chat access token is required.", headers={"WWW-Authenticate": "Bearer"})

    @app.middleware("http")
    async def security_headers(request, call_next):
        response = await call_next(request)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["Content-Security-Policy"] = ("default-src 'self'; script-src 'self'; style-src 'self'; "
                                                        "object-src 'none'; base-uri 'none'; frame-ancestors 'none'")
        if request.url.path.startswith("/api/"):
            response.headers["Cache-Control"] = "no-store"
        return response

    @app.exception_handler(ChatNotFound)
    async def missing_chat(request, exc):
        return JSONResponse(status_code=404, content={"detail": "Chat not found."})

    @app.exception_handler(PendingMessageError)
    async def pending_turn(request, exc):
        return JSONResponse(status_code=409, content={"detail": str(exc)})

    @app.exception_handler(RequestValidationError)
    async def invalid_input(request, exc):
        errors = [{"field": ".".join(map(str, e["loc"])), "message": e["msg"]} for e in exc.errors()]
        return JSONResponse(status_code=422, content={"detail": "Invalid request.", "errors": errors})

    @app.post("/api/nodes/heartbeat", dependencies=[Depends(require_worker)])
    async def heartbeat(payload: Heartbeat):
        data = payload.model_dump()
        data["endpoint_url"] = validate_endpoint(data["endpoint_url"], allowed_hosts)
        return await asyncio.to_thread(db.heartbeat, data)

    @app.get("/api/nodes", dependencies=[Depends(require_chat_access)])
    async def list_nodes(request: Request):
        nodes = await asyncio.to_thread(db.list_nodes)
        for node in nodes:
            node["busy"] = (node["node_id"] in request.app.state.reservations or
                            node["endpoint_url"] in request.app.state.reserved_endpoints)
        return nodes

    @app.get("/api/chats", dependencies=[Depends(require_chat_access)])
    async def list_chats():
        return await asyncio.to_thread(db.list_chats)

    @app.post("/api/chats", status_code=201, dependencies=[Depends(require_chat_access)])
    async def create_chat():
        return await asyncio.to_thread(db.create_chat)

    @app.delete("/api/chats/{chat_id}", status_code=204, dependencies=[Depends(require_chat_access)])
    async def delete_chat(chat_id: str, request: Request):
        locks = request.app.state.chat_locks
        if chat_id in locks:
            raise HTTPException(409, "This chat is processing a message.")
        locks.add(chat_id)
        try:
            await asyncio.to_thread(db.delete_chat, chat_id)
        finally:
            locks.discard(chat_id)
        return Response(status_code=204)

    @app.get("/api/chats/{chat_id}/messages", dependencies=[Depends(require_chat_access)])
    async def messages(chat_id: str):
        return await asyncio.to_thread(db.get_messages, chat_id)

    async def reserve_node(state):
        async with state.scheduler_lock:
            nodes = await asyncio.to_thread(db.list_nodes)
            online = [n for n in nodes if n["status"] == "online"]
            available = [n for n in online if n["node_id"] not in state.reservations
                         and n["endpoint_url"] not in state.reserved_endpoints]
            if not available:
                message = ("All online GPUs are currently processing requests. Retry shortly." if online else
                           "All GPUs are currently In Game or Offline. Retry when a node is Online.")
                raise HTTPException(503, message, headers={"Retry-After": "10"})
            node = min(available, key=lambda n: (state.last_assigned.get(n["node_id"], 0), n["node_id"]))
            state.reservations.add(node["node_id"])
            state.reserved_endpoints.add(node["endpoint_url"])
            state.last_assigned[node["node_id"]] = time.monotonic()
            return node

    async def infer(state, node, history):
        base = validate_endpoint(node["endpoint_url"], allowed_hosts)
        client = state.client
        try:
            async with asyncio.timeout(inference_timeout):
                model = model_override
                if not model:
                    response = await client.get(f"{base}/v1/models")
                    response.raise_for_status()
                    models = response.json().get("data", [])
                    model = next((item["id"] for item in models if isinstance(item, dict)
                                  and isinstance(item.get("id"), str) and item["id"]), None)
                    if not model:
                        raise ValueError("No model is advertised by the inference server.")
                response = await client.post(f"{base}/v1/chat/completions", json={
                    "model": model, "messages": [{"role": m["role"], "content": m["content"]} for m in history],
                    "stream": False, "max_tokens": max_tokens,
                })
                response.raise_for_status()
                content = response.json()["choices"][0]["message"]["content"]
                if not isinstance(content, str) or not content.strip():
                    raise ValueError("The inference server returned an empty or unsupported response.")
                return content
        except (TimeoutError, httpx.TimeoutException):
            log.warning("Inference timed out on node %s.", node["node_id"])
            raise HTTPException(504, "The GPU did not respond before the inference timeout.") from None
        except (httpx.HTTPError, ValueError, KeyError, IndexError, TypeError, AttributeError) as exc:
            log.warning("Inference failed on node %s (%s).", node["node_id"], type(exc).__name__)
            raise HTTPException(502, "The GPU inference server could not return a valid reply.") from None

    @app.post("/api/chats/{chat_id}/message", dependencies=[Depends(require_chat_access)])
    async def send_message(chat_id: str, payload: MessageInput, request: Request):
        state = request.app.state
        if chat_id in state.chat_locks:
            raise HTTPException(409, "This chat is already processing a message.")
        state.chat_locks.add(chat_id)
        node = None
        try:
            user_message, history = await asyncio.to_thread(db.prepare_message, chat_id, payload.content, payload.retry)
            if sum(len(m["content"]) for m in history) > max_history_chars:
                raise HTTPException(413, "Conversation history exceeds the configured limit. Start a new chat.")
            node = await reserve_node(state)
            content = await infer(state, node, history)
            assistant = await asyncio.to_thread(db.save_assistant, chat_id, content, node["name"])
            return {"user_message": user_message, "assistant_message": assistant}
        finally:
            if node is not None:
                state.reservations.discard(node["node_id"])
                state.reserved_endpoints.discard(node["endpoint_url"])
            state.chat_locks.discard(chat_id)

    # API routes must be registered before the catch-all static mount.
    app.mount("/", StaticFiles(directory=ROOT / "web", html=True), name="web")
    return app


app = create_app()
