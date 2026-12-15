"""SquadAI gateway: persistent chats, authenticated heartbeats and single-flight GPU scheduling."""

import asyncio
import hmac
import ipaddress
import json
import logging
import os
import secrets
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
from starlette.middleware.trustedhost import TrustedHostMiddleware
from pydantic import BaseModel, ConfigDict, Field, StrictBool, model_validator

try:
    from .access import Access
    from .catalog import catalog
    from .database import ChatNotFound, Database, OFFLINE_AFTER_SECONDS, PendingMessageError
except ImportError:
    from access import Access
    from catalog import catalog
    from database import ChatNotFound, Database, OFFLINE_AFTER_SECONDS, PendingMessageError

ROOT = Path(__file__).resolve().parents[1]
load_dotenv(ROOT / ".env")
log = logging.getLogger("uvicorn.error")
SYSTEM_PROMPT = (
    "You are SquadAI, a helpful general-purpose assistant. Reply in the user's language. "
    "Be clear and honest about uncertainty. You have no tools, web browsing, file access or PC control. "
    "Never claim to have searched, verified sources, run code or performed actions. "
    "For model identity, the application metadata is authoritative; do not guess hardware or model names."
)


class BodyLimitMiddleware:
    """Bound buffered API input, including requests without Content-Length."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http" or scope["method"] not in {"POST", "PUT", "PATCH"}:
            return await self.app(scope, receive, send)
        buffered = []
        size = 0
        while True:
            message = await receive()
            if message["type"] == "http.disconnect":
                return
            size += len(message.get("body", b""))
            if size > 262144:
                return await JSONResponse(status_code=413, content={"detail": "Request body exceeds 256 KiB."})(scope, receive, send)
            buffered.append(message)
            if not message.get("more_body", False):
                break

        async def replay():
            return buffered.pop(0) if buffered else await receive()

        await self.app(scope, replay, send)


ModelId = Annotated[str, Field(min_length=1, max_length=150, pattern=r"^[A-Za-z0-9][A-Za-z0-9_./:+-]*$")]
NodeId = Annotated[str, Field(pattern=r"^[A-Za-z0-9_.-]{1,80}$")]
Percent = Annotated[float, Field(ge=0, le=100)]
MemoryAmount = Annotated[int, Field(ge=0, le=2**31)]


class Metrics(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, allow_inf_nan=False)
    cpu: Percent | None = None
    gpu: Percent | None = None
    ram_used: MemoryAmount | None = None
    ram_total: MemoryAmount | None = None
    vram_used: MemoryAmount | None = None
    vram_total: MemoryAmount | None = None
    temperature: Annotated[int, Field(ge=-50, le=200)] | None = None
    loaded_model: Annotated[str, Field(min_length=1, max_length=150)] | None = None
    model_gpu: Percent | None = None
    disk_free_gib: MemoryAmount | None = None

    @model_validator(mode="after")
    def check_memory(self):
        for used, total in ((self.ram_used, self.ram_total), (self.vram_used, self.vram_total)):
            if (used is not None or total is not None) and (not total or used is None or used > total):
                raise ValueError("Invalid memory sample")
        return self


class NodeStatus(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    node_id: NodeId
    name: Annotated[str, Field(min_length=1, max_length=100)]
    gpu_model: Annotated[str, Field(min_length=1, max_length=100)]
    status: Literal["online", "in_game"]
    metrics: Metrics | None = None
    models: Annotated[list[ModelId], Field(min_length=1, max_length=32)] | None = None


class Heartbeat(NodeStatus):
    endpoint_url: Annotated[str, Field(min_length=1, max_length=300)]


class NodeResult(BaseModel):
    model_config = ConfigDict(extra="forbid")
    node_id: NodeId
    job_id: Annotated[str, Field(pattern=r"^[a-f0-9]{32}$")]
    content: Annotated[str | None, Field(max_length=32000)]
    truncated: bool = False
    completion_tokens: Annotated[int, Field(strict=True, ge=0, le=2048)] | None = None


class Sharing(BaseModel):
    model_config = ConfigDict(extra="forbid")
    enabled: StrictBool


class PairClaim(BaseModel):
    code: Annotated[str, Field(pattern=r"^[a-f0-9]{16}$")]


class MessageInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    content: Annotated[str | None, Field(max_length=32000)] = None
    retry: bool = False
    node_id: NodeId | None = None
    model: ModelId | None = None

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
    registry_setting = os.getenv("NODE_CREDENTIALS_FILE", "").strip()
    registry_path = Path(registry_setting) if registry_setting else None
    if registry_path is not None and not registry_path.is_absolute():
        registry_path = ROOT / registry_path
    chat_token = os.getenv("CHAT_AUTH_TOKEN", "") if chat_token is None else chat_token
    users = json.loads(os.getenv("CHAT_USERS", "{}"))
    if (not isinstance(users, dict) or any(not isinstance(name, str) or not name
            or not isinstance(token, str) or len(token) < 32 for name, token in users.items())
            or len(set(users.values())) != len(users)):
        raise ValueError("CHAT_USERS must map unique user names to distinct tokens of at least 32 characters.")
    if users and chat_token:
        raise ValueError("Use either CHAT_USERS or CHAT_AUTH_TOKEN, not both.")
    allowed_hosts = (os.getenv("ALLOWED_NODE_HOSTS", "").split(",") if allowed_hosts is None else allowed_hosts)
    allowed_hosts = {str(ipaddress.ip_address(host.strip())) for host in allowed_hosts if host.strip()}
    model_override = os.getenv("LLM_MODEL", "").strip()
    upstream_key = os.getenv("LLM_API_KEY", "")
    inference_timeout = float(os.getenv("INFERENCE_TIMEOUT_SECONDS", "180"))
    max_history_chars = int(os.getenv("MAX_HISTORY_CHARS", "120000"))
    max_tokens = int(os.getenv("MAX_OUTPUT_TOKENS", "2048"))
    context_tokens = int(os.getenv("CONTEXT_TOKENS", "0"))
    reasoning = os.getenv("LLM_REASONING_EFFORT", "").strip()
    if (inference_timeout <= 0 or max_history_chars <= 0 or max_tokens <= 0
            or context_tokens < 0 or (context_tokens and context_tokens <= max_tokens)):
        raise ValueError("Invalid inference limits.")

    @asynccontextmanager
    async def lifespan(app):
        if not worker_token and registry_path is None:
            raise RuntimeError("AUTH_TOKEN must be configured before starting the gateway.")
        if not allowed_hosts:
            raise RuntimeError("ALLOWED_NODE_HOSTS must contain the IP addresses of the GPU workers.")
        if not chat_token and not users:
            log.warning("CHAT_AUTH_TOKEN is unset; anyone with network access can use the chat API.")
        await asyncio.to_thread(db.initialize)
        app.state.chat_locks = set()
        app.state.reservations = {}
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
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=os.getenv("ALLOWED_HTTP_HOSTS", "*").split(","))
    app.add_middleware(BodyLimitMiddleware)

    access = Access(path, users)
    access.routes(app)

    async def require_chat_access(authorization: Annotated[str | None, Header()] = None):
        if users:
            owner = access.owner(authorization)
            if owner:
                return owner
            for name, token in users.items():
                if authenticate(token, authorization):
                    return name
            raise HTTPException(401, "A valid personal access token is required.", headers={"WWW-Authenticate": "Bearer"})
        if chat_token and not authenticate(chat_token, authorization):
            raise HTTPException(401, "A valid chat access token is required.", headers={"WWW-Authenticate": "Bearer"})
        return "local"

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

    async def read_registry():
        if registry_path is None:
            raise HTTPException(403, "Individual node credentials are required.")
        try:
            raw = await asyncio.to_thread(registry_path.read_text, encoding="utf-8")
            registry = json.loads(raw)
            if (not isinstance(registry, dict) or any(not isinstance(value, dict)
                    or not isinstance(value.get("token"), str) or len(value["token"]) < 32
                    or not isinstance(value.get("endpoint_url"), str) for value in registry.values())):
                raise ValueError("Invalid node credential registry")
            return registry
        except (OSError, ValueError):
            raise HTTPException(503, "Node admission registry is unavailable.") from None

    async def require_node(node_id, authorization):
        credential = (await read_registry()).get(node_id)
        if credential is None or not authenticate(credential["token"], authorization):
            raise HTTPException(401, "Invalid node credential.", headers={"WWW-Authenticate": "Bearer"})
        return credential["endpoint_url"]

    # Keep only the latest authenticated sample. Never write hardware activity to disk.
    samples = {}

    async def record_node(payload, endpoint):
        key = payload.node_id
        node = await asyncio.to_thread(db.heartbeat, {**payload.model_dump(exclude={"metrics", "models"}), "endpoint_url": endpoint})
        now = time.monotonic()
        since, last, _, _ = samples.get(key, (now, now, None, None))
        samples[key] = (since if now - last <= OFFLINE_AFTER_SECONDS else now, now, payload.metrics, payload.models)
        return node

    def shared_models(key):
        # Older workers accept only the gateway's original default.
        models = samples[key][3] if key in samples else None
        return models if models is not None else ([model_override] if model_override else [])

    @app.post("/api/nodes/heartbeat")
    async def heartbeat(payload: Heartbeat, authorization: Annotated[str | None, Header()] = None):
        if registry_path is not None:
            endpoint = await require_node(payload.node_id, authorization)
            if validate_endpoint(payload.endpoint_url, allowed_hosts) != endpoint:
                raise HTTPException(403, "This credential is not authorized for that inference endpoint.")
        elif not authenticate(worker_token, authorization):
            raise HTTPException(401, "Invalid worker token.", headers={"WWW-Authenticate": "Bearer"})
        node = await record_node(payload, validate_endpoint(payload.endpoint_url, allowed_hosts))
        node["busy"] = payload.node_id in app.state.reservations
        return node

    # One gateway process and one reservation per node. A restart discards pending jobs.
    jobs = {}
    waiting = {}

    async def require_remote(node_id, authorization):
        if await require_node(node_id, authorization) != f"pull://{node_id}":
            raise HTTPException(403, "This credential cannot collect remote jobs.")
        if not model_override or not (users or chat_token):
            raise HTTPException(503, "Remote nodes require a default model and authenticated chats.")

    @app.post("/api/nodes/poll")
    async def poll(payload: NodeStatus, authorization: Annotated[str | None, Header()] = None):
        key = payload.node_id
        await require_remote(key, authorization)
        await record_node(payload, f"pull://{key}")
        if payload.status != "online":
            if key in waiting:
                waiting[key].set()
            job = jobs.get(key)
            if job and not job["claimed"] and not job["reply"].done():
                job["reply"].set_result(None)
                job["claimed"] = True
            return Response(status_code=204)
        if key in waiting:
            raise HTTPException(409, "A poll is already active for this device.")
        event = waiting[key] = asyncio.Event()
        try:
            if key not in jobs or jobs[key]["claimed"]:
                try:
                    await asyncio.wait_for(event.wait(), timeout=2 if key in jobs else 7)
                except TimeoutError:
                    return Response(status_code=204)
            # The invitation may have been revoked during the wait.
            try:
                await require_remote(key, authorization)
            except HTTPException:
                job = jobs.get(key)
                if job and not job["claimed"] and not job["reply"].done():
                    job["reply"].set_result(None)
                raise
            job = jobs.get(key)
            if not job or job["claimed"] or job["reply"].done():
                return Response(status_code=204)
            job["claimed"] = True
            return job["request"]
        finally:
            del waiting[key]

    @app.post("/api/nodes/result", status_code=204)
    async def result(payload: NodeResult, authorization: Annotated[str | None, Header()] = None):
        await require_remote(payload.node_id, authorization)
        job = jobs.get(payload.node_id)
        if (not job or not job["claimed"] or payload.job_id != job["request"]["job_id"]
                or job["reply"].done()):
            raise HTTPException(409, "This job is no longer active.")
        job["reply"].set_result(payload)
        return Response(status_code=204)

    async def remote_completion(key, body):
        reply = asyncio.get_running_loop().create_future()
        jobs[key] = {"request": {"job_id": secrets.token_hex(16), **body}, "reply": reply, "claimed": False}
        try:
            if key in waiting:
                waiting[key].set()
            done, _ = await asyncio.wait([reply], timeout=15)
            if not done and not jobs[key]["claimed"]:
                raise HTTPException(503, "Remote node disconnected before accepting the message. Retry shortly.")
            answer = await reply
            if not answer or not answer.content or not answer.content.strip():
                raise HTTPException(502, "Remote node could not generate a reply.")
            return answer.content, answer.truncated, answer.completion_tokens
        finally:
            del jobs[key]

    pair_users = set(os.environ.get("PAIR_USERS", "").split(","))
    pairing = {}

    def may_pair(owner):
        return bool(registry_path and users and owner in pair_users and os.name == "posix")

    @app.post("/api/pair/code")
    async def pair_code(owner: str = Depends(require_chat_access)):
        if not may_pair(owner):
            raise HTTPException(403, "PC enrollment is disabled for this account.")
        code = secrets.token_hex(8)
        pairing[owner] = (code, time.monotonic() + 300)
        return {"code": code}

    @app.post("/api/pair/claim")
    async def pair_claim(payload: PairClaim):
        for owner, (code, expiry) in pairing.items():
            if hmac.compare_digest(code, payload.code) and expiry > time.monotonic() and may_pair(owner):
                from approve_node import issue_remote
                del pairing[owner]
                try:
                    return await asyncio.to_thread(issue_remote, "pc-" + secrets.token_hex(8), registry_path, owner=owner)
                except (ValueError, KeyError, TypeError, AttributeError, OSError):
                    raise HTTPException(503, "Enrollment unavailable. Check device limit and registry.") from None
        raise HTTPException(403, "Invalid or expired pairing code.")

    async def owned_ids(owner):
        if registry_path and users:
            registry = await read_registry()
            return {key for key, entry in registry.items() if entry.get("owner") == owner}
        if not registry_path and not users and not chat_token and os.getenv("SQUADAI_LOCAL_TRIAL") == "1":
            return {os.environ["NODE_ID"]}
        return set()

    @app.put("/api/nodes/{node_id}/sharing", status_code=204)
    async def share(node_id: str, payload: Sharing, owner: str = Depends(require_chat_access)):
        if node_id not in await owned_ids(owner):
            raise HTTPException(403, "Only the owner can change sharing.")
        async with app.state.scheduler_lock:
            if not await asyncio.to_thread(db.set_sharing, node_id, payload.enabled):
                raise HTTPException(404, "Node not registered yet.")
        return Response(status_code=204)

    @app.get("/api/nodes")
    async def list_nodes(request: Request, owner: str = Depends(require_chat_access)):
        owned = await owned_ids(owner)
        nodes = await asyncio.to_thread(db.list_nodes)
        for node in nodes:
            node["can_control"] = node["node_id"] in owned
            key = node["node_id"]
            task = request.app.state.reservations.get(key)
            node["busy"] = task is not None
            node["active_chat"] = task[1] if task and task[0] == owner else None
            node["elapsed"] = int(time.monotonic() - task[2]) if task else None
            node["claimed"] = bool(task and (key not in jobs or jobs[key]["claimed"]))
            node["models"] = shared_models(key) if node["status"] != "offline" else []
            node["active_model"] = task[3] if task else None
            since, last, metrics, _ = samples.get(key, (0, 0, None, None))
            live = node["status"] != "offline" and last and time.monotonic() - last <= OFFLINE_AFTER_SECONDS
            node["connected_seconds"] = int(time.monotonic() - since) if live else None
            visible = live and (task or (node["sharing"] and node["status"] == "online"))
            node["metrics"] = metrics.model_dump(exclude={"disk_free_gib"}) if metrics and visible else None
            if node["can_control"] and live and metrics:
                node["disk_free_gib"] = metrics.disk_free_gib
        return nodes

    catalog_lock = asyncio.Lock()
    cached_catalog = None
    expires = 0

    @app.get("/api/models", dependencies=[Depends(require_chat_access)])
    async def model_catalog():
        nonlocal expires, cached_catalog
        async with catalog_lock:
            if time.monotonic() >= expires:
                fresh = await asyncio.to_thread(catalog)
                if fresh["checked"] or not cached_catalog:
                    cached_catalog = fresh
                expires = time.monotonic() + (3600 if fresh["checked"] else 300)
            return cached_catalog

    @app.get("/api/runtime")
    async def runtime(owner: str = Depends(require_chat_access), authorization: Annotated[str | None, Header()] = None):
        return {"configured_model": model_override or None, "context_tokens": context_tokens or None,
                "max_output_tokens": max_tokens, "tools": [], "streaming": False, "can_pair": may_pair(owner),
                "sender": access.sender_email if access.is_admin(authorization) else None,
                "delivery": access.ready()}

    @app.get("/api/chats", dependencies=[Depends(require_chat_access)])
    async def list_chats(owner: str = Depends(require_chat_access)):
        return await asyncio.to_thread(db.list_chats, owner)

    @app.post("/api/chats", status_code=201, dependencies=[Depends(require_chat_access)])
    async def create_chat(owner: str = Depends(require_chat_access)):
        return await asyncio.to_thread(db.create_chat, owner)

    @app.delete("/api/chats/{chat_id}", status_code=204, dependencies=[Depends(require_chat_access)])
    async def delete_chat(chat_id: str, request: Request, owner: str = Depends(require_chat_access)):
        await asyncio.to_thread(db.get_chat_model, chat_id, owner)
        locks = request.app.state.chat_locks
        if chat_id in locks:
            raise HTTPException(409, "This chat is processing a message.")
        locks.add(chat_id)
        try:
            await asyncio.to_thread(db.delete_chat, chat_id, owner)
        finally:
            locks.discard(chat_id)
        return Response(status_code=204)

    @app.get("/api/chats/{chat_id}/messages", dependencies=[Depends(require_chat_access)])
    async def messages(chat_id: str, owner: str = Depends(require_chat_access)):
        return await asyncio.to_thread(db.get_messages, chat_id, owner)

    async def reserve_node(state, owner, chat_id, node_id, model):
        async with state.scheduler_lock:
            nodes = await asyncio.to_thread(db.list_nodes)
            if node_id is not None:
                nodes = [n for n in nodes if n["node_id"] == node_id]
            online = [n for n in nodes if n["status"] == "online" and n["sharing"]]
            if model and online:
                online = [n for n in online if not (offered := shared_models(n["node_id"])) or model in offered]
                if not online:
                    raise HTTPException(503, "El modelo elegido no está disponible en ese equipo o red. Cambia de modelo o de PC y reintenta.")
            available = [n for n in online if n["node_id"] not in state.reservations
                         and n["endpoint_url"] not in state.reserved_endpoints]
            if not available:
                if node_id is not None:
                    reason = "ocupado" if online else "en pausa o sin conexión"
                    raise HTTPException(503, f"El equipo elegido está {reason}. Espera o elige otro y pulsa Reintentar.")
                message = ("All online GPUs are currently processing requests. Retry shortly." if online else
                           "All GPUs are paused, In Game or Offline. Retry when a node is Online.")
                raise HTTPException(503, message, headers={"Retry-After": "10"})
            node = min(available, key=lambda n: (state.last_assigned.get(n["node_id"], 0), n["node_id"]))
            state.reservations[node["node_id"]] = (owner, chat_id, time.monotonic(), model)
            state.reserved_endpoints.add(node["endpoint_url"])
            state.last_assigned[node["node_id"]] = time.monotonic()
            return node

    async def infer(state, node, history, pinned_model):
        remote = node["endpoint_url"] == f"pull://{node['node_id']}"
        client = state.client
        try:
            async with asyncio.timeout(inference_timeout):
                if remote:
                    models = shared_models(node["node_id"])
                else:
                    base = validate_endpoint(node["endpoint_url"], allowed_hosts)
                    response = await client.get(f"{base}/v1/models")
                    response.raise_for_status()
                    models = [item["id"] for item in response.json().get("data", [])
                              if isinstance(item, dict) and isinstance(item.get("id"), str) and item["id"]]
                model = pinned_model or model_override or next(iter(models), None)
                if not model or model not in models:
                    raise HTTPException(503, "The model required by this chat is not available on the selected node. No model was substituted.")
                messages = [{"role": "system", "content": SYSTEM_PROMPT}]
                messages.extend({"role": m["role"], "content": m["content"]} for m in history)
                # shortcut: conservative UTF-8 byte budget for Qwen ChatML; use its exact tokenizer for larger contexts.
                if context_tokens and sum(len(m["content"].encode("utf-8")) + 64 for m in messages) + max_tokens > context_tokens:
                    raise HTTPException(413, "This chat exceeds the conservative context budget. Start a new chat; no history was silently removed.")
                body = {"model": model, "messages": messages, "stream": False, "max_tokens": max_tokens,
                        **({"reasoning_effort": reasoning} if reasoning and
                           (model == model_override or model.startswith("squadai-qwen3.5:")) else {})}
                if remote:
                    content, truncated, tokens = await remote_completion(node["node_id"], body)
                else:
                    response = await client.post(f"{base}/v1/chat/completions", json=body)
                    response.raise_for_status()
                    result = response.json()
                    if result.get("model", model) != model:
                        raise ValueError("The inference server returned a different model identifier.")
                    usage = result.get("usage")
                    tokens = usage.get("completion_tokens") if isinstance(usage, dict) else None
                    choice = result["choices"][0]
                    content = choice["message"]["content"]
                    if not isinstance(content, str) or not content.strip():
                        raise ValueError("The inference server returned an empty or unsupported response.")
                    truncated = choice.get("finish_reason") == "length"
                if truncated:
                    content += "\n\n[SquadAI: output limit reached; ask to continue.]"
                return content, model, tokens if type(tokens) is int and 0 <= tokens <= max_tokens else None
        except (TimeoutError, httpx.TimeoutException):
            log.warning("Inference timed out on node %s.", node["node_id"])
            raise HTTPException(504, "The GPU did not respond before the inference timeout.") from None
        except (httpx.HTTPError, ValueError, KeyError, IndexError, TypeError, AttributeError) as exc:
            log.warning("Inference failed on node %s (%s).", node["node_id"], type(exc).__name__)
            raise HTTPException(502, "The GPU inference server could not return a valid reply.") from None

    @app.post("/api/chats/{chat_id}/message", dependencies=[Depends(require_chat_access)])
    async def send_message(chat_id: str, payload: MessageInput, request: Request,
                           owner: str = Depends(require_chat_access)):
        state = request.app.state
        previous = await asyncio.to_thread(db.get_chat_model, chat_id, owner)
        if chat_id in state.chat_locks:
            raise HTTPException(409, "This chat is already processing a message.")
        state.chat_locks.add(chat_id)
        node = None
        try:
            selected = payload.model or previous or model_override or None
            user_message, history, target = await asyncio.to_thread(
                db.prepare_message, chat_id, payload.content, payload.retry, owner,
                payload.node_id if "node_id" in payload.model_fields_set else ..., selected)
            if sum(len(m["content"]) for m in history) > max_history_chars:
                raise HTTPException(413, "Conversation history exceeds the configured limit. Start a new chat.")
            node = await reserve_node(state, owner, chat_id, target, selected)
            started = time.monotonic()
            content, model, tokens = await infer(state, node, history, selected)
            assistant = await asyncio.to_thread(db.save_assistant, chat_id, content, node, model,
                                                owner, tokens, time.monotonic() - started)
            return {"user_message": user_message, "assistant_message": assistant}
        finally:
            if node is not None:
                state.reservations.pop(node["node_id"], None)
                state.reserved_endpoints.discard(node["endpoint_url"])
            state.chat_locks.discard(chat_id)

    # API routes must be registered before the catch-all static mount.
    app.mount("/", StaticFiles(directory=ROOT / "web", html=True), name="web")
    return app


app = create_app()
