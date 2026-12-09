"""SQLite persistence. Every operation owns its connection and transaction."""

import sqlite3
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path
from uuid import uuid4


OFFLINE_AFTER_SECONDS = 30


def utc_now():
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds")


class ChatNotFound(Exception):
    pass


class PendingMessageError(Exception):
    pass


class Database:
    def __init__(self, path):
        self.path = Path(path).resolve()

    @contextmanager
    def connect(self):
        connection = sqlite3.connect(self.path, timeout=5)
        connection.row_factory = sqlite3.Row
        try:
            connection.execute("PRAGMA foreign_keys = ON")
            connection.execute("PRAGMA busy_timeout = 5000")
            with connection:
                yield connection
        finally:
            connection.close()

    def initialize(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.connect() as db:
            db.execute("PRAGMA journal_mode = WAL")
            db.executescript("""
                CREATE TABLE IF NOT EXISTS chats (
                    id TEXT PRIMARY KEY,
                    title TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS messages (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    chat_id TEXT NOT NULL REFERENCES chats(id) ON DELETE CASCADE,
                    role TEXT NOT NULL CHECK (role IN ('user', 'assistant')),
                    content TEXT NOT NULL,
                    node_name TEXT,
                    created_at TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS messages_chat_id_idx ON messages(chat_id, id);
                CREATE TABLE IF NOT EXISTS nodes (
                    node_id TEXT PRIMARY KEY,
                    name TEXT NOT NULL,
                    gpu_model TEXT NOT NULL,
                    endpoint_url TEXT NOT NULL,
                    status TEXT NOT NULL CHECK (status IN ('online', 'in_game')),
                    last_seen TEXT NOT NULL
                );
            """)

    def create_chat(self):
        chat = {"id": str(uuid4()), "title": "New chat", "created_at": utc_now()}
        with self.connect() as db:
            db.execute("INSERT INTO chats(id, title, created_at) VALUES (:id, :title, :created_at)", chat)
        return chat

    def list_chats(self):
        with self.connect() as db:
            return [dict(row) for row in db.execute(
                """SELECT c.* FROM chats c ORDER BY COALESCE(
                    (SELECT MAX(m.created_at) FROM messages m WHERE m.chat_id = c.id),
                    c.created_at) DESC, c.id""")]

    def delete_chat(self, chat_id):
        with self.connect() as db:
            if not db.execute("DELETE FROM chats WHERE id = ?", (chat_id,)).rowcount:
                raise ChatNotFound

    @staticmethod
    def require_chat(db, chat_id):
        if db.execute("SELECT 1 FROM chats WHERE id = ?", (chat_id,)).fetchone() is None:
            raise ChatNotFound

    def get_messages(self, chat_id):
        with self.connect() as db:
            db.execute("BEGIN")
            self.require_chat(db, chat_id)
            return [dict(row) for row in db.execute(
                "SELECT * FROM messages WHERE chat_id = ? ORDER BY id", (chat_id,))]

    @staticmethod
    def insert_message(db, chat_id, role, content, node_name=None):
        message = {"chat_id": chat_id, "role": role, "content": content,
                   "node_name": node_name, "created_at": utc_now()}
        cursor = db.execute("""INSERT INTO messages(chat_id, role, content, node_name, created_at)
            VALUES (:chat_id, :role, :content, :node_name, :created_at)""", message)
        return {"id": cursor.lastrowid, **message}

    def prepare_message(self, chat_id, content, retry):
        """Save a new user turn or reuse an unanswered turn, returning a stable history."""
        with self.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            self.require_chat(db, chat_id)
            history = [dict(row) for row in db.execute(
                "SELECT * FROM messages WHERE chat_id = ? ORDER BY id", (chat_id,))]
            if retry:
                if not history or history[-1]["role"] != "user":
                    raise PendingMessageError("There is no unanswered message to retry.")
                return history[-1], history
            if history and history[-1]["role"] == "user":
                raise PendingMessageError("Retry the unanswered message before sending a new one.")
            message = self.insert_message(db, chat_id, "user", content)
            if not history:
                title = " ".join(content.split())
                if len(title) > 48:
                    title = title[:47].rstrip() + "…"
                db.execute("UPDATE chats SET title = ? WHERE id = ?", (title, chat_id))
            history.append(message)
            return message, history

    def save_assistant(self, chat_id, content, node_name):
        with self.connect() as db:
            self.require_chat(db, chat_id)
            return self.insert_message(db, chat_id, "assistant", content, node_name)

    def heartbeat(self, node):
        record = {**node, "last_seen": utc_now()}
        with self.connect() as db:
            db.execute("""INSERT INTO nodes(node_id, name, gpu_model, endpoint_url, status, last_seen)
                VALUES (:node_id, :name, :gpu_model, :endpoint_url, :status, :last_seen)
                ON CONFLICT(node_id) DO UPDATE SET name=excluded.name, gpu_model=excluded.gpu_model,
                endpoint_url=excluded.endpoint_url, status=excluded.status, last_seen=excluded.last_seen""", record)
        return record

    def list_nodes(self):
        cutoff = datetime.now(timezone.utc) - timedelta(seconds=OFFLINE_AFTER_SECONDS)
        with self.connect() as db:
            nodes = [dict(row) for row in db.execute("SELECT * FROM nodes ORDER BY name, node_id")]
        for node in nodes:
            if datetime.fromisoformat(node["last_seen"]) < cutoff:
                node["status"] = "offline"
        return nodes
