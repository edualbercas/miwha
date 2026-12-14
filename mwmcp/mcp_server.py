#!/usr/bin/env python3
"""
mwmcp.mcp_server - Servidor MCP simple y robusto
=================================================
Expone herramientas WhatsApp vía JSON-RPC 2.0 sobre stdio.
Compatible con cualquier cliente MCP (Claude, Hermes, etc.)
"""
import asyncio
import json
import logging
import os
import sys

from mwmcp.core import WhatsAppClient, DEFAULT_DB, DEFAULT_INBOX

logging.basicConfig(level=logging.INFO, stream=sys.stderr)
log = logging.getLogger("mwmcp.mcp")

DB = os.environ.get("NEONIZE_DB") or os.environ.get("DB_PATH") or DEFAULT_DB
INBOX = os.environ.get("INBOX_DB") or DEFAULT_INBOX


TOOLS = [
    {
        "name": "whatsapp_send",
        "description": "Enviar mensaje de texto a un número (JID o teléfono).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "to": {"type": "string", "description": "Destino (ej: +5491123456789 o 5491123456789@s.whatsapp.net)"},
                "message": {"type": "string", "description": "Texto del mensaje"},
            },
            "required": ["to", "message"],
        },
    },
    {
        "name": "whatsapp_send_image",
        "description": "Enviar imagen (archivo local o URL).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "to": {"type": "string"},
                "file": {"type": "string", "description": "Ruta local o URL de la imagen"},
                "caption": {"type": "string", "default": ""},
            },
            "required": ["to", "file"],
        },
    },
    {
        "name": "whatsapp_send_file",
        "description": "Enviar documento (archivo local o URL).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "to": {"type": "string"},
                "file": {"type": "string", "description": "Ruta local o URL del archivo"},
                "caption": {"type": "string", "default": ""},
                "filename": {"type": "string", "description": "Nombre del archivo (opcional)"},
            },
            "required": ["to", "file"],
        },
    },
    {
        "name": "whatsapp_get_messages",
        "description": "Leer últimos N mensajes capturados (filtro chat/dirección).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "count": {"type": "integer", "default": 10},
                "chat": {"type": "string", "default": "", "description": "Filtrar por chat (parcial)"},
                "direction": {"type": "string", "enum": ["all", "in", "out"], "default": "all"},
            },
        },
    },
    {
        "name": "whatsapp_list_chats",
        "description": "Listar conversaciones únicas ordenadas por última actividad.",
        "inputSchema": {
            "type": "object",
            "properties": {"limit": {"type": "integer", "default": 20}},
        },
    },
    {
        "name": "whatsapp_get_contacts",
        "description": "Obtener contactos (SQLite local). Tras whatsapp_sync tiene la agenda completa.",
        "inputSchema": {
            "type": "object",
            "properties": {"limit": {"type": "integer", "default": 50}},
        },
    },
    {
        "name": "whatsapp_sync",
        "description": "Forzar sync completo: baja contactos de WhatsApp y guarda en SQLite local.",
        "inputSchema": {
            "type": "object",
            "properties": {"limit_messages": {"type": "integer", "default": 50}},
        },
    },
    {
        "name": "whatsapp_add_contact",
        "description": "Registrar un contacto manualmente (nombre → JID/teléfono).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "jid": {"type": "string"},
                "phone": {"type": "string", "description": "Teléfono en formato internacional (+54911...)"},
                "name": {"type": "string", "description": "Nombre para mostrar"},
            },
        },
    },
    {
        "name": "whatsapp_reply",
        "description": "Responder/enviar mensaje en una conversación existente.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "chat": {"type": "string", "description": "JID del chat"},
                "message": {"type": "string"},
            },
            "required": ["chat", "message"],
        },
    },
]


def _ok(result):
    return {"content": [{"type": "text", "text": json.dumps(result, ensure_ascii=False)}]}


class MCPServer:
    def __init__(self, client: WhatsAppClient):
        self.client = client

    async def handle(self, req: dict) -> dict | None:
        method = req.get("method")
        rid = req.get("id")

        if method == "initialize":
            return {
                "jsonrpc": "2.0",
                "id": rid,
                "result": {
                    "protocolVersion": "2024-11-05",
                    "capabilities": {"tools": {}},
                    "serverInfo": {"name": "mwmcp-whatsapp", "version": "1.0.0"},
                },
            }

        if method == "ping":
            return {"jsonrpc": "2.0", "id": rid, "result": {}}

        if method == "notifications/initialized":
            return None

        if method == "tools/list":
            return {"jsonrpc": "2.0", "id": rid, "result": {"tools": TOOLS}}

        if method == "tools/call":
            name = req["params"]["name"]
            args = req["params"].get("arguments", {})
            try:
                result = await self._call_tool(name, args)
                return {"jsonrpc": "2.0", "id": rid, "result": result}
            except Exception as e:
                log.exception("Error en tool %s", name)
                return {
                    "jsonrpc": "2.0",
                    "id": rid,
                    "error": {"code": -32000, "message": str(e)},
                }

        return {"jsonrpc": "2.0", "id": rid, "error": {"code": -32601, "message": "method not found"}}

    async def _call_tool(self, name: str, args: dict):
        # Aceptar tanto nombre simple como prefijado (mcp_miwha_*)
        tool_name = name
        if tool_name.startswith("mcp_mwmcp_"):
            tool_name = tool_name[len("mcp_mwmcp_"):]

        if tool_name == "whatsapp_send":
            await self.client.send_text(args["to"], args["message"])
            return _ok({"sent": True, "to": args["to"]})

        if tool_name == "whatsapp_send_image":
            await self.client.send_image(args["to"], args["file"], args.get("caption", ""))
            return _ok({"sent": True, "type": "image"})

        if tool_name == "whatsapp_send_file":
            await self.client.send_file(
                args["to"], args["file"],
                caption=args.get("caption", ""),
                filename=args.get("filename")
            )
            return _ok({"sent": True, "type": "file"})

        if tool_name == "whatsapp_get_messages":
            msgs = self.client.get_messages(
                count=args.get("count", 10),
                chat=args.get("chat", ""),
                direction=args.get("direction", "all")
            )
            return _ok(msgs)

        if tool_name == "whatsapp_list_chats":
            chats = self.client.list_chats(limit=args.get("limit", 20))
            return _ok(chats)

        if tool_name == "whatsapp_get_contacts":
            contacts = self.client.get_contacts(limit=args.get("limit", 50))
            return _ok(contacts)

        if tool_name == "whatsapp_sync":
            result = await self.client.sync_history(limit_messages=args.get("limit_messages", 50))
            return _ok(result)

        if tool_name == "whatsapp_add_contact":
            jid = args.get("jid") or (self.client._to_jid(args["phone"]) if args.get("phone") else None)
            if not jid:
                raise ValueError("Se requiere 'jid' o 'phone'")
            self.client.add_contact(jid, name=args.get("name"))
            return _ok({"added": jid, "name": args.get("name")})

        if tool_name == "whatsapp_reply":
            await self.client.send_text(args["chat"], args["message"])
            return _ok({"sent": True, "chat": args["chat"]})

        raise ValueError(f"Tool desconocida: {name}")


async def stdio_loop(server: MCPServer):
    """Loop principal de stdio - compatible Python 3.14+.
    
    Usa run_in_executor para leer stdin de forma síncrona,
    evitando problemas con asyncio StreamReader en Python 3.14+.
    """
    loop = asyncio.get_event_loop()
    
    def read_line():
        return sys.stdin.buffer.readline()
    
    while True:
        line_bytes = await loop.run_in_executor(None, read_line)
        if not line_bytes:
            break
        line = line_bytes.decode().strip()
        if not line:
            continue
        try:
            req = json.loads(line)
        except json.JSONDecodeError:
            continue
        resp = await server.handle(req)
        if resp is None:
            continue
        sys.stdout.write(json.dumps(resp) + "\n")
        sys.stdout.flush()


async def main():
    log.info("Iniciando mwmcp MCP server...")
    log.info("  DB: %s", DB)
    log.info("  Inbox: %s", INBOX)

    client = WhatsAppClient(DB, INBOX)
    server = MCPServer(client)

    # Conectar WhatsApp primero
    await client.connect()

    # Luego iniciar loop stdio
    await stdio_loop(server)


def run():
    """Entry point for console script."""
    asyncio.run(main())


if __name__ == "__main__":
    run()