# OpenHomePanel – Benutzerhandbuch

Stand: 20. Dezember 2026

OpenHomePanel zeigt Smart-Home-Informationen und ausdrücklich freigegebene Home-Assistant-Bedienelemente. Home Assistant bleibt die zentrale Automatisierungsinstanz. Das Panel besitzt keine eigene Heizungsregelung, Zeitprogramme oder direkte Relaissteuerung.

## 1. Panel bedienen

Auf dem Startbildschirm bleiben Uhr und Datum sichtbar. Informationsmodule wechseln standardmäßig alle 10 Sekunden. Mit Pfeiltasten oder Wischbewegungen manuell wechseln. Antippen eines Moduls öffnet die Details. Nach 30 Sekunden kehrt das Panel zur Übersicht zurück. Im physischen Display führt System zu Geräteinformationen und zur Displayabschaltung. Das Webdisplay besitzt zusätzlich eine Pause-Taste.

Bedienfunktionen sind nur für geeignete und ausdrücklich freigegebene HA-Entitäten verfügbar (select/input_select und climate-Solltemperatur). Bei fehlender Verbindung sind Befehle gesperrt. Die eigenen OpenHomePanel-Steuerbefehle sind im LAN-Webdisplay gesperrt. Originale HA-Ansichten sind optional und als Anzeige ausgelegt; ein separat geöffnetes HA-Dashboard unterliegt den HA-Benutzerrechten. Keine Sicherheits- oder Notfallfunktionen vom Panel abhängig machen.

## 2. Administration

Port 8766, Benutzer admin, Zugang über HTTPS im LAN oder localhost per SSH-Tunnel. Die linke Navigation enthält alle Menüpunkte; rechts wird die ausgewählte Seite angezeigt. Änderungen an HA, MQTT, Sensoren, Hardware und Webdisplay erfordern in der Regel einen Dienstneustart. Designänderungen werden beim regulären Zeichnen übernommen.

| Menüpunkt | Funktion |
|---|---|
| Übersicht | Live-Status, HA, MQTT, Sensoren, CPU, RAM, Speicher, Laufzeit, Softwarestand |
| Home Assistant | Serververbindung, Token, Entitäten laden |
| Informationsmodule | Titel, Entität, Attribut, Einheit, Reihenfolge, Dauer, Bedienfreigabe und optionaler HA-Dashboardpfad |
| Design | Farben, Schriftgröße, Layout, Animationen |
| MQTT | Broker, TLS, Geräte-ID, Freigaben |
| Multi-Panel | Geräteübersicht, Vorschläge für Konfiguration und Updates |
| Sensoren | Sensortyp, ID, Messintervall, Anschlüsse |
| Live-Sensordiagnose | Messwerte, Zeitstempel, Fehler, veraltete Messwerte |
| Display und Hardware | Treiber, GPIO, Kalibrierung, Hardwareprofile, PWM |
| Webdisplay | HTTP/HTTPS, Bind-Adresse, Port, optionale HA-Einbettung |
| Systemdiagnose | Systeminformationen, Schnittstellen |
| Wartung und Updates | Version prüfen, Dienst neu starten, Logs |
| Softwaretests | Lokale automatisierte Tests ausführen |
| Sicherung | Ausgewählte JSON-Konfigurationen sichern und wiederherstellen |

## 3. Home Assistant einrichten

1. Im HA-Benutzerprofil einen langlebigen Zugriffstoken erzeugen. Einen dafür geeigneten Benutzer mit möglichst geringen erforderlichen Berechtigungen nutzen.
2. Unter Home Assistant die Server-URL eingeben (Beispiel https://ha.example.org).
3. Token eintragen. HTTP nur in vertrauenswürdigen Netzen ausdrücklich freigeben.
4. Verbindung testen und Entitäten laden.
5. Speichern und Panel-Dienst neu starten.

Der Token wird in einer geschützten lokalen Datei abgelegt und nicht im Adminformular erneut angezeigt. Leeres Tokenfeld behält den vorhandenen Token für dieselbe Server-URL. Token bei Verdacht auf Missbrauch in HA widerrufen und ersetzen.

### Informationsmodule

Module hinzufügen oder entfernen, aktivieren, mit Pfeilen sortieren und individuell einstellen. Anzeigedauer 0 verwendet den globalen Wert; sonst 3–300 Sekunden. Die HA-Abfragezeit liegt zwischen 5 und 300 Sekunden.

Beispiele (Entitätsnamen an die eigene HA-Installation anpassen):

| Titel | Entität | Attribut |
|---|---|---|
| Wetter | weather.home | temperature |
| Müllabfuhr | sensor.naechste_muellabfuhr | leer |
| Hausmodus | input_select.hausmodus | leer |
| Fußbodenheizung | climate.fussbodenheizung | current_temperature |
| Energie | sensor.stromverbrauch | leer |
| Fenster | binary_sensor.fenster | leer |

Kalender, Wetter, Heizungsprogramme, Hausmodi und Ereignislogik in Home Assistant pflegen. Bei climate und select/input_select kann die Bedienung explizit aktiviert werden. Nicht unterstützte Entitäten bleiben lesbar.

### Originale Home-Assistant-Lovelace-Ansichten (experimentell)

Für Wetter, Energie, Kalender und andere originale Karten kann eine eigene Dashboardansicht in Home Assistant verwendet werden. Es wird die gesamte Ansicht eingebettet, nicht ein einzelnes Lovelace-Element aus einer beliebigen Seite.

1. In Home Assistant eine Dashboardansicht mit Panel-Layout und der gewünschten Karte erstellen.
2. Den relativen Browserpfad übernehmen, z. B. /dashboard-panel/wetter, oder die vollständige URL desselben konfigurierten HA-Ursprungs einfügen. Beim Speichern wird sie in einen relativen Pfad umgewandelt. Keine Abfrageparameter, Fragmente, Zugangsdaten oder Tokens eintragen.
3. Im OpenHomePanel-Informationsmodul den Pfad unter Originale HA-Ansicht hinterlegen. Entität für die normale TFT- und Ersatzanzeige beibehalten; eine längere Anzeigedauer, z. B. 30 Sekunden, kann beim Laden helfen. Speichern.
4. Unter Webdisplay Originale Home-Assistant-Ansichten einbetten aktivieren, speichern und Panel-Dienst neu starten.
5. Unter Webdisplay → HA-Ansichten: Diagnose die gespeicherten Einstellungen prüfen. Mit HA-Ansicht im Browser prüfen am Informationsmodul kann die Ansicht separat geöffnet werden.
6. Webdisplay öffnen. HA muss online und vom Browser erreichbar sein. Bei HTTPS-Webdisplay muss HA ebenfalls HTTPS nutzen. Im Browser separat bei HA anmelden.

Der Frame wird bei Modulwechsel oder Detailansicht entfernt; bei unverändertem Modul wird er nicht bei jeder Statusabfrage neu geladen. Die normale Entitätsanzeige und der Link In Home Assistant öffnen bleiben verfügbar. HA-Ansicht neu laden startet den Frame manuell neu. Die Lademeldung bestätigt nur ein Browser-Frame-Ereignis, nicht, dass die Karte tatsächlich sichtbar ist. Die Konfigurationsdiagnose prüft keine HA-Frame-Header und keine Browseranmeldung. Der Link öffnet die Ansicht separat. OpenHomePanel beschränkt die Frame-Quelle auf den konfigurierten HA-Ursprung, übergibt keinen Zugriffstoken und sperrt direkte Eingaben in den eingebetteten Frame (Sandbox, inert, pointer-events). Das ist keine Garantie für ein vollständiges HA-Leserecht; HA-Benutzerrechte und Dashboardaktionen bleiben maßgeblich. Keine pauschale Abschaltung von HA-Sicherheitsheadern oder Authentifizierung. Browser- und HA-Frame-Richtlinien können die Einbettung verhindern. Die Funktion wurde noch nicht mit einer realen HA-Installation abgenommen. Das Pillow-TFT zeigt weiterhin die normale Entität.

## 4. MQTT und Sensoren

MQTT ist zunächst deaktiviert. Host, Port (typisch 8883 bei TLS), Benutzername, Passwort und eindeutige Geräte-ID festlegen. TLS bevorzugen. Verbindung testen, speichern, neu starten. In Home Assistant muss MQTT Discovery aktiviert sein. Die Zugangsdaten sind pro Panel zu schützen; bei mehreren Geräten passende Broker-ACLs einrichten.

| Sensor | Schnittstelle / Besonderheit |
|---|---|
| MLX90614 | I²C, IR-Temperatur, typ. 0x5a |
| PIR | GPIO, Bewegung |
| SHT31 | I²C, Temperatur und Luftfeuchte, typ. 0x44 |
| BH1750 | I²C, Beleuchtungsstärke, typ. 0x23 |
| Reedkontakt | GPIO, Fenster/Tür, invertierbar |
| BME280 | Linux-IIO-Treiber, I²C, typ. 0x76 |
| DS18B20 | Linux-1-Wire, Serien-ID 28-… |
| LD2410 | Digitaler OUT-Pin, keine UART-Konfiguration |

Nur tatsächlich angeschlossene Sensoren aktivieren. GPIO-Nummern sind BCM-Nummern. Messintervall passend wählen, Kollisionen vermeiden. Geräte-ID und Sensor-ID dauerhaft eindeutig halten. Sensoren erscheinen über MQTT Auto-Discovery in HA; Verfügbarkeit und Messwerte werden gemeldet. Die meisten neuen Sensorvarianten sind implementiert, aber noch nicht praktisch auf allen Geräten erprobt.

Live-Sensordiagnose zeigt letzte Messung, Fehler und veraltete Werte. Bei deaktiviertem MQTT können lokale Sensoren weiterhin diagnostiziert werden.

Optional: Physische Displaysteuerung über MQTT aktivieren. Unterstützt Ein/Aus, Modulwahl, Rotation, Abschaltzeit und bei aktiviertem PWM die Helligkeit. Keine direkte Steuerung des Browserdisplays über diese MQTT-Entitäten.

## 5. Display und Hardware

AZ-Touch-Standardprofil für die bekannte Kombination ILI9341 und XPT2046. Weitere SPI-Treiber ST7789/ILI9488 und Linux-Framebuffer sowie Headless-Betrieb sind vorgesehen/implementiert; Hardwarekompatibilität jeweils prüfen. GPIO, SPI-CS, SPI-Geschwindigkeit, Drehung und Touch-Affinkoeffizienten lassen sich konfigurieren.

Touch-Kalibrierung starten, die fünf angezeigten Punkte antippen, Ergebnis prüfen und speichern. Vorherige Einstellungen werden gesichert. Nach dem Speichern neu starten. Hardwareprofile können benannt und geladen werden; Laden allein aktiviert ein Profil nicht. PWM-Helligkeit nur bei kompatibler Hardware einschalten.

## 6. Design und Animationen

Vier Vorlagen: Dunkel, Hell, Mitternacht und Kontrast. Farben für Hintergrund, Flächen, Text, Sekundärtext, Akzent und Warnung individuell einstellen. Schriftgröße 80–120 %, Eckenradius 0–16. Layout Standard oder Messwert im Fokus. Designvorschau prüfen, dann Design speichern. Für die animierte Vorschau Animation abspielen bzw. Stoppen verwenden; dies ändert das aktive Design nicht. Das physische Display und Webdisplay verwenden dieselben Einstellungen; das Administrationsdesign bleibt separat.

Unter Animationen und Effekte einen Effekt auswählen:

- Schneefall, Osterhase, Herbstblätter, Sternenhimmel
- Weihnachtsbaum, Weihnachtsmann, Adventskranz
- Feuerwerk, Schmetterlinge, Regen, Aquarium, Kaminfeuer
- Matrix, Sonnensystem, Herzen, Luftballons, Sonnenschein, Wolken, Halloween, Eisenbahn

Aus deaktiviert die Animationen. Automatisch wählt nach Datum/Jahreszeit, beispielsweise Advent im Dezember, Weihnachtsbaum 24.–26. Dezember, Feuerwerk an Silvester/Neujahr und Osterhase von 14 Tagen vor bis sieben Tage nach Ostern. Halloween am 31. Oktober, Herzen am 14. Februar. Übrige Zeiten nach Jahreszeit. Kein Abruf echter Wetterdaten für diese automatische Auswahl.

Zusätzlich stehen Abwechselnde Auswahl und Zufällige Auswahl mit einer Mehrfachauswahl der 20 Motive zur Verfügung. Die Reihenfolge entspricht der Anzeige der Auswahlfelder; der Zufallsmodus wählt stabil pro Zeitintervall und kann Motive wiederholen. Dauer 3–30 Sekunden, Geschwindigkeit 50–200 %, Größe 50–150 %, Intensität 10–100 % (vor allem Partikelanzahl), Wiederholung 30, 60, 300 oder 600 Sekunden. Aktiv ab/bis bestimmt ein tägliches Zeitfenster nach Panelzeit, gleiche Zeiten bedeuten ganztägig, Zeitfenster über Mitternacht sind möglich. Die Vorschau spielt gewählte Motive nacheinander; Auto demonstriert vier saisonale Motive. Die echte Wiedergabe folgt der serverseitigen Auswahl. Auf dem TFT bis ca. 4 Bilder/s, im Browser eigener Canvas-Timer. Effekte sind auf die Startseite begrenzt und pausieren bei ausgeschaltetem TFT bzw. in Detailansichten. Browser berücksichtigt reduzierte Bewegung. Die Motive sind kleine dekorative Szenen; kein Vollbild-Bildschirmschoner.

Unter Eigene Designprofile können bis zu 50 benannte Profile gespeichert, geladen, gelöscht und als JSON exportiert/importiert werden. Importdateien bis 32 KiB, keine ausführbaren Inhalte. Laden und Importieren aktivieren kein Design; danach ausdrücklich Design speichern. Überschreiben erfordert Bestätigung. Mehrfachauswahl, Zufallsmodus, tägliche Zeitfenster, Dauer, Geschwindigkeit, Größe und animierte Vorschau sind implementiert, praktische Prüfung offen. Eigener GIF-Import, HA-/MQTT-gesteuerte Effekte, freie Kalenderplanung und Vollbild-Bildschirmschoner sind noch nicht implementiert.

## 7. Multi-Panel

Für jedes Panel eindeutige Geräte-ID verwenden und denselben vertrauenswürdigen MQTT-Broker konfigurieren. Multi-Panel-Übersicht optional aktivieren. Telemetrie enthält Geräte- und Systemstatus, keine Zugangsdaten oder einzelnen Sensormesswerte. Erreichbarkeit ergibt sich aus Heartbeat und Brokerstatus.

Konfigurations- und Updatevorschläge erfordern zusätzlich aktivierte Sende-/Empfangsfreigaben, MQTT mit TLS und Benutzername sowie passende Broker-ACLs. Zielgerät muss Vorschläge lokal bestätigen. Konfigurationsvorschläge enthalten nur Informationsmodule/Anzeigezeiten und keine Zugangsdaten; Bedienfreigaben werden nicht übertragen. Updatevorschläge beziehen sich auf einen geprüften GitHub-Commit, keine beliebigen URLs. Keine automatische Masseninstallation. Multi-Panel-Funktionen sind noch nicht vollständig praktisch abgenommen.

## 8. Wartung und Sicherung

Versionsprüfung durchführen, Codeupdate bestätigen, Wiederverbindungsstatus kontrollieren. Für Abhängigkeiten/Systemdateien die [Installationsanleitung](INSTALLATION.md) beachten. Bei Bedarf Dienst neu starten und Protokoll lesen.

Softwaretests starten und Ergebnis abwarten. Tests dürfen gleichzeitig nicht erneut gestartet werden; administrative Updates/Neustarts sind während des Testlaufs gesperrt. Zuletzt wurden 36/36 Tests auf dem Raspberry erfolgreich ausgeführt (6,06 s). Inzwischen sind 47 Tests vorgesehen; der Lauf nach den jüngsten Änderungen ist noch nicht bestätigt. Aktuelle Version erneut prüfen. Kein Ersatz für Hardwaretests.

Sicherung erstellt lokale Konfigurationssnapshots. Vor Wiederherstellung wird ein Rücksicherungspunkt erstellt. Die Auswahl umfasst panel.json, mqtt.json, sensors.json, hardware.json, state.json und hardware-profiles.json. Neue Sicherungen (Format 2) enthalten zusätzlich web.json, design.json und design-profiles.json. Format 1 lässt diese Dateien unverändert. Zugangsdaten separat sichern. Sicherung auf demselben Gerät ist kein Ersatz für ein externes, verschlüsseltes Backup.

## 9. Sicherheit

Home Assistant bleibt für Automatisierungen, Sollwerte und Zeitprogramme zuständig. Keine lokale Notregelung. Bei realer Heizungsanlage unabhängige Temperaturbegrenzung und geprüfte Abschaltung am Aktor sicherstellen. LAN-Webdisplay ist auch bei HTTPS ohne Anmeldung lesbar. Adminzugang nie ungeschützt ins Internet freigeben. Passwörter und private Schlüssel nicht in GitHub, Screenshots oder Chats veröffentlichen.
