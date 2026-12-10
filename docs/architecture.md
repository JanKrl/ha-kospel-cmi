# Architecture

System architecture for the Kospel Heater Home Assistant integration.

```mermaid
graph TB
    subgraph Integration["custom_components/kospel (this repo)"]
        ConfigFlow[config_flow.py]
        Coordinator[coordinator.py]
        Const[const.py]
        ClimateEntity[climate.py]
        WaterHeaterEntity[water_heater.py]
        SensorEntity[sensor.py]
        BinarySensorEntity[binary_sensor.py]
        NumberEntity[number.py]
        SelectEntity[select.py]
    end

    subgraph Library["kospel-cmi-lib (external)"]
        EkcoM3[EkcoM3 / Ppe4 controller]
        Backend[HTTP backend]
        Registers[registers - decoders encoders enums utils]
    end

    subgraph External["External Systems"]
        HeaterAPI[Kospel Heater HTTP API]
    end

    ConfigFlow --> Coordinator
    Coordinator --> EkcoM3
    ClimateEntity --> Coordinator
    WaterHeaterEntity --> Coordinator
    SensorEntity --> Coordinator
    BinarySensorEntity --> Coordinator
    NumberEntity --> Coordinator
    SelectEntity --> Coordinator

    EkcoM3 --> Backend
    Backend --> Registers
    Backend --> HeaterAPI
```
