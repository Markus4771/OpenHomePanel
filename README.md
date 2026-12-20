# OpenHomePanel

Modulares Smart-Home-Informations- und Bedienpanel für Raspberry Pi und Debian-Systeme. Home Assistant bleibt die zentrale Automatisierungsinstanz. Keine lokale Heizungsregelung und keine Relaisausgänge.

## Entwicklungsstand

Fortgeschrittene Alpha-Version. Die Grundfunktionen, das Webdisplay und die Administration wurden auf Raspberry Pi praktisch erprobt. Neue Sensor-/Displaytreiber, Multi-Panel-Verteilung und Installationsassistent benötigen weitere Tests.

- Rotierende Informationsmodule mit individuellen Anzeigezeiten, Uhr und Datum.
- Home Assistant REST API für Zustände und ausdrücklich freigegebene Bedienfunktionen.
- MQTT Auto-Discovery, acht Sensortypen und optionale Displaysteuerung.
- Hardwareprofile, Touch-Kalibrierung, optionale PWM-Hintergrundbeleuchtung.
- Webdisplay, HTTPS-Administration, Live-Sensordiagnose, Watchdog und Konfigurationssicherung.
- Optionale Multi-Panel-Übersicht sowie Konfigurations- und Updatevorschläge mit Bestätigung am Zielgerät.

## Neuinstallation

Voraussetzung: Debian oder Raspberry Pi OS mit systemd, normaler Benutzer mit sudo-Rechten, Internetzugang zu Paketquellen und GitHub.

```bash
git clone https://github.com/Markus4771/OpenHomePanel.git
cd OpenHomePanel
bash scripts/install.sh
```

Der Assistent bietet AZ-Touch, Headless/Webpanel und Linux-Framebuffer an. Er richtet Python, Hardwareprofil, Webdienste und Systemd-Dienst ein. Bestehende Konfigurationsdateien werden nicht überschrieben. Bei einer VM wird Headless empfohlen. Beim Framebuffer sind ein unterstütztes /dev/fb0 und entsprechende Zugriffsrechte erforderlich. Weitere Display- und Sensorhardware kann zusätzliche Kernel-/GPIO-Konfiguration erfordern.

Administrator: `admin`. Passwort ausschließlich am Gerät auslesen:

```bash
cat ~/.config/openheatingcontrol/admin.password
```

Standardmäßig sind die Webdienste nur über localhost erreichbar. Für den Adminzugriff vom Arbeitsplatz:

```bash
ssh -L 8766:127.0.0.1:8766 BENUTZER@PANEL-IP
```

Dann http://127.0.0.1:8766/admin öffnen. Optional kann der Assistent HTTPS auf einer konkreten privaten LAN-Adresse einrichten. Das selbstsignierte Zertifikat vor dem Vertrauen anhand des angezeigten SHA-256-Fingerabdrucks überprüfen. Nicht öffentlich ins Internet freigeben.

## Bestehende Installation aktualisieren

Ältere Installationen behalten ihren bisherigen Verzeichnispfad und Dienstnamen:

```bash
cd ~/OpenHeatingControl
bash scripts/update.sh
```

Reine Codeupdates können alternativ in der Administration installiert werden. Änderungen an Installationsskripten, Systemd oder Abhängigkeiten erfordern das CLI-Update.

```bash
systemctl status openheatingcontrol --no-pager
journalctl -u openheatingcontrol -n 50 --no-pager
```

## Konfiguration und Sicherheit

Konfigurationsdateien: `~/.config/openheatingcontrol/`. Zugangsdaten-Dateien separat sichern und mit Modus 600 schützen. Home Assistant und MQTT werden anschließend über die Administration eingerichtet. Für mehrere Panels eindeutige MQTT-Geräte-IDs und passende Broker-ACLs verwenden. Konfigurations- und Updatevorschläge erfordern authentifiziertes MQTT mit TLS und lokale Zustimmung; Absenderangaben allein sind kein Identitätsnachweis.

Bei Verbindungsverlust werden HA-Daten als nicht verfügbar gekennzeichnet und Steuerbefehle gesperrt. Die unabhängige thermische Absicherung und ein geprüfter Abschaltmechanismus am Shelly sind vor Aktivierung der Heizung erforderlich.

## Offene Arbeiten

Automatisierte Tests, Hardware-/Integrationstests, Installationsprüfung auf frischem Debian/Raspberry Pi OS, weitere Dokumentation und abschließend das Designmodul.
