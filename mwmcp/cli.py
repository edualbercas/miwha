#!/usr/bin/env python3
"""
mwmcp CLI - Puntos de entrada unificados
=========================================
Compatible con PyInstaller (imports absolutos).
"""
import sys

def _import_module(name: str):
    """Importa módulo intentando relativo primero, luego absoluto."""
    try:
        return __import__(f"mwmcp.{name}", fromlist=[name])
    except ImportError:
        return __import__(name)


def main():
    if len(sys.argv) < 2 or sys.argv[1] in ("-h", "--help", "help"):
        print("Uso: miwha <comando> [args...]")
        print()
        print("Comandos:")
        print("  pair      - Emparejar cuenta WhatsApp (una vez)")
        print("  mcp       - Servidor MCP stdio (para agentes LLM)")
        print("  capture   - Captura standalone de mensajes")
        print("  voice     - Transcripción de notas de voz")
        print()
        print("Ejemplos:")
        print("  miwha pair")
        print("  miwha mcp")
        print("  miwha capture")
        print("  miwha voice")
        print()
        print("Variables de entorno:")
        print("  NEONIZE_DB  - DB sesión WhatsApp (default: ./bot.db)")
        print("  INBOX_DB    - DB mensajes (default: ./inbox.db)")
        return 0

    cmd = sys.argv[1]
    sys.argv = [sys.argv[0]] + sys.argv[2:]  # pasamos args al subcomando
    import asyncio

    if cmd == "pair":
        mod = _import_module("pairing")
        asyncio.run(mod.main())
    elif cmd == "mcp":
        mod = _import_module("mcp_server")
        asyncio.run(mod.main())
    elif cmd == "capture":
        mod = _import_module("capture_daemon")
        asyncio.run(mod.main())
    elif cmd == "voice":
        mod = _import_module("voice_handler")
        asyncio.run(mod.main())
    else:
        print(f"Comando desconocido: {cmd}")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())