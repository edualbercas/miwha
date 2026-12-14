"""
miwha - WhatsApp Gateway modular para agentes MCP
===================================================

Uso como librería:
    from mwmcp.core import WhatsAppClient
    
    client = WhatsAppClient()
    await client.connect()
    await client.send_text("+5491123456789", "Hola!")
    mensajes = client.get_messages(count=10)

CLI:
    miwha-pair       # Emparejar cuenta (una vez)
    miwha-mcp        # Servidor MCP (para agentes LLM)
    miwha-capture    # Captura standalone
    miwha-voice      # Transcripción de notas de voz
"""

from .core import WhatsAppClient, InboxDB, extract_text

__version__ = "1.0.0"
__all__ = ["WhatsAppClient", "InboxDB", "extract_text"]