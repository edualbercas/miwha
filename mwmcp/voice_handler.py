#!/usr/bin/env python3
"""
mwmcp.voice_handler - Transcripción de notas de voz WhatsApp
===========================================================
Descarga notas de voz, decodifica OGG/Opus → WAV 16kHz mono con ffmpeg,
transcribe con faster-whisper, guarda transcripción en inbox,
opcionalmente auto-responde con el texto.

Config (env):
  NEONIZE_DB, INBOX_DB  (ver README)
  FFMPEG_BIN            path a ffmpeg (default: /usr/bin/ffmpeg)
  WHISPER_MODEL         modelo faster-whisper (default: base)
  AUTO_REPLY            si "1", envía la transcripción como respuesta

Compatible con PyInstaller (imports absolutos).
"""
import asyncio
import logging
import os
import subprocess
import sys
import tempfile
from pathlib import Path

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
log = logging.getLogger("mwmcp.voice")

DB = os.environ.get("NEONIZE_DB") or os.environ.get("DB_PATH") or DEFAULT_DB
INBOX = os.environ.get("INBOX_DB") or DEFAULT_INBOX
FFMPEG = os.environ.get("FFMPEG_BIN") or "/usr/bin/ffmpeg"
WHISPER_MODEL = os.environ.get("WHISPER_MODEL") or "base"
AUTO_REPLY = os.environ.get("AUTO_REPLY") == "1"


async def transcribe_ogg(ogg_bytes: bytes) -> str:
    """Decodifica OGG/Opus a WAV y transcribe con faster-whisper."""
    tmp_ogg = tempfile.mktemp(suffix=".ogg")
    tmp_wav = tempfile.mktemp(suffix=".wav")
    try:
        with open(tmp_ogg, "wb") as f:
            f.write(ogg_bytes)

        # ffmpeg: OGG/Opus → WAV 16kHz mono
        subprocess.run(
            [FFMPEG, "-y", "-i", tmp_ogg, "-ar", "16000", "-ac", "1", tmp_wav],
            check=True, capture_output=True, text=True,
        )

        from faster_whisper import WhisperModel
        model = WhisperModel(WHISPER_MODEL, "cpu", compute_type="int8")
        segments, _ = model.transcribe(tmp_wav, language="es")
        text = " ".join(s.text for s in segments).strip()
        return text

    except Exception as e:
        log.exception("Error transcribiendo: %s", e)
        return f"[error transcripción: {e}]"
    finally:
        for f in (tmp_ogg, tmp_wav):
            try:
                os.remove(f)
            except OSError:
                pass


async def main():
    log.info("Iniciando voice handler...")
    log.info("  Modelo: %s", WHISPER_MODEL)
    log.info("  Auto-reply: %s", AUTO_REPLY)
    log.info("  FFMPEG: %s", FFMPEG)

    client = WhatsAppClient(DB, INBOX)

    @client.on_message
    async def _handle_voice(msg):
        info = msg.Info
        src = info.MessageSource
        m = msg.Message

        # Solo notas de voz entrantes
        if src.IsFromMe or not getattr(m, "audioMessage", None):
            return

        chat = f"{src.Chat.User}@{src.Chat.Server}" if src.Chat else "unknown"
        sender = (f"{src.Sender.User}@{src.Sender.Server}"
                  if src.Sender else "unknown")
        push = getattr(info, "Pushname", "") or ""

        log.info("Nota de voz de %s -> transcribiendo...", sender)

        try:
            # Usar download_any que es más simple - recibe el mensaje completo
            data = await client.client.download_any(msg.Message)

            transcript = await transcribe_ogg(data)

            if transcript and not transcript.startswith("[error"):
                text = f"[voz] {transcript}"
                media = "voice"

                # Ya está guardado por el handler base, actualizar con transcripción
                # (el core ya guardó "[voice note]", aquí sobrescribimos)
                with client.inbox.path:
                    pass  # placeholder

                # Re-guardar con transcripción
                client.inbox.store(
                    info.ID, chat, sender, 0, push, text, media,
                    getattr(info, "Timestamp", 0) or 0
                )

                log.info("TRANSCRIPCIÓN: %s", transcript)

                if AUTO_REPLY:
                    await client.send_text(src.Chat, f"(transcripción) {transcript}")

        except Exception:
            log.exception("Fallo procesando nota de voz")

    while True:
        try:
            await client.connect()
            await asyncio.Event().wait()
        except Exception as e:
            log.exception("Error conexión: %s", e)
            await asyncio.sleep(5)


def run():
    """Entry point for console script."""
    # Verificar ffmpeg
    if not Path(FFMPEG).exists():
        log.error("ffmpeg no encontrado en %s. Instalar o setear FFMPEG_BIN", FFMPEG)
        sys.exit(1)
    asyncio.run(main())


if __name__ == "__main__":
    run()