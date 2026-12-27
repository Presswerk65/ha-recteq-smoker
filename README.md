# recteq Smoker für Home Assistant

Steuert einen recteq-Pelletsmoker (RT-590) **lokal im Netzwerk** und zeigt ihn als Thermostat an. Die Cloud wird höchstens einmal gebraucht, um den Local Key auszulesen.

> Inoffizielles Projekt, nicht mit recteq oder Tuya verbunden.

## Achtung

Über die Thermostat-Entität lässt sich der Smoker **einschalten und zünden**. Nur einschalten, wenn jemand dabei ist und der Smoker sicher steht. Sprachassistenten und Automationen, die alle Thermostate schalten, erreichen auch ihn.

Die Entitäten ersetzen kein Fleischthermometer und keine Aufsicht.

## Installation

1. HACS → ⋮ → **Benutzerdefinierte Repositories** → `https://github.com/Presswerk65/ha-recteq-smoker`, Typ **Integration**.
2. **recteq Smoker** herunterladen und Home Assistant neu starten.
3. **Einstellungen → Geräte & Dienste → Integration hinzufügen → recteq Smoker**.
4. Local Key mit dem recteq-Konto auslesen oder selbst eingeben.

HACS unterstützt nur öffentliche Repositories. Ohne HACS: den Ordner `custom_components/recteq_smoker` in das Verzeichnis `config/custom_components` kopieren und neu starten.

Der Smoker muss beim Einrichten am Strom und im WLAN sein. Gib ihm im Router eine feste IP-Adresse. Benötigt Home Assistant 2025.8 oder neuer.

## Entitäten

| Entität | Typ | Bedeutung |
|---|---|---|
| Smoker | Thermostat | Ein/Aus, Soll- und Isttemperatur, 180–500 °F in Schritten von 5 °F |
| Status | Sensor | siehe unten |
| Garraum, Garraum Sollwert | Sensor | dieselben Werte einzeln |
| Probe A, Probe B | Sensor | Fleischthermometer |
| Probe A/B Sollwert | Zahl | 0 = kein Sollwert, wird in Home Assistant gespeichert |
| Probe A/B Sollwert überschritten | Binärsensor | an, wenn Sollwert > 0 und Istwert > Sollwert |
| Temperatureinheit | Auswahl | °C oder °F für alle Temperaturen |
| Minimale Fördermenge | Zahl | kleinste Pelletzufuhr in % |
| Temperaturkorrektur | Zahl | Abgleich des Garraumfühlers |
| Toleranzbereich | Zahl | nur neue Steuerung, Wirkung nicht dokumentiert |
| Fehler Stromausfall, Zündung, Temperaturfühler | Binärsensor | Meldungen der Steuerung |
| Unter-/Übertemperatur | Binärsensor | nur neue Steuerung |

### Status

| Status | Bedeutung |
|---|---|
| Aus | keine Verbindung, war zuletzt ausgeschaltet (z. B. Stecker gezogen) |
| Bereit | verbunden, ausgeschaltet |
| Zünden | eingeschaltet, Temperatur noch nicht um 20 °F gestiegen (längstens 15 Minuten) |
| Heizen | auf dem Weg zum Sollwert |
| Temperatur erreicht | innerhalb von 10 °F, verlassen erst ab 25 °F Abweichung |
| Nachheizen | war schon auf Temperatur und ist abgefallen, z. B. Deckel offen oder Pellets leer |
| Abkühlen | eingeschaltet, aber heisser als der Sollwert |
| Fährt herunter | ausgeschaltet, Garraum noch über 120 °F |
| Fehler | die Steuerung meldet einen Fehler |
| Nicht erreichbar | Verbindung verloren, während der Smoker lief, oder Zustand unbekannt |

Zünden, Nachheizen, Abkühlen usw. sind aus Temperaturverlauf und Sollwert berechnet, der Smoker meldet sie nicht selbst.

### °C und °F

Die Auswahl **Temperatureinheit** stellt alle Temperaturen um. Beim Thermostat gibt es eine Einschränkung: Home Assistant beschriftet Thermostate immer mit der Einheit des Systems. Bei einem System in °C und Auswahl °F stehen dort die richtigen °F-Zahlen, aber mit «°C» dahinter. `climate.set_temperature` erwartet dann ebenfalls °F. Das Attribut `display_unit` nennt die tatsächliche Einheit. Die Sensoren sind immer richtig beschriftet.

## Wenn Werte nicht stimmen

Es gibt zwei Steuerungen mit unterschiedlicher Registerbelegung, die Integration erkennt sie selbst:

| | Neu | Alt |
|---|---|---|
| Ein/Aus | 1 oder 2 | 1 |
| Sollwert / Istwert | 101 / 102 | 102 / 103 |
| Minimale Fördermenge | 103 | 104 |
| Probe A / B | 104 / 105 | 105 / 106 |
| Temperaturkorrektur | 106 | 107 |
| Fehler | 108–110 | 109–111 |

Unter **Konfigurieren** lassen sich die Belegung und die Einheit, in der der Smoker liefert, von Hand setzen. Die Rohwerte stehen in **Diagnose herunterladen** (ohne Local Key).

- **Immer wieder nicht erreichbar:** recteq-App ganz schliessen, der Smoker erlaubt oft nur eine lokale Verbindung.
- **Sollwert springt zurück:** Ausgeschaltet ignoriert die Steuerung neue Sollwerte. Zuerst einschalten.
- **Local Key ungültig:** Nach einem neuen Pairing gilt ein neuer Key. Home Assistant fragt dann danach.

## Entwicklung

```bash
pip install pytest-homeassistant-custom-component tinytuya
python -m pytest
```

## Quellen

- Cloud-Anmeldung: [macsux/homeassistant-recteq](https://github.com/macsux/homeassistant-recteq) (MIT)
- Register: [Datenmodell der RT-590](https://gist.github.com/iridris/cfca4b3c0d03974d722186bab7ba78db), [pdugas/recteq](https://github.com/pdugas/recteq), [LocalTuya-Tabelle](https://gist.github.com/goldbattle/319fc8fc0d5d7e4fb0c337e426aaa5e3)
- Lokales Protokoll: [tinytuya](https://github.com/jasonacox/tinytuya)
