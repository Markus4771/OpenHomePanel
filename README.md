# OpenHeatingControl

Modulares Smart-Home-Bedienpanel für Raspberry Pi Zero 2 WH und AZ-Touch (320 × 240). Home Assistant soll künftig die zentrale Heizungsregelung und Hausautomation übernehmen.

## Aktueller Entwicklungsstand (V0.3.0 in Entwicklung)

- Display, Touch-Kalibrierung, Hintergrundbeleuchtung und Systemdienst.
- Rotierende Infostartseite mit Uhr, Datum und sechs Informationsmodulen.
- Antippen öffnet Moduldetails; Pfeile und Wischgesten wechseln das Modul.
- Keine lokale Sollwertregelung, kein aktives lokales Wochenprogramm und keine simulierten Heizwerte im Panel.

Der aktuelle Umbau und die Wischgesten müssen noch am Raspberry Pi getestet werden. Es gibt noch keine aktive Home-Assistant-Anbindung oder echte Heizungsansteuerung.

## Installation und Aktualisierung

Erstinstallation: `bash scripts/install.sh`, anschließend `bash scripts/install-service.sh`.

Bestehende Installation aktualisieren:

```bash
cd ~/OpenHeatingControl
bash scripts/update.sh
```

Status: `systemctl status openheatingcontrol`.

## Roadmap

| Version | Ziel |
| --- | --- |
| 0.3.0 | Modulare Startseite, Seitennavigation und konfigurierbare Module |
| 0.4.0 | Bidirektionale Home-Assistant-Anbindung, MQTT, Hausmodus |
| 0.5.0 | MLX90614, Heizungsintegration und Wochenprogramm in Home Assistant |
| 0.6.0 | Wetter, Außentemperatur, Müllabfuhr, Alarmstatus und Energie |
| 0.7.0 | Webkonfiguration für Module und Entitätszuordnung |
| 1.0.0 | Sicherheit, Installation, Dokumentation und Gehäuse |

## Zielarchitektur und Sicherheit

Home Assistant übernimmt die Heizungsregelung und Wochenprogramme. Das Panel übernimmt Anzeige, Bedienung und Temperaturmessung. Eine lokale Ersatzregelung ist nicht vorgesehen. Bei Verbindungsverlust sollen Daten als nicht verfügbar gekennzeichnet und Steuerbefehle gesperrt werden. Eine unabhängige thermische Absicherung und ein geprüfter Abschaltmechanismus am Shelly sind vor Aktivierung der Heizung erforderlich.

Bis dahin bleiben alle Heizungs-Ausgänge deaktiviert.
