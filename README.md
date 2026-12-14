# miwha - Modular WhatsApp Gateway for MCP Agents

A lightweight, modular, and reusable WhatsApp gateway built on top of [`neonize`](https://github.com/krypton-byte/neonize) (a Python wrapper of [`whatsmeow`](https://github.com/tulir/whatsmeow)).

## 🎯 What problem does it solve?

The standard `neonize`/`whatsmeow` does **not** provide:
- Persistent inbox
- Readable contacts (uses JIDs `@lid` on linked devices)
- MCP tools for an LLM agent to read/write WhatsApp messages

**miwha** fixes this with:
- 📥 **Auto-capture** → Local SQLite (`inbox.db`) with messages, contacts, and timestamps
- ☎️ **Readable contacts** → Automatic JID/LID to phone number resolution
- 💬 **MCP Server (stdio)** → 8 JSON-RPC 2.0 tools for LLM agents
- 🎙️ **Voice transcription** → faster-whisper + ffmpeg (optional)
- 📷 **Multimedia & documents** → Send/receive images, videos, audio, documents
- 📝 **Status (estados)** → Read and post WhatsApp status updates
- 💭 **Self-chat** → Use your own chat as notes/scratchpad (message yourself)

---

## 📦 Installation & Setup

### 1. Create a virtual environment and install dependencies

```bash
# Navigate to the project directory:
cd /home/eduardo/.nanobot/workspace/miwha

# Create the virtual environment (required for the wrapper):
python3 -m venv venv
source venv/bin/activate

# Install the package in editable mode:
pip install -e .

# System dependencies:
#   ffmpeg (for voice notes)
#   Debian/Ubuntu: apt-get install ffmpeg
#   Void: xbps-install ffmpeg
#   Termux: pkg install ffmpeg
```

> **Platform Note**: The Go backend needs **glibc**. On Android/Termux, run within `proot-distro login ubuntu`.

---

## 🛠️ Wrapper Script (`miwha-wrapper`)

The project includes a `miwha-wrapper` script. It allows you to run `miwha` commands from any directory (especially useful for MCP clients like Claude, Cursor, or Hermes that launch the server from outside). It automatically points to the local virtual environment (`./venv`) and sets default paths for `bot.db` and `inbox.db` within the project directory.

```bash
# Example: Run the MCP server from anywhere using the wrapper
/home/eduardo/.nanobot/workspace/miwha/miwha-wrapper mcp
```

---

## 🚀 Quick Start

### 1. Pairing (First time only)
```bash
miwha-pair
```
This prints an 8-character pairing code. In WhatsApp: **Linked devices → Link a device → Link with phone number instead**.

The session is saved in `./bot.db` and pairing is not required on subsequent runs.

---

### 2. MCP Server (for LLM agents)
```bash
miwha-mcp
```
Exposes tools via JSON-RPC 2.0 over stdio. Compatible with Claude, Hermes, etc.

**Multimedia & Documents:**  
The agent can send images (`whatsapp_send_image`), documents/files (`whatsapp_send_file` — works for PDFs, videos, audio by setting appropriate MIME type), and receive all media types. Received media is downloaded and saved locally; file paths are returned in message objects.

**Status (Estados):**  
The agent can read status updates by fetching messages from the status JID, and post status by sending media/text to the status broadcast JID using the existing send tools.

**Self-chat (Notas personales):**  
The agent can use `whatsapp_send` to your own number (the "Message yourself" chat). Useful as a scratchpad, quick notes, or to transfer files between devices.

**Available tools (MCP server exposes):**
| Tool | Description |
|-------------|-------------|
| `whatsapp_send` | Send text (phone or JID) |
| `whatsapp_send_image` | Send image (local path or URL) |
| `whatsapp_send_file` | Send document/file (PDF, etc.) |
| `whatsapp_get_messages` | Read last N messages (chat/direction filter, includes media) |
| `whatsapp_list_chats` | List unique chats |
| `whatsapp_get_contacts` | Get contacts (instant, via local SQLite) |
| `whatsapp_sync` | Force sync: fetch contacts from WhatsApp and save to SQLite |
| `whatsapp_add_contact` | Add contact manually (name → JID/phone) |
| `whatsapp_reply` | Reply to an existing conversation |

> **Note**: The agent can compose higher-level actions using these tools. For example: send video/audio via `whatsapp_send_file` with appropriate MIME type; post status by sending to status JID; use self-chat by sending to own number.

**Usage example (stdio):**
```json
{"jsonrpc":"2.0","id":1,"method":"tools/list"}
{"jsonrpc":"2.0","id":2,"method":"tools/call","params":{"name":"whatsapp_send","arguments":{"to":"+5491123456789","message":"Hello from miwha!"}}}
```

### 🔌 Connecting to Popular MCP Clients

#### **Claude Desktop / Claude Code**
Configure in `claude_desktop_config.json` (macOS: `~/Library/Application Support/Claude/`, Linux: `~/.config/claude/`):
```json
{
  "mcpServers": {
    "miwha": {
      "command": "/home/eduardo/.nanobot/workspace/miwha/miwha-wrapper",
      "args": ["mcp"],
      "cwd": "/home/eduardo/.nanobot/workspace/miwha"
    }
  }
}
```
Restart Claude Desktop. Use `/mcp` in chat to see available tools.

#### **Hermes (hermes)**
```yaml
# ~/.config/hermes/config.yaml
mcp_servers:
  miwha:
    command: "/home/eduardo/.nanobot/workspace/miwha/miwha-wrapper"
    args: ["mcp"]
    cwd: "/home/eduardo/.nanobot/workspace/miwha"
```

#### **Cursor / Windsurf**
In settings JSON:
```json
{
  "mcp": {
    "servers": {
      "miwha": {
        "command": "/home/eduardo/.nanobot/workspace/miwha/miwha-wrapper",
        "args": ["mcp"],
        "cwd": "/home/eduardo/.nanobot/workspace/miwha"
      }
    }
  }
}
```

#### **Manual test (direct stdio)**
```bash
# From the project directory (databases are created and used there)
cd /home/eduardo/.nanobot/workspace/miwha
echo '{"jsonrpc":"2.0","id":1,"method":"tools/call","params":{"name":"whatsapp_send","arguments":{"to":"+5491178435034","message":"Test"}}}' | ./miwha-wrapper mcp

# Or interactive (Ctrl+D to exit)
./miwha-wrapper mcp
```

> **Note**: The wrapper `miwha-wrapper` defaults to `./bot.db` and `./inbox.db` in the working directory (`cwd`). You don't need to configure environment variables if running from the project folder. Only use `NEONIZE_DB` / `INBOX_DB` if you want custom locations.

---

### 3. Standalone Capture (No MCP)
```bash
miwha-capture
```
Captures messages into SQLite only. Ideal for headless servers, backup, or multiple instances.

---

### 4. Voice note transcription
```bash
# Transcribe and save to inbox only
miwha-voice

# Transcribe AND auto-reply with transcription text
AUTO_REPLY=1 miwha-voice
```
Requires `faster-whisper` and `ffmpeg`. Default model: `base` (~140 MB first run).

---

## 🔧 Configuration (Environment Variables)

| Variable | Default | Description |
|----------|---------|-------------|
| `NEONIZE_DB` | `./bot.db` | whatsmeow session database |
| `DB_PATH` | (alias) | Alias for `NEONIZE_DB` |
| `INBOX_DB` | `./inbox.db` | Capture database (messages + contacts) |
| `FFMPEG_BIN` | `/usr/bin/ffmpeg` | Path to ffmpeg |
| `WHISPER_MODEL` | `base` | Model for faster-whisper (`tiny`, `base`, `small`, `medium`, `large`) |
| `AUTO_REPLY` | `0` | If `1`, auto-replies with the transcription |

**Example:**
```bash
NEONIZE_DB=/safe/bot.db INBOX_DB=/safe/inbox.db miwha-mcp
```

---

## 📖 Library Usage (Python)

```python
from mwmcp.core import WhatsAppClient

client = WhatsAppClient()
await client.connect()

# Send message
await client.send_text("+5491123456789", "Hello!")

# Read inbox
messages = client.get_messages(count=10, direction="in")
chats = client.list_chats(limit=20)
contacts = client.get_contacts(limit=50)

# Full sync: fetch contacts from WhatsApp and save to local SQLite
await client.sync_history()
# After that, contacts are retrieved instantly without network requests
contacts = client.get_contacts(limit=50)

# Add contact
client.add_contact(phone="+5491123456789", name="Juan")
```

**Default database locations (when env vars not set):**
- `NEONIZE_DB` / `DB_PATH` → `./bot.db` (current working directory)
- `INBOX_DB` → `./inbox.db` (current working directory)

The wrapper `miwha-wrapper` automatically sets these to the project directory (`$SCRIPT_DIR/bot.db`, `$SCRIPT_DIR/inbox.db`) so databases are created there regardless of where you run the command from.

---

## 🗂️ Project Structure

```
miwha/                    # Repo root / PyPI package name
├── miwha-wrapper         # Wrapper script (uses local venv + project DB paths)
├── pyproject.toml        # Package metadata, entry points, build config
├── requirements.txt      # Quick dependency install: pip install -r requirements.txt
├── .gitignore
├── README.md
└── mwmcp/                # Internal Python package (installed as 'miwha')
    ├── __init__.py       # Public API: from mwmcp.core import WhatsAppClient
    ├── core.py           # Shared core: client, inbox, LID→PN
    ├── mcp_server.py     # MCP stdio server (JSON-RPC 2.0)
    ├── capture_daemon.py # Standalone capture daemon
    ├── voice_handler.py  # Voice transcription (optional)
    ├── pairing.py        # Initial pairing setup
    └── cli.py            # Unified entry points (miwha, miwha-pair, etc.)
```

**CLI commands installed by pip:**
| Command | Module |
|---------|--------|
| `miwha` | `mwmcp.cli:main` |
| `miwha-pair` | `mwmcp.pairing:run` |
| `miwha-mcp` | `mwmcp.mcp_server:run` |
| `miwha-capture` | `mwmcp.capture_daemon:run` |
| `miwha-voice` | `mwmcp.voice_handler:run` |

---

## ⚠️ Important Warnings

1. **One client per DB**: Only ONE neonize process can use the same `bot.db` at a time. Do not run `miwha-mcp` and `miwha-capture` simultaneously using the same database.

2. **Empty whatsmeow contacts by default**: neonize does not force contact synchronization from the app. miwha builds its contact list from captured messages + JID/LID→PN resolution.

3. **MessageEv for received messages only**: Sending a message using `send_message` does not generate an event on the same client. To test capture, send a message to yourself or wait for a reply.

4. **ToS**: Automating WhatsApp may violate Meta Terms of Service. Personal and experimental use is at your own risk.

---

## 📝 License

MIT — free to use, but please respect WhatsApp terms of service.
