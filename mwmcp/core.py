#!/usr/bin/env python3
"""
mwmcp.core - Núcleo compartido para WhatsApp Gateway
=====================================================
Módulo base reutilizable: cliente WhatsApp, captura de mensajes,
persistencia en SQLite, resolución LID→PN.
"""
import asyncio
import logging
import os
import sqlite3
import sys
from datetime import datetime, timezone
from typing import Optional, Callable, Awaitable, List, Dict, Any

from neonize.aioze.client import NewAClient
from neonize.aioze.events import (
    ConnectedEv,
    PairStatusEv,
    MessageEv,
    OfflineSyncCompletedEv,
)
from neonize.utils import log as neonize_log
from neonize.utils.jid import build_jid

# Configuración por defecto - usa paths relativos al directorio de trabajo actual
# Permite override con variables de entorno NEONIZE_DB / INBOX_DB
DEFAULT_DB = "./bot.db"
DEFAULT_INBOX = "./inbox.db"

# Logging
logging.basicConfig(level=logging.INFO, stream=sys.stderr)
log = logging.getLogger("mwmcp")
neonize_log.setLevel(logging.WARNING)


class InboxDB:
    """Persistencia de mensajes y contactos en SQLite."""

    def __init__(self, path: str):
        self.path = path
        self._init_db()

    def _init_db(self):
        with sqlite3.connect(self.path) as c:
            c.execute(
                """CREATE TABLE IF NOT EXISTS messages (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    message_id TEXT, chat TEXT, sender TEXT,
                    from_me INTEGER, pushname TEXT, text TEXT,
                    media_type TEXT, timestamp REAL, received_at REAL)"""
            )
            c.execute(
                """CREATE TABLE IF NOT EXISTS contacts (
                    jid TEXT PRIMARY KEY, pushname TEXT,
                    last_seen REAL, note TEXT)"""
            )
            c.commit()

    def store(self, mid: str, chat: str, sender: str, from_me: int,
              push: str, text: str, media: str, ts: float):
        with sqlite3.connect(self.path) as c:
            c.execute(
                "INSERT INTO messages VALUES (NULL,?,?,?,?,?,?,?,?,?)",
                (mid, chat, sender, from_me, push, text, media, ts,
                 datetime.now(timezone.utc).timestamp())
            )
            c.commit()

    def upsert_contact(self, jid: str, push: Optional[str] = None,
                       note: Optional[str] = None):
        now = datetime.now(timezone.utc).timestamp()
        with sqlite3.connect(self.path) as c:
            c.execute(
                "INSERT INTO contacts (jid, pushname, last_seen, note) VALUES (?,?,?,?) "
                "ON CONFLICT(jid) DO UPDATE SET pushname=COALESCE(?,pushname), "
                "last_seen=?, note=COALESCE(?,note)",
                (jid, push, now, note, push, now, note)
            )
            c.commit()

    def get_messages(self, count: int = 5, chat: str = "",
                     direction: str = "all") -> List[Dict]:
        q = ("SELECT id, chat, sender, from_me, text, media_type, timestamp "
             "FROM messages")
        cl, vals = [], []
        if direction == "in":
            cl.append("from_me=0")
        elif direction == "out":
            cl.append("from_me=1")
        if chat:
            cl.append("chat LIKE ?")
            vals.append(f"%{chat}%")
        if cl:
            q += " WHERE " + " AND ".join(cl)
        q += " ORDER BY id DESC LIMIT ?"
        vals.append(count)
        with sqlite3.connect(self.path) as c:
            rows = c.execute(q, vals).fetchall()
        return [{
            "id": r[0], "chat": r[1], "sender": r[2],
            "from_me": bool(r[3]), "text": r[4],
            "media": r[5], "ts": r[6]
        } for r in rows]

    def list_chats(self, limit: int = 20) -> List[Dict]:
        with sqlite3.connect(self.path) as c:
            rows = c.execute(
                "SELECT chat, COUNT(*), MAX(timestamp) FROM messages "
                "GROUP BY chat ORDER BY MAX(timestamp) DESC LIMIT ?",
                (limit,)
            ).fetchall()
        return [{"chat": r[0], "messages": r[1], "last": r[2]} for r in rows]

    def get_contacts(self, limit: int = 50) -> List[Dict]:
        with sqlite3.connect(self.path) as c:
            rows = c.execute(
                "SELECT jid, pushname, note FROM contacts "
                "ORDER BY last_seen DESC LIMIT ?", (limit,)
            ).fetchall()
        if rows:
            return [{"jid": r[0], "name": r[2] or r[1]} for r in rows]
        return []


def extract_text(msg) -> tuple[str, str]:
    """Extrae texto y tipo de media de un MessageEv."""
    try:
        m = msg.Message
    except Exception:
        return ("", "unknown")

    if getattr(m, "conversation", None):
        return (m.conversation, "text")
    etm = getattr(m, "extendedTextMessage", None)
    if etm and getattr(etm, "text", None):
        return (etm.text, "text")

    for field, label in [
        ("imageMessage", "image"), ("videoMessage", "video"),
        ("audioMessage", "audio"), ("documentMessage", "document"),
        ("stickerMessage", "sticker"), ("locationMessage", "location"),
        ("contactMessage", "contact"), ("liveLocationMessage", "live_location"),
        ("pollCreationMessage", "poll"),
    ]:
        sub = getattr(m, field, None)
        if sub is not None:
            cap = getattr(sub, "caption", "") or ""
            return ((cap or f"[{label}]"), label)
    return ("", "unknown")


class WhatsAppClient:
    """Cliente WhatsApp de alto nivel con captura automática."""

    def __init__(self, db_path: str = DEFAULT_DB, inbox_path: str = DEFAULT_INBOX):
        self.db_path = db_path
        self.inbox = InboxDB(inbox_path)
        self.client = NewAClient(db_path)
        self._connected = asyncio.Event()
        self._synced = asyncio.Event()
        self._message_handlers: List[Callable[[MessageEv], Awaitable[None]]] = []
        self._setup_events()

    def _setup_events(self):
        @self.client.event(ConnectedEv)
        async def _on_connected(_, __):
            log.info("WhatsApp conectado")
            self._connected.set()

        @self.client.event(PairStatusEv)
        async def _on_pair(_, m):
            log.info("Pareado como %s", m.ID.User)

        @self.client.event(OfflineSyncCompletedEv)
        async def _on_sync(_, __):
            log.info("Sync offline completado")
            self._synced.set()

        @self.client.event(MessageEv)
        async def _on_message(_, msg):
            await self._handle_message(msg)

    async def _handle_message(self, msg: MessageEv):
        try:
            info = msg.Info
            src = info.MessageSource
            chat = f"{src.Chat.User}@{src.Chat.Server}" if src.Chat else "unknown"
            sender = (f"{src.Sender.User}@{src.Sender.Server}"
                      if src.Sender else "unknown")
            from_me = 1 if src.IsFromMe else 0
            push = getattr(info, "Pushname", "") or ""
            text, media = extract_text(msg)
            ts = getattr(info, "Timestamp", 0) or 0

            # Guardar en inbox
            self.inbox.store(info.ID, chat, sender, from_me, push, text, media, ts)

            # Resolver LID -> PN para contactos legibles
            chat_pn = await self._resolve_lid(chat)
            sender_pn = await self._resolve_lid(sender)

            if not from_me and sender_pn != "unknown":
                self.inbox.upsert_contact(sender_pn, push or None)
            elif from_me and chat_pn != "unknown":
                self.inbox.upsert_contact(chat_pn, push or None)

            log.info("Capturado from_me=%s chat=%s media=%s", from_me, chat, media)

            # Ejecutar handlers personalizados
            for handler in self._message_handlers:
                try:
                    await handler(msg)
                except Exception:
                    log.exception("Handler de mensaje falló")

        except Exception:
            log.exception("Error procesando mensaje")

    async def _resolve_lid(self, jid_str: str) -> str:
        """Resuelve JID @lid a número de teléfono."""
        if not jid_str.endswith("@lid"):
            return jid_str
        try:
            user = jid_str.split("@")[0]
            pn = await self.client.get_pn_from_lid(build_jid(user, "lid"))
            return f"{pn.User}@s.whatsapp.net"
        except Exception:
            return jid_str

    def on_message(self, handler: Callable[[MessageEv], Awaitable[None]]):
        """Registra un handler personalizado para mensajes."""
        self._message_handlers.append(handler)

    async def connect(self):
        """Conecta y espera a que esté listo."""
        await self.client.connect()
        await self._connected.wait()
        await self._synced.wait()
        await asyncio.sleep(1)  # buffer extra

    async def send_text(self, to: str, message: str):
        """Envía mensaje de texto."""
        jid = self._to_jid(to)
        await self.client.send_message(jid, message)

    async def send_image(self, to: str, file: str, caption: str = ""):
        """Envía imagen."""
        jid = self._to_jid(to)
        await self.client.send_image(jid, file, caption=caption)

    async def send_file(self, to: str, file: str, caption: str = "",
                        filename: Optional[str] = None):
        """Envía documento."""
        jid = self._to_jid(to)
        await self.client.send_document(jid, file, caption=caption, filename=filename)

    def _to_jid(self, to: str) -> str:
        if "@" in to:
            return to
        jid = build_jid(to.lstrip("+"), "s.whatsapp.net")
        return f"{jid.User}@{jid.Server}"

    # --- Métodos de conveniencia para el inbox ---
    def get_messages(self, **kwargs) -> List[Dict]:
        return self.inbox.get_messages(**kwargs)

    def list_chats(self, **kwargs) -> List[Dict]:
        return self.inbox.list_chats(**kwargs)

    def get_contacts(self, **kwargs) -> List[Dict]:
        return self.inbox.get_contacts(**kwargs)

    def add_contact(self, jid: str, name: Optional[str] = None,
                    phone: Optional[str] = None):
        if phone and not jid:
            jid = self._to_jid(phone)
        # Convert JID object to string if needed
        if hasattr(jid, 'User') and hasattr(jid, 'Server'):
            jid = f"{jid.User}@{jid.Server}"
        self.inbox.upsert_contact(jid, note=name)

    async def sync_history(self, limit_messages: int = 50) -> Dict:
        """Fuerza sync completo: baja contactos de WhatsApp y guarda en SQLite local.
        
        Ejecutar periódicamente para mantener inbox.db actualizado con la agenda completa.
        """
        # Usar cliente existente si está conectado, sino one-shot
        if self._connected.is_set() and self._synced.is_set():
            contacts = await self.client.contact.get_all_contacts()
        else:
            temp_client = NewAClient(self.db_path)
            connected = asyncio.Event()
            synced = asyncio.Event()
            
            @temp_client.event(ConnectedEv)
            async def _on_connected(_, __):
                connected.set()
            @temp_client.event(OfflineSyncCompletedEv)
            async def _on_sync(_, __):
                synced.set()
            
            try:
                await temp_client.connect()
                await connected.wait()
                await synced.wait()
                await asyncio.sleep(1.5)
                contacts = await temp_client.contact.get_all_contacts()
            finally:
                await temp_client.disconnect()
                await asyncio.sleep(0.5)
        
        contact_count = 0
        for c in contacts:
            jid = f"{c.JID.User}@{c.JID.Server}"
            info = c.Info
            name = info.FullName or info.PushName or info.FirstName or "Sin nombre"
            self.inbox.upsert_contact(jid, push=name, note=name)
            contact_count += 1
        
        return {
            "contacts_synced": contact_count,
            "status": "completed"
        }