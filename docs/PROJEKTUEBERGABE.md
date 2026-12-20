# OpenHomePanel – Projektbeschreibung und Übergabe für neue Chats

Stand: 20. Dezember 2026. Referenz: Quellcode auf main, Quellcode-Stand bis Commit 7ee5257 (HA-Ansichten mit Diagnose und sechs neuen Tests). Diese Datei ist ein Einstieg; bei Änderungen immer den tatsächlichen aktuellen Repository-Stand prüfen.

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
| app/web_display.py / .html | Browserdarstellung, HTTP/HTTPS, LAN-eigene Steuerbefehle gesperrt, optionale Lovelace-Frames |
| app/web_settings.py | Web-Konfiguration und TLS |
| app/ha_dashboard.py | Ursprung, URL-Normalisierung und Konfigurationsdiagnose ohne Netzwerkzugriff |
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
| app/design_effects.py | Saisonale und Playlist-Animationen, Zeitwahl, Skalierung und begrenzte TFT-Zeichenbereiche |
| app/design_profiles.py | Benannte Designprofile, validierter JSON-Import/Export |
| tests/test_core.py / test_web.py / test_design.py | Unit-, lokale HTTP/TLS-, Design-, Playlist- und Backup-Tests |
| scripts/install.sh / update.sh / install-service.sh | Installation, Updates, Dienst |
| systemd/openheatingcontrol.service | Dauerbetrieb und Watchdog |
| config/*.example.json | Konfigurationsbeispiele |

## Kompatibilität und Betrieb

Repository: Markus4771/OpenHomePanel, Zweig main. Alte Installationen dürfen weiterhin im Verzeichnis ~/OpenHeatingControl liegen. Neue Installationen standardmäßig ~/OpenHomePanel. Systemd-Dienst heißt openheatingcontrol.service. Konfiguration bleibt ~/.config/openheatingcontrol/. Das ist absichtlich so; nicht ungefragt umbenennen oder migrieren.

Webdisplay Port 8765 (HTTP oder optional HTTPS), Administration Port 8766 (localhost HTTP via SSH oder HTTPS im privaten LAN). LAN-Webdisplay ohne Authentifizierung; eigene Panel-Steuerbefehle gesperrt. Optionale HA-Frames sind standardmäßig aus und auf Anzeige ausgelegt, getrennte HA-Anmeldung und HA-Rechte bleiben maßgeblich. Admin Basic-Auth, Origin-/Host-/CSRF-Prüfung, aktuelle CSRF-Tokens vor Schreibanfragen. Keine öffentliche Freigabe.

Update über Admin für reine Codeänderungen unter app/, config/, tests/, docs/, README.md und seit 1770ed7 NEUER_CHAT.md. Andere Änderungen per CLI bash scripts/update.sh. Kein beliebiger Shell-Befehl über die Weboberfläche. Keine Aktualisierung ohne bestätigten Commit und sauberen Git-Stand.

## Hardware

Bekanntes AZ-Touch-Profil: ILI9341 SPI0 CE0, XPT2046 SPI0 CE1, BCM DC22, Reset17, Backlight18 aktiv LOW, Touch IRQ27. PWM optional. Logische Zeichenfläche 320×240, alternative Displaytreiber skalieren bzw. passen an. Weitere Displayvarianten ST7789, ILI9488, framebuffer, none; Touch xpt2046 oder none. Treiberkompatibilität nicht pauschal als getestet behaupten.

Sensoren: MLX90614, PIR, SHT31, BH1750, Reed, BME280 (Linux IIO), DS18B20 (1-Wire), LD2410 digitaler OUT. Sensoren optional, MQTT Discovery, eindeutige IDs, Verfügbarkeit, lokale Diagnose. Kein UART-LD2410-Treiber. Pins und Buskonflikte validieren.

## Aktueller Entwicklungsstand

Fortgeschrittene Alpha; keine veröffentlichungsreife 1.0 behaupten. Auf Pi wurden Webadmin, Dashboard, Webdisplay HTTP/HTTPS, Codeupdates, Watchdog-Heartbeat, Untermenüs und die ersten Animationen praktisch bestätigt. Letzter vom Anwender bestätigter Testlauf: 36/36 in 6,06 Sekunden (nach Designprofilen/Backup). Fünf Playlist-Tests und sechs URL-/HA-Einbettungstests sind implementiert (47 insgesamt); Ausführung nach den neueren Änderungen noch offen. Die letzte Erweiterung um 16 weitere Motive ist implementiert, aber noch nicht praktisch bestätigt. HA-/MQTT-/Sensor-/Multi-Panel- und Neuinstallationsprüfungen sind nicht vollständig abgeschlossen.

Design: vier Vorlagen, individuelle Farben, Schriftgröße, Radius, zwei Layouts, schematische Vorschau, sofortige Übernahme auf TFT und Web. 20 dekorative Motive: snow, rabbit, leaves, stars, tree, santa, advent, fireworks, butterflies, rain, fish, fire, matrix, planets, hearts, balloons, sun, clouds, pumpkin, train. Modi off/auto/sequence/random und einzelne Motive; Mehrfachauswahl, serverseitig stabile Zufallsauswahl, automatische Kalenderwahl, Dauer 3–30 Sekunden, Geschwindigkeit 50–200 %, Größe 50–150 %, tägliche Zeitfenster (auch über Mitternacht), 30/60/300/600 Sekunden Intervall, Intensität 10–100. Animierte Admin-Vorschau mit Start/Stopp, begrenzte Zeichenbereiche. Eigene Designprofile bis 50, validierter JSON-Import/Export. TFT etwa 4 fps während Effekten, Browser Canvas; Effekte nur Startseite. Keine echte Wetter- oder HA-Ereignissteuerung der Animationen. Keine Vollbildanimationen.

### Originale Home-Assistant-Ansichten

Implementiert bis 7ee5257, experimentell, realer Test offen. Vollständige URLs des konfigurierten HA-Ursprungs werden beim Speichern in relative Pfade normalisiert. Authentifizierte GET-API /api/ha-dashboard liefert Konfigurationsdiagnose; Admin bietet Direktöffnung und Prüfung gespeicherter Einstellungen, Webdisplay Lademeldung und manuelles Neuladen. Keine Netzwerkprüfung oder Bestätigung sichtbarer Karten. Moduloption dashboard_path (relativer Pfad wie /dashboard-panel/wetter, keine vollständigen URLs, Query, Fragmente oder Tokens), separate Weboption ha_embed (default false). Webdisplay bildet URL aus konfiguriertem HA-Ursprung und Pfad, CSP frame-src nur für diesen Ursprung. HTTPS-Webdisplay unterdrückt HTTP-HA-Frames. Frame nur bei HA online und Startansicht, sandbox allow-scripts allow-same-origin, inert, pointer-events none; externer Link mit noopener noreferrer. Kein Proxy, keine Tokenweitergabe. Browser muss HA selbst erreichen und separat authentifiziert sein; HA kann Framing ablehnen. Keine Schutzheader pauschal deaktivieren. TFT native Entität als Ersatz. Noch kein Nachweis echter Wetterkarte im Frame. Fleet-Konfigurationsvorschläge übertragen dashboard_path derzeit nicht automatisch. Sechs Tests in tests/test_web.py prüfen URL-Normalisierung, ungültige Pfade/Ursprünge, Mixed Content, Standardfreigabe und CSP. Ausführung offen; echte Browserprüfung bei Modulwechsel ergänzen.

## Backlog / nächste Schritte

1. Originale HA-Karten praktisch testen: eigene Wetter-Panelansicht, HTTPS, Browseranmeldung, Frame-Richtlinien, Fallback und Performance. Bei blockiertem Frame sichere Alternativen prüfen, nicht Authentifizierung oder Schutzheader pauschal abschalten. Animationsverwaltung ist implementiert (Playlist, Zufall, Dauer, Geschwindigkeit, Größe, Zeitfenster, Vorschau); praktisch prüfen. Weitere Motive optional (Küken, Bienen, Gewitter, Konfetti, Müllauto, Energiefluss etc.). Kalenderanzeige von HA getrennt von dekorativer Datumsauswahl halten.
2. Animationen durch HA (Wetterzustände, Anwesenheit, Ereignisse; nur Anzeige) und optional MQTT-Steuerung; Vollbild-Bildschirmschoner mit sicherem Rücksprung; begrenzter Import eigener GIFs ohne ausführbaren Fremdcode.
3. Eigene Designprofile und JSON-Import/Export implementiert (app/design_profiles.py); Praxistest offen. Modulsymbole noch offen.
4. Alle 47 Tests erneut ausführen (36 zuletzt bestanden). Neue Einbettungstests ausführen und weitere Regressionstests für Skalierung und animierte Vorschau hinzufügen; Browser-JS-Syntax, tatsächliche Darstellung und CPU-/RAM-Last auf Pi Zero 2 W prüfen. Keine Testergebnisse erfinden.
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
