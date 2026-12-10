# Technical Specifications

Technical documentation for the Kospel Heater Home Assistant integration.

## Overview

This project provides a Home Assistant integration for Kospel electric heaters. Heater communication (Transport, Data, Service layers) is provided by the external [kospel-cmi-lib](https://pypi.org/project/kospel-cmi-lib/) package. This repository contains only the Home Assistant integration layer.

**Key Characteristics:**
- Uses `kospel-cmi-lib` for heater HTTP API communication
- Config flow choice: Network scan or Manual entry (C.MI or ModBus-over-HTTP)
- Standalone local HTTP simulator (`tools/simulator/`) for heater-free development & fault injection
- Entities: climate, number (room preset temperatures, **Configuration**), select (boiler max power, **Configuration**), sensors (including max power limit diagnostic), water heater
- `uv` for dependency management, `pytest` for testing

## Home Assistant Integration

### Naming Convention

- Internal code identifiers (entity translation keys, variable names, comments, tests) use English terminology.
- Device-library compatibility fields keep library naming where required (for example `ch_heating_status`, `dhw_heating_status`) and are mapped to English integration keys.
- User-facing labels are localized in translation files:
  - `strings.json`: English labels (`CH`, `DHW`)
  - `translations/pl.json`: Polish labels (`CO`, `CWU`)

### Import Rules

The integration uses **kospel-cmi-lib** for heater communication. Imports use absolute paths to the installed package:

```python
# Correct: Absolute imports from kospel-cmi-lib (installed via manifest requirements)
from kospel_cmi.controller.device import EkcoM3
from kospel_cmi.kospel.backend import HttpCmiBackend
from kospel_cmi.registers.enums import HeaterMode

# Device controller: backend only; strict_refresh ensures full register batch (see library)
controller = EkcoM3(backend=..., strict_refresh=True)

# Within integration: use relative imports
from .const import DOMAIN
from .coordinator import KospelDataUpdateCoordinator
```

kospel-cmi-lib is installed by Home Assistant when loading the integration (via `manifest.json` requirements). Integration modules within `custom_components/kospel/` use relative imports (`.`) for each other.

### Integration Structure

```
custom_components/kospel/
├── __init__.py          # Integration entry point
├── manifest.json        # requirements: aiohttp, kospel-cmi-lib
├── brand/               # Local brand images (Home Assistant 2026.3+)
│   ├── icon.png         # Square icon (light UI)
│   ├── logo.png         # Logo (light UI)
│   ├── dark_icon.png    # Square icon (dark UI)
│   └── dark_logo.png    # Logo (dark UI)
├── config_flow.py      # Configuration UI (Network scan or Manual HTTP entry)
├── coordinator.py      # Data update coordinator
├── climate.py          # Climate entity
├── number.py           # Number entities (room preset temperatures)
├── select.py           # Select entities (boiler max power step)
├── sensor.py           # Sensor entities
├── water_heater.py     # Water heater entity
├── const.py            # Constants
└── strings.json        # UI strings
```

### Transport

- **HTTP**: Connects over local HTTP to a real heater (`HttpCmiBackend` / `HttpModbusBackend`) or to the local HTTP simulator (`tools/simulator/`). Requires heater host/IP (and device ID for C.MI).

## Testing

### Test Structure

```
tests/
├── conftest.py                        # Shared fixtures (mock sessions, sample registers)
├── test_climate_entity.py             # Climate entity (HVAC modes, presets, temperature)
├── test_config_flow.py                # Config flow (all steps, validation, migration)
├── test_sensor_entity.py              # Sensor entities (temperatures, pressure, power)
├── test_number_entity.py              # Number entities (preset temperature read/write)
├── test_select_entity.py              # Select entity (boiler max power)
├── test_water_heater_entity.py        # Water heater entity
├── test_kospel_library_contract.py    # Library import contract verification
└── integration/                       # Integration tests
    ├── test_api_communication.py      # HTTP backend communication
    ├── test_simulator.py              # Local HTTP simulator end-to-end tests
    └── test_water_heater_registers.py # Water heater register-level tests
```

Library layer tests live in the [kospel-cmi-lib](https://github.com/JanKrl/kospel-cmi-lib) repository.

### Running Tests

```bash
uv sync --all-groups
uv run python -m pytest tests/ -v
```

## Dependencies

- **Runtime**: aiohttp, kospel-cmi-lib (pinned in manifest.json)
- **Development**: pytest, pytest-asyncio, pytest-cov, pytest-mock, aioresponses, pyyaml
- **Package manager**: `uv`

## References

- **Architecture**: [docs/architecture.md](architecture.md)
- **Schedules (Programator)**: [docs/schedules.md](schedules.md)
- **Advanced usage**: [docs/advanced-usage.md](advanced-usage.md)
- **AI agent context**: [AGENTS.md](../.agents/AGENTS.md)
