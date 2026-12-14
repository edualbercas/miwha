#!/usr/bin/env python3
"""
mwmcp.pairing - Emparejamiento único de WhatsApp
===============================================
Ejecuta UNA VEZ para vincular tu cuenta. Imprime código de 8 caracteres.
En WhatsApp: Dispositivos vinculados → Vincular dispositivo → Vincular con número.
La sesión se guarda en la DB y no se vuelve a necesitar.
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

# Import core for DEFAULT_DB
core_mod = _import_module("core")
DEFAULT_DB = core_mod.DEFAULT_DB

from neonize.aioze.client import NewAClient
from neonize.aioze.events import ConnectedEv, PairStatusEv
from neonize.utils import log as neonize_log

logging.basicConfig(level=logging.INFO, stream=sys.stderr)
log = logging.getLogger("mwmcp.pairing")
neonize_log.setLevel(logging.WARNING)

DB = os.environ.get("NEONIZE_DB") or os.environ.get("DB_PATH") or DEFAULT_DB


async def main():
    print("=" * 50)
    print("EMPAREJAMIENTO WHATSAPP - mwmcp")
    print("=" * 50)
    print()
    print("En WhatsApp ve a:")
    print("  Dispositivos vinculados → Vincular dispositivo")
    print("  → Vincular con número de teléfono")
    print()
    print("El código de 8 caracteres aparecerá abajo:")
    print()

    client = NewAClient(DB)
    connected = asyncio.Event()

    @client.event(ConnectedEv)
    async def _on_connected(_, __):
        connected.set()

    @client.event(PairStatusEv)
    async def _on_pair(_, m):
        print(f"\n✓ Emparejado como {m.ID.User}")
        print(f"Sesión guardada en: {DB}")
        print("Ahora puedes usar: mwmcp-mcp, mwmcp-capture, mwmcp-voice")

    # El callback paircode se registra automáticamente en neonize
    # y imprime el código en stdout (default_paircode_cb)

    asyncio.create_task(client.connect())

    try:
        await asyncio.wait_for(connected.wait(), timeout=120)
    except asyncio.TimeoutError:
        print("Timeout esperando emparejamiento.")
        return

    await asyncio.Event().wait()


def run():
    """Entry point for console script."""
    asyncio.run(main())


if __name__ == "__main__":
    run()