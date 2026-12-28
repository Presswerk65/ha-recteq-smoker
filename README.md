# recteq Smoker for Home Assistant

Controls a recteq pellet smoker (RT-590) **locally over your network** and shows it as a thermostat. The cloud is needed at most once, to read the local key.

> Unofficial project, not affiliated with recteq or Tuya.

## Warning

The thermostat entity can **switch on and ignite** the smoker. Only do so when someone is present and the smoker is in a safe place. Voice assistants and automations that control all thermostats reach the smoker too.

The entities do not replace a meat thermometer or supervision.

## Installation

1. HACS → ⋮ → **Custom repositories** → `https://github.com/Presswerk65/ha-recteq-smoker`, type **Integration**.
2. Download **recteq Smoker** and restart Home Assistant.
3. **Settings → Devices & services → Add integration → recteq Smoker**.
4. Read the local key with your recteq account or enter it yourself.

Without HACS: copy the folder `custom_components/recteq_smoker` to `config/custom_components` and restart.

The smoker has to be plugged in and connected to Wi-Fi during setup. Give it a fixed IP address in your router. Requires Home Assistant 2025.8 or newer.

## Entities

| Entity | Type | Meaning |
|---|---|---|
| Smoker | Climate | On/off, set point and actual temperature, 180–500 °F in steps of 5 °F |
| Status | Sensor | see below |
| Grill, Grill set point | Sensor | the same values as separate sensors |
| Probe A, Probe B | Sensor | meat probes |
| Probe A/B target | Number | 0 = no target, stored in Home Assistant |
| Probe A/B above target | Binary sensor | on if the target is > 0 and the probe is above it |
| Temperature unit | Select | °C or °F for all temperatures |
| Minimum feed rate | Number | lowest pellet feed in % |
| Temperature correction | Number | calibration of the grill sensor |
| Tolerance range | Number | new controller only, effect not documented |
| Power failure, Ignition failure, Temperature sensor failure | Binary sensor | faults reported by the controller |
| Temperature too low/high | Binary sensor | new controller only |

The entity names are available in English and German.

### Status

| Status | Meaning |
|---|---|
| Off | no connection, was switched off before (e.g. unplugged) |
| Ready | connected, switched off |
| Igniting | switched on, temperature has not risen by 20 °F yet (15 minutes at most) |
| Heating | on the way to the set point |
| Temperature reached | within 10 °F, only left again beyond 25 °F |
| Reheating | was at temperature and dropped, e.g. lid open or out of pellets |
| Cooling down | switched on, but hotter than the set point |
| Shutting down | switched off, grill still above 120 °F |
| Error | the controller reports a fault |
| Not reachable | connection lost while the smoker was running, or state unknown |

Igniting, reheating, cooling down and so on are calculated from the temperature curve and the set point. The smoker does not report them itself.

### °C and °F

The select **Temperature unit** switches all temperatures. The thermostat has one limitation: Home Assistant always labels thermostats with the unit of the system. If your system uses °C and you select °F, the thermostat shows the correct °F numbers, but labelled "°C". `climate.set_temperature` then expects °F as well. The attribute `display_unit` holds the actual unit. The sensors are always labelled correctly.

## If values are wrong

There are two controllers with different datapoints. The integration detects them itself:

| | New | Old |
|---|---|---|
| On/off | 1 or 2 | 1 |
| Set point / actual | 101 / 102 | 102 / 103 |
| Minimum feed rate | 103 | 104 |
| Probe A / B | 104 / 105 | 105 / 106 |
| Temperature correction | 106 | 107 |
| Faults | 108–110 | 109–111 |

**Configure** lets you set the layout and the unit delivered by the smoker manually. **Download diagnostics** contains the raw values (without the local key).

- **Frequently not reachable:** close the recteq app completely, the smoker often allows only one local connection.
- **Set point jumps back:** the controller ignores new set points while it is switched off. Switch it on first.
- **Local key invalid:** pairing the smoker again creates a new key. Home Assistant will then ask for it.

## Development

```bash
pip install pytest-homeassistant-custom-component tinytuya
python -m pytest
```

## Sources

- Cloud login: [macsux/homeassistant-recteq](https://github.com/macsux/homeassistant-recteq) (MIT)
- Datapoints: [data model of the RT-590](https://gist.github.com/iridris/cfca4b3c0d03974d722186bab7ba78db), [pdugas/recteq](https://github.com/pdugas/recteq), [LocalTuya table](https://gist.github.com/goldbattle/319fc8fc0d5d7e4fb0c337e426aaa5e3)
- Local protocol: [tinytuya](https://github.com/jasonacox/tinytuya)
