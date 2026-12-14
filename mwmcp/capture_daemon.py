#!/usr/bin/env python3
"""
mwmcp.capture_daemon - Captura standalone de WhatsApp
===================================================
Solo captura mensajes en SQLite. Sin servidor MCP.
Útil para: servidores headless, respaldo, múltiples instancias.
Compatible con PyInstaller (imports absolutos).
"""
import asyncio
import logging
import os
import sys

def _import_module(name: str):
    """Importa módulo intentando relativo primero, luego absoluto."""
    try:
        return __import__(f"mwmcp.{name}", fromlist=[name])
    except ImportError:
        return __import__(name)

core_mod = _import_module("core")
WhatsAppClient = core_mod.WhatsAppClient
DEFAULT_DB = core_mod.DEFAULT_DB
DEFAULT_INBOX = core_mod.DEFAULT_INBOX

logging.basicConfig(level=logging.INFO, stream=sys.stderr)
log = logging.getLogger("mwmcp.capture")

DB = os.environ.get("NEONIZE_DB") or os.environ.get("DB_PATH") or DEFAULT_DB
INBOX = os.environ.get("INBOX_DB") or DEFAULT_INBOX


async def main():
    log.info("Iniciando captura WhatsApp (standalone)...")
    log.info("  DB: %s", DB)
    log.info("  Inbox: %s", INBOX)

    client = WhatsAppClient(DB, INBOX)

    # Handler opcional: log de cada mensaje
    @client.on_message
    async def _log(msg):
        info = msg.Info
        src = info.MessageSource
        chat = f"{src.Chat.User}@{src.Chat.Server}" if src.Chat else "?"
        from_me = "↑" if src.IsFromMe else "↓"
        log.info("%s %s", from_me, chat)

    while True:
        try:
            await client.connect()
            await asyncio.Event().wait()  # esperar forever
        except Exception as e:
            log.exception("Error de conexión: %s", e)
            await asyncio.sleep(5)


def run():
    """Entry point for console script."""
    asyncio.run(main())


if __name__ == "__main__":
    run()