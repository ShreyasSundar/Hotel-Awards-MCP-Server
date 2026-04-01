# hyatt-mcp

MCP server for finding Hyatt hotels near a location and evaluating cash vs. points value using CPP (cents per point).

## Requirements

- Python 3.11+
- [uv](https://github.com/astral-sh/uv) package manager
- macOS (proxy management uses `networksetup`)
- Google Chrome
- mitmproxy CA certificate trusted in Chrome (one-time setup below)

## Setup

```bash
cd hyatt-mcp
uv sync
```

## First-time mitmproxy CA Trust

Run this once to allow mitmproxy to intercept HTTPS traffic from Chrome:

1. Start mitmproxy:
   ```bash
   ~/.local/bin/mitmdump --listen-port 8080
   ```

2. Set macOS system proxy (in a second terminal):
   ```bash
   networksetup -setwebproxy Wi-Fi localhost 8080
   networksetup -setsecurewebproxy Wi-Fi localhost 8080
   ```

3. Open Chrome and visit `http://mitm.it` — download the certificate for macOS

4. Install the certificate:
   ```bash
   sudo security add-trusted-cert -d -r trustRoot -k /Library/Keychains/System.keychain ~/Downloads/mitmproxy-ca-cert.pem
   ```

5. Restore your proxy settings:
   ```bash
   networksetup -setwebproxystate Wi-Fi off
   networksetup -setsecurewebproxystate Wi-Fi off
   ```

6. Kill mitmdump (Ctrl+C)

## MCP Configuration

### Claude Desktop

Add to `~/Library/Application Support/Claude/claude_desktop_config.json`:

```json
{
  "mcpServers": {
    "hyatt": {
      "command": "uv",
      "args": ["--project", "/path/to/hyatt-mcp", "run", "python", "server.py"]
    }
  }
}
```

Replace `/path/to/hyatt-mcp` with the absolute path to this directory.

### Claude Code (global)

Add to `~/.claude/mcp_servers.json`:

```json
{
  "hyatt": {
    "command": "uv",
    "args": ["--project", "/path/to/hyatt-mcp", "run", "python", "server.py"]
  }
}
```

## Usage

Once configured, ask Claude:

- "Find Hyatt hotels near Austin, TX for a weekend in May"
- "Find Hyatt hotels near Chicago for early June, 3 nights"
- "Find Hyatt hotels near NYC, check in 2026-06-10, check out 2026-06-13"
- "Find Hyatt hotels near San Francisco for 6 days in July"

## Running Tests

```bash
cd hyatt-mcp
uv run pytest -v
```
