# Hotel MCP Server

An MCP server that turns "find me a hotel for a weekend in May" into a ranked list with **cash vs. points value already computed**. Plugs into Claude Desktop or Claude Code so you can ask in plain English and get a points-vs-cash recommendation grounded in live availability.

The current implementation targets Hyatt — its RSC payloads, its award chart, its property categories. The architecture (MCP server + browser-capture pipeline + per-stay CPP scoring) is loyalty-program-agnostic; adding Marriott, Hilton, or IHG support means swapping the capture addon and award chart, nothing else.

## What it does

```
You:    Find Hyatt hotels near Austin, TX for a weekend in May, 3 nights

Claude → calls find_hyatt_options
        ↓
hyatt-points-mcp:
  1. Geocode "Austin, TX"                  → lat/lng
  2. Resolve "a weekend in May, 3 nights"  → [(2026-05-09, 2026-05-12), ...]
  3. For each (check_in, check_out):
       Capture live hotel results from hyatt.com (see below)
  4. For each hotel:
       Compute CPP (cents per point) = (cash_rate × 100) / award_points
       If award_points missing → fall back to Hyatt's published award chart
       Tag: "Book with points" (CPP ≥ 2.0) | "Pay cash" | "Check Hyatt.com"
  5. Return a formatted list, sorted by CPP descending
```

Claude reads the list and tells you which property to book on points vs. cash, with the math shown.

## Why MCP

This is a [Model Context Protocol](https://modelcontextprotocol.io) server, not a chatbot or a web app. It exposes a single tool, `find_hyatt_options`, that any MCP-compatible client (Claude Desktop, Claude Code, etc.) can call. The LLM does the conversational reasoning ("what does 'a weekend in May' mean for this user?"); the server does the deterministic work (geocoding, date resolution, browser capture, CPP arithmetic).

## How the live capture works

Hyatt's site renders results via React Server Components — the underlying JSON isn't in a public endpoint. To get accurate live rates and award points, this server runs a one-shot capture pipeline:

1. **Spin up `mitmdump`** on `localhost:8080` with a custom addon (`hyatt_capture.py`) that watches for the RSC payload responses.
2. **Set macOS system proxy** to route Chrome through mitmproxy.
3. **Open Chrome** at the Hyatt search URL for the requested location + dates.
4. **The addon extracts** the RSC-encoded hotel array, parses it (cash rate, award points, category, address, distance), and writes a JSON cache file.
5. **Restore system proxy** and close the orchestration.
6. **Cache key:** `(location, check_in, check_out)`, TTL 4 hours — subsequent identical queries skip the browser entirely.

This is brittle (depends on Hyatt's RSC chunk format) and slow (~10–15s first capture per date window). It is the only way I've found to get the same numbers a human would see on hyatt.com.

> **⚠️ Personal-use disclaimer:** This violates Hyatt's ToS in spirit (automated access). Use it as a personal points-research tool, not at scale, not commercially.

## CPP valuation

For each hotel × date-window combination:

```
CPP = (cash_rate × 100) / award_points
```

Rules (see `valuation.py`):

- `CPP ≥ 2.0¢` → **Book with points** (you're getting at least 2¢ per point of value)
- `1.0¢ ≤ CPP < 2.0¢` → typically **Pay cash** unless you're points-rich
- `CPP < 1.0¢` for *all* hotels in the result → cash fallback recommendation
- Missing `award_points` → look up the property's category in Hyatt's published award chart (`award_chart.py`). If the chart returns a range (peak/standard/off-peak unknown), the option is flagged `fallback_range` and the recommendation defers to manual checking.

Multi-window queries (e.g. "any weekend in May") return a **matrix** comparing the same hotels across windows so you can see which weekend has the best deal.

## Project layout

```
hotel-mcp-server/
├── server.py              # MCP server, single tool: find_hyatt_options
├── geocoder.py            # Location string → lat/lng (Nominatim)
├── date_resolver.py       # "a weekend in May" → [(check_in, check_out)]
├── hyatt_capture.py       # mitmproxy addon — RSC extraction, JSON cache write
├── hyatt_client.py        # Orchestrates capture: proxy on, Chrome open, poll cache
├── award_chart.py         # Hyatt's category-to-points fallback chart
├── valuation.py           # CPP math, sorting, matrix evaluation, response formatting
├── pyproject.toml
├── uv.lock
└── tests/                 # 7 test files, ~50 tests
    ├── fixtures/raw_body.html  # Sample Hyatt page for parser tests
    ├── test_award_chart.py
    ├── test_date_resolver.py
    ├── test_geocoder.py
    ├── test_hyatt_capture.py
    ├── test_hyatt_client.py
    └── test_valuation.py
```

## Requirements

- Python 3.11+
- [`uv`](https://github.com/astral-sh/uv) package manager
- macOS (proxy management uses `networksetup`)
- Google Chrome
- mitmproxy CA certificate trusted in System Keychain (one-time setup below)

## Setup

```bash
git clone https://github.com/ShreyasSundar/hotel-mcp-server.git
cd hotel-mcp-server
uv sync
```

## One-time mitmproxy CA trust

Required so mitmproxy can intercept Hyatt's HTTPS traffic without Chrome screaming.

```bash
# 1. Start mitmproxy
~/.local/bin/mitmdump --listen-port 8080
```

In a second terminal:

```bash
# 2. Route macOS through the proxy (Wi-Fi service name; change if you use Ethernet)
networksetup -setwebproxy Wi-Fi localhost 8080
networksetup -setsecurewebproxy Wi-Fi localhost 8080
```

3. Open Chrome, visit **http://mitm.it**, download the macOS certificate.

```bash
# 4. Trust the cert in the system keychain
sudo security add-trusted-cert -d -r trustRoot \
  -k /Library/Keychains/System.keychain \
  ~/Downloads/mitmproxy-ca-cert.pem

# 5. Turn the proxy off (the server will turn it on per-capture)
networksetup -setwebproxystate Wi-Fi off
networksetup -setsecurewebproxystate Wi-Fi off
```

6. Stop mitmdump (`Ctrl-C`).

## MCP configuration

### Claude Desktop

Edit `~/Library/Application Support/Claude/claude_desktop_config.json`:

```json
{
  "mcpServers": {
    "hyatt": {
      "command": "uv",
      "args": ["--project", "/absolute/path/to/hotel-mcp-server", "run", "python", "server.py"]
    }
  }
}
```

### Claude Code (global)

Edit `~/.claude/mcp_servers.json`:

```json
{
  "hyatt": {
    "command": "uv",
    "args": ["--project", "/absolute/path/to/hotel-mcp-server", "run", "python", "server.py"]
  }
}
```

Restart the client after editing.

## Usage examples

Once configured, in any Claude conversation:

- *"Find Hyatt hotels near Austin, TX for a weekend in May"*
- *"Find Hyatt hotels near Chicago for early June, 3 nights"*
- *"Find Hyatt hotels near NYC, check in 2026-06-10, check out 2026-06-13"*
- *"Find Hyatt hotels near San Francisco for 6 days in July"*

The first call for a given location triggers the mitmproxy capture (you'll see Chrome briefly open); subsequent calls within 4 hours hit the cache.

## Running tests

```bash
uv run pytest -v
```

Tests cover: date-window resolution, geocoder error paths, award-chart lookups, mitmproxy addon parsing against a saved fixture, CPP math, matrix evaluation, and HyattHotel parsing edge cases.

## Status

Personal pet project, working as of 2026. Brittle to upstream site changes — if the targeted chain reorganizes its RSC chunks, `hyatt_capture.py` needs an update. Currently single-chain (Hyatt); the per-chain capture + award-chart split makes adding others a matter of writing a new addon and chart, not a rewrite.
