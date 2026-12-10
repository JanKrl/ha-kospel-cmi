# Kospel Local HTTP Device Simulator

Standalone `aiohttp.web` simulator for testing the Home Assistant integration and `kospel-cmi-lib` locally over real HTTP without physical hardware.

Each simulator instance runs in **one** device mode at a time:
- `ekco_m3`: Exposes the Kospel C.MI HTTP API (`/api/dev`, `/api/dev/{id}/info`, `/api/dev/{id}/{start}/{count}`, `/api/dev/{id}/{reg}`).
- `ppe4`: Exposes the Kospel MODBUS-over-HTTP API (`/`, `/api/{start}/{count}`, `/api/write`).

## Running Locally

Start an `EKCO.M3` simulator on port `8080`:

```bash
uv run python -m tools.simulator --device ekco_m3 --host 0.0.0.0 --port 8080
```

Start a `PPE.4` simulator on port `8081`:

```bash
uv run python -m tools.simulator --device ppe4 --host 0.0.0.0 --port 8081
```

In Home Assistant, choose **Manual entry** → **C.MI module** (or **Built-in Wi-Fi (ModBus)**) and enter `127.0.0.1:8080` (or `kospel-sim:8080` inside Docker Compose).

## Control & Fault Injection API (`/_sim/*`)

Inspect current state and registers:

```bash
curl http://127.0.0.1:8080/_sim/state
```

Mutate live registers (e.g., simulate room temperature dropping to 19.5°C and active power at 4.0 kW):

```bash
curl -X POST http://127.0.0.1:8080/_sim/registers \
  -H 'Content-Type: application/json' \
  -d '{"0b4b": "c300", "0b46": "2800"}'
```

Inject faults to test coordinator debounce, strict refresh, and error handling:

```bash
# Return HTTP 500 on device endpoints
curl -X POST http://127.0.0.1:8080/_sim/fault \
  -H 'Content-Type: application/json' \
  -d '{"mode": "http_500"}'

# Simulate read timeout (10s delay)
curl -X POST http://127.0.0.1:8080/_sim/fault \
  -H 'Content-Type: application/json' \
  -d '{"mode": "timeout", "delay_s": 10}'

# Omit a required register from batch reads (triggers IncompleteRegisterRefreshError)
curl -X POST http://127.0.0.1:8080/_sim/fault \
  -H 'Content-Type: application/json' \
  -d '{"mode": "partial_read", "drop_registers": ["0b55"]}'

# Reject register writes
curl -X POST http://127.0.0.1:8080/_sim/fault \
  -H 'Content-Type: application/json' \
  -d '{"mode": "write_reject"}'
```

Reset registers and clear faults back to initial fixture:

```bash
curl -X POST http://127.0.0.1:8080/_sim/reset
```
