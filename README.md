# Upstox Trading Dashboard

A Django-based web application that integrates with the **Upstox Broker API v2/v3** to provide OAuth-based authentication, portfolio management (positions & holdings), and **real-time market data streaming** via WebSocket with Protobuf parsing.

---

## Table of Contents

- [Features](#features)
- [Architecture Overview](#architecture-overview)
- [Application Flow](#application-flow)
  - [1. OAuth 2.0 Authentication](#1-oauth-20-authentication)
  - [2. Portfolio & Profile Access](#2-portfolio--profile-access)
  - [3. Real-Time Market Data Streaming](#3-real-time-market-data-streaming)
- [Tech Stack](#tech-stack)
- [Project Structure](#project-structure)
- [Prerequisites](#prerequisites)
- [Installation & Setup](#installation--setup)
- [Environment Variables](#environment-variables)
- [API Endpoints](#api-endpoints)
- [How It Works — Deep Dive](#how-it-works--deep-dive)
  - [OAuth Token Lifecycle](#oauth-token-lifecycle)
  - [WebSocket Streaming Pipeline](#websocket-streaming-pipeline)
  - [Protobuf Message Schema](#protobuf-message-schema)
- [Screenshots](#screenshots)
- [License](#license)

---

## Features

| Category | Details |
|---|---|
| **Authentication** | OAuth 2.0 authorization code flow with CSRF-safe `state` parameter |
| **User Profile** | Fetch and display Upstox user profile data |
| **Portfolio** | View long-term holdings and short-term positions |
| **Live Market Data** | Real-time streaming via Upstox V3 WebSocket + Protobuf binary parsing |
| **Subscription Control** | Subscribe, unsubscribe, and change feed modes (LTPC, Full, Full D30, Option Greeks) from the UI |
| **SSE Bridge** | Server-Sent Events bridge that streams parsed WebSocket data to the browser |

---

## Architecture Overview

```
┌──────────────┐       OAuth 2.0        ┌──────────────────┐
│              │ ────────────────────▶   │  Upstox Auth API │
│   Browser    │ ◀──── redirect + code   │  (v2)            │
│              │                         └──────────────────┘
│              │       SSE Stream
│              │ ◀───────────────────┐
└──────┬───────┘                     │
       │ HTTP                        │
       ▼                             │
┌──────────────┐              ┌──────┴───────────┐        ┌──────────────────┐
│   Django     │──── feeds ──▶│  Feed Queue      │◀───────│  WebSocket       │
│   Views      │              │  (thread-safe)   │  parse │  Client (async)  │
│              │──── cmds ───▶│  Command Queue   │───────▶│  ↕ Upstox V3 WS  │
│              │              │  (asyncio)       │        └──────────────────┘
└──────────────┘              └──────────────────┘
       │
       ▼
┌──────────────┐
│  PostgreSQL  │  (UpstoxToken model)
└──────────────┘
```

---

## Application Flow

### 1. OAuth 2.0 Authentication

```
User clicks "Login With Upstox"
        │
        ▼
GET /  (login_view)
   ├── Generates a cryptographic `state` token (secrets.token_urlsafe)
   ├── Stores state in Django session
   └── Renders login.html with client_id, redirect_uri, state
        │
        ▼
Browser redirects to Upstox authorization dialog:
   https://api.upstox.com/v2/login/authorization/dialog
   ?response_type=code&client_id=...&redirect_uri=...&state=...
        │
        ▼
User authorizes → Upstox redirects to callback URL:
   GET /upstox/callback/?code=AUTHORIZATION_CODE&state=STATE
        │
        ▼
UpstoxCallbackView.get()
   ├── Validates `state` matches session (CSRF protection)
   ├── Calls UpstoxOAuthService.exchange_code_for_token(code)
   │     └── POST https://api.upstox.com/v2/login/authorization/token
   │         (sends client_id, client_secret, redirect_uri, grant_type)
   ├── Saves access_token, refresh_token, expires_in to PostgreSQL
   └── Redirects to /home/
```

### 2. Portfolio & Profile Access

Once authenticated, the stored access token is used to call Upstox REST APIs:

| View | API Endpoint | Description |
|---|---|---|
| `UpstoxProfileView` | `GET /v2/user/profile` | Fetches user profile (name, email, broker info) |
| `UpstoxHoldingView` | `GET /v2/portfolio/long-term-holdings` | Retrieves long-term stock holdings |
| `UpstoxPositionsView` | `GET /v2/portfolio/short-term-positions` | Retrieves intraday/short-term positions |

Each view retrieves the **latest** `UpstoxToken` from the database and attaches the `Authorization: Bearer <token>` header.

### 3. Real-Time Market Data Streaming

This is the most complex subsystem. The flow is:

```
Django startup (MarketdataConfig.ready())
        │
        ├── Checks for a valid access token in DB
        ├── Spawns a daemon thread
        │
        ▼
MarketDataWebSocketClient.start_in_thread()
        │
        ├── Creates a new asyncio event loop in the thread
        ├── Runs connect_and_listen() coroutine
        │
        ▼
connect_and_listen()
        │
        ├── Fetches access token from DB (via sync_to_async)
        ├── Follows any HTTP 301/302 redirects on the WS endpoint
        ├── Opens wss://api.upstox.com/v3/feed/market-data-feed
        ├── Sends initial subscription payload (JSON-encoded bytes)
        │     └── Default: NSE_INDEX|Nifty 50, NSE_EQ|RELIANCE (mode: full)
        │
        ├── Spawns 3 concurrent async tasks:
        │     ├── _recv_loop  → receives binary frames → Protobuf parse → Feed Queue
        │     ├── _cmd_loop   → reads Command Queue → sends to WebSocket
        │     └── _heartbeat  → periodic ping every 30s to keep alive
        │
        ▼
Browser (market_data.html)
        │
        ├── Opens SSE: GET /marketdata/market-data/stream/
        │     └── market_data_stream() → reads Feed Queue → yields JSON events
        │
        ├── JavaScript EventSource processes each event:
        │     ├── Parses JSON
        │     ├── Updates live table rows (LTP, Change%, LTQ, Greeks, Bids/Asks)
        │     └── Highlights price movement (green ↑ / red ↓)
        │
        ├── Subscribe/Unsubscribe/Change Mode buttons:
        │     └── POST to /marketdata/api/subscribe/ (or /unsubscribe/, /change-mode/)
        │           └── Builds payload → pushes to Command Queue → sent via WebSocket
        │
        ▼
    Live updating table with real-time market data
```

---

## Tech Stack

| Layer | Technology |
|---|---|
| Backend | Python 3, Django 3.2, Django REST Framework |
| Database | PostgreSQL |
| WebSocket | `websockets` (async Python library) |
| Serialization | Protocol Buffers (protobuf) — Upstox MarketDataFeedV3 |
| Real-time to Browser | Server-Sent Events (SSE) via `StreamingHttpResponse` |
| Frontend | HTML5, Vanilla CSS, Vanilla JavaScript |
| Config | `python-dotenv` for environment variable management |

---

## Project Structure

```
upstox/
├── manage.py                          # Django management entry point
├── requirements.txt                   # Python dependencies
├── .env                               # Environment variables (secrets)
│
├── upstox_project/                    # Django project configuration
│   ├── settings.py                    # Settings (DB, apps, Upstox credentials)
│   ├── urls.py                        # Root URL router
│   ├── wsgi.py                        # WSGI entry point
│   └── asgi.py                        # ASGI entry point
│
├── authentication/                    # OAuth & portfolio Django app
│   ├── models.py                      # UpstoxToken model (access/refresh tokens)
│   ├── views.py                       # Login, Callback, Profile, Holdings, Positions
│   ├── urls.py                        # App-level URL routing
│   ├── services/
│   │   └── oauth_service.py           # OAuth URL builder & token exchange logic
│   └── templates/
│       ├── login.html                 # Upstox login page (glassmorphism UI)
│       ├── home.html                  # Dashboard home (navbar + layout)
│       ├── upstox_profile.html        # User profile display
│       ├── upstox_Holding.html        # Long-term holdings table
│       └── upstox_positions.html      # Short-term positions table
│
└── marketdata/                        # Real-time market data Django app
    ├── apps.py                        # Auto-starts WebSocket client on ready()
    ├── views.py                       # SSE stream + subscribe/unsubscribe APIs
    ├── urls.py                        # App-level URL routing
    ├── protobuf/
    │   ├── MarketDataFeedV3.proto     # Protobuf schema (Upstox V3 feed)
    │   └── MarketDataFeedV3_pb2.py    # Auto-generated protobuf Python bindings
    ├── services/
    │   ├── websocket_clients.py       # Async WebSocket client (connect, recv, cmd, heartbeat)
    │   ├── parser.py                  # Protobuf → Python dict parser
    │   ├── subscription.py            # Builds JSON subscription payloads
    │   ├── token_helper.py            # Retrieves latest access token from DB
    │   ├── feed_queue.py              # Thread-safe queue (WebSocket → SSE bridge)
    │   └── command_queue.py           # Async queue (Django views → WebSocket)
    └── templates/
        └── market_data.html           # Live market data table with SSE + controls
```

---

## Prerequisites

- **Python** 3.8+
- **PostgreSQL** 12+
- **Upstox Developer Account** — [Register here](https://developer.upstox.com/) to get `client_id` and `client_secret`
- **protoc** (optional, only if regenerating protobuf bindings)

---

## Installation & Setup

```bash
# 1. Clone the repository
git clone <repository-url>
cd upstox

# 2. Create and activate a virtual environment
python3 -m venv venv
source venv/bin/activate

# 3. Install dependencies
pip install -r requirements.txt
pip install django djangorestframework python-dotenv requests websockets protobuf asgiref psycopg2-binary channels

# 4. Configure environment variables
cp .env.example .env   # or edit .env directly (see section below)

# 5. Create the PostgreSQL database
sudo -u postgres psql -c "CREATE DATABASE upstox_db;"
sudo -u postgres psql -c "CREATE USER upstox_user WITH PASSWORD 'your_password';"
sudo -u postgres psql -c "GRANT ALL PRIVILEGES ON DATABASE upstox_db TO upstox_user;"

# 6. Run migrations
python manage.py makemigrations
python manage.py migrate

# 7. Start the development server
python manage.py runserver
```

The app will be available at **http://127.0.0.1:8000/**.

---

## Environment Variables

Create a `.env` file in the project root with the following:

```env
# Upstox API Credentials
UPSTOX_CLIENT_ID=your_client_id
UPSTOX_CLIENT_SECRET=your_client_secret
UPSTOX_REDIRECT_URI=http://127.0.0.1:8000/upstox/callback/

# Django
DJANGO_SECRET_KEY=your_django_secret_key

# PostgreSQL Database
DB_NAME=upstox_db
DB_USER=upstox_user
DB_PASSWORD=your_db_password
DB_HOST=localhost
DB_PORT=5432
```

> **⚠️ Important:** Never commit your `.env` file to version control. Add it to `.gitignore`.

---

## API Endpoints

### Authentication & Portfolio

| Method | Endpoint | View | Description |
|--------|----------|------|-------------|
| GET | `/` | `login_view` | Login page with Upstox OAuth button |
| GET | `/home/` | `home` | Dashboard home (post-login) |
| GET | `/upstox/callback/` | `UpstoxCallbackView` | OAuth callback — exchanges code for token |
| GET | `/upstox/profile/` | `UpstoxProfileView` | Fetches & displays user profile |
| GET | `/upstox/positions/` | `UpstoxPositionsView` | Fetches short-term positions |
| GET | `/upstox/holdings/` | `UpstoxHoldingView` | Fetches long-term holdings |

### Market Data

| Method | Endpoint | View | Description |
|--------|----------|------|-------------|
| GET | `/marketdata/market-data/` | `market_data_view` | Live market data dashboard page |
| GET | `/marketdata/market-data/stream/` | `market_data_stream` | SSE endpoint — streams parsed feed data |
| POST | `/marketdata/api/subscribe/` | `api_subscribe` | Subscribe to instrument feeds |
| POST | `/marketdata/api/unsubscribe/` | `api_unsubscribe` | Unsubscribe from instrument feeds |
| POST | `/marketdata/api/change-mode/` | `api_change_mode` | Change subscription mode for instruments |

**Subscribe/Unsubscribe Payload Example:**

```json
{
  "instrumentKeys": ["NSE_INDEX|Nifty 50", "NSE_EQ|RELIANCE"],
  "mode": "full"
}
```

---

## How It Works — Deep Dive

### OAuth Token Lifecycle

1. **`UpstoxOAuthService.generate_login_url()`** — Constructs the Upstox authorization URL with `response_type=code`, `client_id`, `redirect_uri`, and an anti-CSRF `state` parameter.

2. **`UpstoxOAuthService.exchange_code_for_token(code)`** — POSTs to `https://api.upstox.com/v2/login/authorization/token` with the authorization code to receive an access token. Logs full error details on failure for debugging.

3. **`UpstoxToken` Model** — Persists tokens in PostgreSQL. All downstream services (profile, portfolio, WebSocket) retrieve the **latest** token via `UpstoxToken.objects.latest('created_at')`.

### WebSocket Streaming Pipeline

The market data pipeline uses a **dual-queue architecture** to bridge Django's synchronous world with the async WebSocket client:

| Queue | Type | Direction | Purpose |
|-------|------|-----------|---------|
| **Feed Queue** | `queue.Queue` (thread-safe) | WebSocket → Django | Carries parsed market data dicts to the SSE endpoint |
| **Command Queue** | `asyncio.Queue` | Django → WebSocket | Carries subscription/unsubscription payloads to the live socket |

**Lifecycle:**

1. `MarketdataConfig.ready()` fires on Django startup
2. Checks for a valid access token; if found, spawns a daemon thread
3. The thread creates a new `asyncio` event loop and runs `connect_and_listen()`
4. The WebSocket client connects with exponential backoff (1s → 30s cap)
5. Three concurrent tasks handle receiving, sending commands, and heartbeat pings
6. On the browser side, `EventSource` connects to the SSE endpoint which reads from the Feed Queue

### Protobuf Message Schema

The Upstox V3 feed sends **binary Protobuf** frames. The schema (`MarketDataFeedV3.proto`) defines:

| Message | Fields | Description |
|---------|--------|-------------|
| `FeedResponse` | type, feeds, currentTs, marketInfo | Top-level response wrapper |
| `Feed` | ltpc / fullFeed / firstLevelWithGreeks | Per-instrument data (oneof) |
| `MarketFullFeed` | ltpc, marketLevel, optionGreeks, marketOHLC, atp, vtt, oi, iv, tbq, tsq | Full depth market data |
| `IndexFullFeed` | ltpc, marketOHLC | Index-specific feed |
| `LTPC` | ltp, ltt, ltq, cp | Last Traded Price, Time, Quantity, Change% |
| `OptionGreeks` | delta, theta, gamma, vega, rho | Options analytics |
| `Quote` | bidQ, bidP, askQ, askP | Bid/Ask quote at a market level |
| `OHLC` | interval, open, high, low, close, vol, ts | Candlestick data |

The `MarketDataParser` class deserializes binary frames into Python dictionaries that are pushed to the Feed Queue.

---

## License

This project is for educational and personal use. Refer to the [Upstox API Terms](https://upstox.com/developer/api-documentation/) for usage restrictions.
