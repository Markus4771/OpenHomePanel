# OpenHomePanel – Projektbeschreibung und Übergabe für neue Chats

Stand: 20. Dezember 2026. Referenz: Quellcode auf main, Designprofil- und Backup-Erweiterung bis Commit 02f8abf. Diese Datei ist ein Einstieg; bei Änderungen immer den tatsächlichen aktuellen Repository-Stand prüfen.

## Startprompt für einen neuen Chat

> Ich entwickle OpenHomePanel, ein modulares Smart-Home-Informations- und Bedienpanel für Raspberry Pi und Debian/VM. Das Repository ist https://github.com/Markus4771/OpenHomePanel. Bitte lies README.md und docs/PROJEKTUEBERGABE.md sowie die für die aktuelle Aufgabe relevanten Quellcodedateien. Nutze den vorhandenen GitHub-Zugang für tatsächliche Änderungen, sofern verfügbar. Bestehende Funktionen, Konfigurationspfade, Dienstnamen und Sicherheitsgrenzen müssen erhalten bleiben. Home Assistant ist ausschließlich für Automatisierung und Heizungsregelung zuständig. Entwickle in kleinen nachvollziehbaren Schritten, ergänze Tests, dokumentiere Änderungen und nenne am Ende den tatsächlich erzeugten Commit sowie offene Prüfungen. Keine erfundenen Testresultate, keine lediglich angekündigten Änderungen. Ohne Schreibzugriff bitte transparent bleiben und einen konkreten Patch bereitstellen. Die Bedienung und Dokumentation sind deutschsprachig.

## Ziel und Architektur

OpenHomePanel entstand aus OpenHeatingControl. Es soll als kostengünstiges, modulares und ressourcenschonendes Panel eingesetzt werden. Das Panel zeigt rotierende HA-Informationen, Uhr/Datum, Sensoren, lokale Systemdaten und freigegebene HA-Bedienelemente. Keine lokale Heizungsregelung, keine Relaisausgänge, keine lokalen Zeitprogramme, keine eigene Wetter-/Kalenderdatenbank, kein eigener Broker, keine Automatisierungsengine. Home Assistant ist maßgeblich; keine Steuerung bei fehlender Verbindung. Unabhängige thermische Hardwareabsicherung und Aktorabschaltung sind erforderlich.

Zielplattform: Raspberry Pi Zero 2 W (AZ-Touch Pi0, ILI9341 320×240, XPT2046), auch Debian-VM/headless und alternative Displays. Python 3, Pillow, luma.lcd, MQTT paho, Standardbibliothek HTTP-Server; Web-Frontends in HTML/CSS/JavaScript ohne externes CDN. Bevorzugt keine unnötigen Abhängigkeiten. Gemeinsames Datenmodell für TFT und Web.

## Quellcodeorientierung

| Datei | Aufgabe |
|---|---|
| app/panel_core.py | Module, HA REST, Snapshot, begrenzte Befehlsverarbeitung |
| app/heating_ui.py | Physisches Display, Uhr, Rotation, Detailansicht, Touch, Systemmenü, Service-Lebenszyklus |
| app/panel_hardware.py | Display-/Touch-Treiber und Backlight |
| app/hardware_profile.py | Hardwareparameter und Validierung |
| app/touch_calibration.py | Fünf-Punkte-Kalibrierung |
| app/sensors.py | Modulare lokale Sensoren |
| app/mqtt_sensors.py | MQTT Discovery, Sensorstatus, Fleet-Anbindung |
| app/mqtt_display.py | MQTT-Steuerung des physischen Displays |
| app/sensor_diagnostics.py | Messwert-/Fehlerstatus |
| app/web_display.py / .html | Browserdarstellung, HTTP/HTTPS, LAN read-only |
| app/web_settings.py | Web-Konfiguration und TLS |
| app/web_admin.py / .html | Authentifizierte Admin-API und Untermenüs |
| app/admin_sensors.py / admin_system.py | Sensor-, MQTT- und Hardware-Konfiguration |
| app/admin_profiles.py | Benannte Hardwareprofile |
| app/admin_dashboard.py | Live-Status |
| app/panel_fleet.py / fleet_config.py | Multi-Panel, Telemetrie und bestätigte Vorschläge |
| app/admin_maintenance.py / admin_update.py | Versionsprüfung, Updates, Neustart und Journal |
| app/admin_backup.py | Lokale Konfigurationssnapshots |
| app/admin_tests.py | Abgesicherter Testprozess |
| app/watchdog.py | systemd-Watchdog |
| app/design.py | Gemeinsames Design, Validierung, Vorlagen |
| app/design_effects.py | Saisonale TFT-Animationen |
| tests/test_core.py / test_web.py | Unit- und lokale HTTP/TLS-Integrationstests |
| scripts/install.sh / update.sh / install-service.sh | Installation, Updates, Dienst |
| systemd/openheatingcontrol.service | Dauerbetrieb und Watchdog |
| config/*.example.json | Konfigurationsbeispiele |

## Kompatibilität und Betrieb

Repository: Markus4771/OpenHomePanel, Zweig main. Alte Installationen dürfen weiterhin im Verzeichnis ~/OpenHeatingControl liegen. Neue Installationen standardmäßig ~/OpenHomePanel. Systemd-Dienst heißt openheatingcontrol.service. Konfiguration bleibt ~/.config/openheatingcontrol/. Das ist absichtlich so; nicht ungefragt umbenennen oder migrieren.

Webdisplay Port 8765 (HTTP oder optional HTTPS), Administration Port 8766 (localhost HTTP via SSH oder HTTPS im privaten LAN). LAN-Webdisplay ohne Authentifizierung nur lesbar. Admin Basic-Auth, Origin-/Host-/CSRF-Prüfung, aktuelle CSRF-Tokens vor Schreibanfragen. Keine öffentliche Freigabe.

Update über Admin für reine Codeänderungen unter app/, config/, tests/, docs/ und README.md. Andere Änderungen per CLI bash scripts/update.sh. Kein beliebiger Shell-Befehl über die Weboberfläche. Keine Aktualisierung ohne bestätigten Commit und sauberen Git-Stand.

## Hardware

Bekanntes AZ-Touch-Profil: ILI9341 SPI0 CE0, XPT2046 SPI0 CE1, BCM DC22, Reset17, Backlight18 aktiv LOW, Touch IRQ27. PWM optional. Logische Zeichenfläche 320×240, alternative Displaytreiber skalieren bzw. passen an. Weitere Displayvarianten ST7789, ILI9488, framebuffer, none; Touch xpt2046 oder none. Treiberkompatibilität nicht pauschal als getestet behaupten.

Sensoren: MLX90614, PIR, SHT31, BH1750, Reed, BME280 (Linux IIO), DS18B20 (1-Wire), LD2410 digitaler OUT. Sensoren optional, MQTT Discovery, eindeutige IDs, Verfügbarkeit, lokale Diagnose. Kein UART-LD2410-Treiber. Pins und Buskonflikte validieren.

## Aktueller Entwicklungsstand

Fortgeschrittene Alpha; keine veröffentlichungsreife 1.0 behaupten. Auf Pi wurden Webadmin, Dashboard, Webdisplay HTTP/HTTPS, Codeupdates, Watchdog-Heartbeat, Untermenüs und die ersten Animationen praktisch bestätigt. Vor den jüngsten Design-/Animationsänderungen wurden 26/26 Unit-/Integrationstests über die Web-GUI erfolgreich ausgeführt. Die letzte Erweiterung um 16 weitere Motive ist implementiert, aber noch nicht praktisch bestätigt. HA-/MQTT-/Sensor-/Multi-Panel- und Neuinstallationsprüfungen sind nicht vollständig abgeschlossen.

Design: vier Vorlagen, individuelle Farben, Schriftgröße, Radius, zwei Layouts, schematische Vorschau, sofortige Übernahme auf TFT und Web. 20 dekorative Motive: snow, rabbit, leaves, stars, tree, santa, advent, fireworks, butterflies, rain, fish, fire, matrix, planets, hearts, balloons, sun, clouds, pumpkin, train. Modi off/auto; automatische Kalenderwahl, 10 Sekunden Aktivphase, 30/60/300/600 Sekunden Intervall, Intensität 10–100. TFT etwa 4 fps während Effekten, Browser Canvas; Effekte nur Startseite. Keine echte Wetter- oder HA-Ereignissteuerung der Animationen. Keine Vollbildanimationen.

## Backlog / nächste Schritte

1. Animationen: Mehrfachauswahl, wechselnde/zufällige Auswahl, individuelle Dauer, Geschwindigkeit, Größe, Zeitfenster und animierte Vorschau; weitere Motive (Küken, Bienen, Sternschnuppen, Gewitter, Konfetti, Müllauto, Energiefluss etc.). Kalenderanzeige von HA getrennt von dekorativer Datumsauswahl halten.
2. Animationen durch HA (Wetterzustände, Anwesenheit, Ereignisse; nur Anzeige) und optional MQTT-Steuerung; Vollbild-Bildschirmschoner mit sicherem Rücksprung; begrenzter Import eigener GIFs ohne ausführbaren Fremdcode.
3. Eigene Designprofile und JSON-Import/Export implementiert (app/design_profiles.py); Praxistest offen. Modulsymbole noch offen.
4. Zehn zusätzliche Tests in tests/test_design.py für Design, Animationen, Kalender, Profile und Backup implementiert (36 insgesamt, Ausführung offen); Browser-JS-Syntax und tatsächliche Darstellung prüfen. CPU-/RAM-Last auf Pi Zero 2 W messen. Alte 26 Tests erneut ausführen.
5. Backup-Auswahl um web.json, design.json und design-profiles.json erweitert. Format 2 neu, Format 1 erhält neue Dateien; Praxistest offen. Zugangsdaten separat sichern; keine Secrets in Exporten. Weitere Robustheitsprüfung für Touch-Kalibrierung, Fleet-Update und Installationswiederaufnahme.
6. Praktische HA-, MQTT-, Display-, Touch-, Sensor- und Multi-Panel-Tests; saubere Neuinstallation auf Pi und Debian-VM. Keine nicht getesteten Hardwaretreiber als garantiert unterstützt darstellen.
7. Dokumentation aktuell halten und erst nach Abnahme eine Beta-Version veröffentlichen.

## Arbeitsweise für weitere Entwicklung

- Vor Änderungen aktuelle Dateien aus GitHub lesen; keine alten Snippets als aktuellen Stand annehmen.
- Relevante Sicherheitsgrenzen beibehalten: lokale Automatisierung ausgeschlossen, LAN-Webdisplay read-only, Admin geschützt, keine ungeprüften Updatequellen.
- Bestehende Konfiguration rückwärtskompatibel halten; neue Optionen standardmäßig aus, soweit sinnvoll.
- Neue Funktionen modular entwickeln; physisches Display und Browser gemeinsam berücksichtigen.
- Testcode darf keine realen Heizungsbefehle/GPIO-Aktionen auslösen. Tests in temporärem HOME, feste Befehle, keine beliebige Shell-Eingabe.
- Commit und konkrete Testanleitung nennen. Praktische Ergebnisse nur nach tatsächlicher Prüfung bestätigen.
- Deutsche UI-Texte und Anleitungen pflegen. Benutzer bevorzugt tatsächliche Umsetzung statt wiederholter Planung.
- Passwörter, Tokens, private Schlüssel und kundenspezifische Netzwerkdetails niemals im öffentlichen Repository speichern.

## Weiterführende Dokumente

- [Installation](INSTALLATION.md)
- [Benutzerhandbuch](BENUTZERHANDBUCH.md)
- [README](../README.md)
