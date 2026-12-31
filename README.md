# StockOps

> Inventory operations and replenishment insights

![Python 3.10+](https://img.shields.io/badge/Python-3.10%2B-3776AB) ![SQLite](https://img.shields.io/badge/Storage-SQLite-003B57) ![Prototype](https://img.shields.io/badge/Status-Local%20prototype-7C3AED)

[Run locally](#run-locally) · [Attribution](ATTRIBUTION.md)

## Why StockOps?
Fragmented stock records make it hard to know what is available and what needs replenishment. StockOps gives a single-owner demonstration workspace for a catalog, stock movements and reorder insight.

### Highlights
- Search and manage SKUs, view balances and export catalog data.
- Record receive and dispatch movements, see inventory history.
- Review shortages and replenishment estimates from stock targets and unit costs.
- Local authentication, SQLite snapshot storage and revision conflict checks.
- A separate static browser-storage demo uses synthetic data only.

### Workspace preview
![StockOps desktop demo](demo-preview.png)

### Architecture
```mermaid
flowchart LR
    UI[Browser workspace] --> API[Python HTTP API]
    API --> AUTH[Single-owner sessions]
    API --> VALID[Snapshot validation and revisions]
    VALID --> DB[(SQLite workspace)]
    DEMO[Static demo] --> LS[(Browser storage / synthetic records)]
```

| Path | Purpose |
|---|---|
| `server.py` | Local API, authentication and SQLite storage |
| `index.html`, `login.html` | Private workspace entry points |
| `demo/` | Static browser-only sample |
| `tests/` | HTTP and browser test scripts |
| `Dockerfile.workspace` | Container configuration candidate |

**Verification:** local HTTP owner/authentication, validation, revision and restart-persistence checks passed. Browser and Docker production deployment are not verified. Business operations are client-side prototype simulations, not a production inventory ERP.

Standalone portfolio application prepared for Tharun Pranav with ChatGPT assistance. See ATTRIBUTION.md.

## Run locally
Python 3.10+; no runtime packages required.
1. `python server.py init-owner` — choose your own username and password (at least 12 characters). No default credentials.
2. `python server.py --port 8000` — open http://127.0.0.1:8000 and sign in.
3. To change credentials, stop the server and run `python server.py reset-owner`; all existing sessions are revoked. The workspace records remain.

The SQLite file contains workspace data and salted scrypt password hashes; keep it private and back it up with the server stopped. Sessions expire after 12 hours. This is a single-owner local application, not a multi-user service. Do not expose it directly to the internet. HTTPS and production security review are required for public backend deployment.

## GitHub
The Pages workflow is intended to publish the separate static demo with browser storage, not private records or credentials. Public demo hosting has not been verified. Do not publish the private backend or database through Pages.

## Test
Run `python tests/owner_test.py`. Browser integration is separately tested by `python tests/browser_test.py` after installing Playwright and Chromium.

Architecture: HTML/CSS/JS, Python HTTP and SQLite snapshot storage. Original Spring Boot code is not included. Business operations remain client-side simulations with server validation. Docker configuration is supplied but unverified; initialize owner in its persistent volume before starting.
