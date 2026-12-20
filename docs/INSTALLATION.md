# OpenHomePanel – Installationsanleitung

Stand: 20. Dezember 2026 · fortgeschrittene Alpha-Version

## 1. Voraussetzungen

- Debian oder Raspberry Pi OS mit systemd, normaler Benutzer mit sudo-Rechten, Internetzugang zu Paketquellen und GitHub.
- Raspberry Pi mit AZ-Touch (erprobt: Pi Zero 2 W, ILI9341, XPT2046) oder Debian-VM als Webpanel ohne physisches Display.
- Für Linux-Framebuffer: unterstütztes /dev/fb0 und Zugriffsrechte. Weitere SPI-Displays sind implementiert, aber nicht auf allen Hardwarevarianten getestet.
- Home Assistant und optional ein MQTT-Broker (z. B. Mosquitto). Beide werden separat betrieben.
- Für LAN-Zugriff möglichst feste private IPv4-Adresse (z. B. DHCP-Reservierung). Keine öffentliche Portweiterleitung.

OpenHomePanel steuert keine Relais direkt und ersetzt keine unabhängige thermische Sicherheitsabschaltung. Hardware vor Verdrahtungsarbeiten spannungsfrei schalten; Pinbelegung und zulässige Spannungen anhand der jeweiligen Herstellerunterlagen prüfen.

## 2. Neuinstallation

Als normaler Benutzer anmelden, nicht als root. Falls Git noch fehlt:

```bash
sudo apt-get update
sudo apt-get install -y git python3
git clone https://github.com/Markus4771/OpenHomePanel.git
cd OpenHomePanel
bash scripts/install.sh
```

Der interaktive Assistent bietet:

1. AZ-Touch: ILI9341, XPT2046; installiert zusätzliche GPIO-/SPI-/I²C-Pakete und aktiviert SPI/I²C, sofern raspi-config vorhanden ist.
2. Debian-VM / Headless: kein physisches Display, Webpanel.
3. Linux-Framebuffer: /dev/fb0, ohne Touch.

Anschließend zwischen SSH-Tunnel (Standard) und HTTPS im LAN wählen. Bei HTTPS die tatsächlich am Gerät konfigurierte private IPv4-Adresse angeben. Installation mit j bestätigen. Der Assistent installiert die Systempakete, erstellt .venv mit den Python-Abhängigkeiten, legt fehlende Konfigurationen an und richtet den systemd-Dienst ein. Bestehende Konfigurationen bleiben erhalten. Bei neu aktivierten Schnittstellen oder Gruppenrechten ggf. den Raspberry Pi neu starten.

Der Installationsassistent ist implementiert; eine vollständige Neuinstallation auf allen unterstützten Plattformen ist noch nicht praktisch abgenommen.

## 3. Dienst prüfen

```bash
systemctl status openheatingcontrol --no-pager
systemctl show openheatingcontrol -p WatchdogUSec -p WatchdogTimestamp -p NRestarts
journalctl -u openheatingcontrol -n 50 --no-pager
```

Der Dienstname bleibt aus Kompatibilitätsgründen openheatingcontrol.service. Auch das Konfigurationsverzeichnis behält seinen bisherigen Namen. Ein Headless-Start ist zulässig; ein aktiver Dienst allein beweist nicht, dass die physische Displayhardware funktioniert.

## 4. Administration öffnen

Benutzername: admin. Passwort nur lokal am Panel auslesen:

```bash
cat ~/.config/openheatingcontrol/admin.password
```

Passwort nicht veröffentlichen; Passwortdatei und private Schlüssel müssen Modus 600 besitzen.

### Variante A: SSH-Tunnel (Standard)

Am Arbeitsplatz in einem Terminal:

```bash
ssh -N -L 8766:127.0.0.1:8766 BENUTZER@PANEL-IP
```

Im Browser http://127.0.0.1:8766/admin öffnen. Tunnel während der Benutzung offen lassen. Für das Webdisplay zusätzlich -L 8765:127.0.0.1:8765 verwenden, sofern es auf localhost gebunden ist.

### Variante B: HTTPS im LAN

Im Browser https://PANEL-IP:8766/admin öffnen. Das Installationsskript erstellt bei einer neuen LAN-Installation ein selbstsigniertes Zertifikat. Vor dem Vertrauen Fingerabdruck am Gerät prüfen:

```bash
openssl x509 -in ~/.config/openheatingcontrol/admin.crt -noout -fingerprint -sha256 -dates
```

Zertifikat muss zur verwendeten IP passen; ein selbstsigniertes Zertifikat kann eine Browserwarnung verursachen. Zertifikat rechtzeitig erneuern. Keine unüberlegte Freigabe über das Internet.

## 5. Webdisplay

Unter Konfiguration bzw. im Menü Webdisplay aktivieren, Bind-Adresse und Port festlegen. Standardport 8765. Bei LAN-Zugriff konkrete private IPv4-Adresse verwenden, keine Wildcard. HTTP ist Standard, HTTPS optional. HTTPS nutzt web.crt/web.key oder, falls beide nicht existieren, admin.crt/admin.key. Der Schlüssel muss Modus 600 besitzen. Speichern und unter Wartung und Updates den Dienst neu starten.

- HTTP: http://PANEL-IP:8765/
- HTTPS: https://PANEL-IP:8765/

Bei aktiviertem HTTPS ausschließlich die HTTPS-Adresse benutzen. Webdisplay im LAN ist ohne Anmeldung lesbar und erlaubt keine eigenen OpenHomePanel-Steuerbefehle. Es darf nicht öffentlich exponiert werden.

### Optionale originale Home-Assistant-Ansichten

Die experimentelle Funktion benötigt keine zusätzlichen Python-Pakete. Im HA-Dashboard eine eigene Ansicht mit einer Karte im Panel-Layout erstellen, den relativen Pfad (z. B. /dashboard-panel/wetter) oder die vollständige URL desselben HA-Ursprungs im Informationsmodul hinterlegen, speichern. Vollständige URLs werden beim Speichern in relative Pfade umgewandelt. Unter Webdisplay die Option Originale Home-Assistant-Ansichten einbetten aktivieren, speichern und Dienst neu starten. Die Funktion ist standardmäßig aus. Nur der konfigurierte HA-Ursprung wird als Frame-Quelle zugelassen. Bei HTTPS-Webdisplay ist HTTPS auch für die HA-Ansicht nötig. Der Browser muss HA erreichen und sich separat anmelden; der Panel-Token wird nicht weitergereicht. HA-Frame-Schutz, Browser-Cookies oder Zertifikatsprobleme können die Anzeige blockieren. Keine Schutzmechanismen pauschal abschalten. Der Frame ist auf Anzeige ausgelegt; der Link öffnet HA separat mit dessen normalen Benutzerrechten. Auf TFT bleibt die Entitätsanzeige erhalten. Unter Webdisplay → HA-Ansichten: Diagnose → Gespeicherte Einstellungen prüfen werden Freigabe, HA-Adresse und HTTP-/HTTPS-Konflikte angezeigt. Die Prüfung führt keine Netzwerkabfrage durch und bestätigt keine sichtbare Karte. Siehe Benutzerhandbuch; realer Integrationstest steht noch aus.

## 6. Hardware und Home Assistant

Unter Display und Hardware das passende Profil auswählen. AZ-Touch-Standard verwendet BCM GPIO22 (DC), GPIO17 (Reset), GPIO18 (Backlight aktiv LOW), GPIO27 (Touch-IRQ), SPI0 CE0 für Display und CE1 für Touch. Abweichende Hardware nur nach Datenblatt konfigurieren. Touch bei Bedarf kalibrieren. PWM ist optional und standardmäßig aus.

Home Assistant: Server-URL und langlebigen Zugriffstoken eingeben, Verbindung testen, Entitäten auswählen und speichern. HTTPS bevorzugen. Unverschlüsseltes HTTP muss ausdrücklich erlaubt werden. MQTT anschließend separat konfigurieren; erst danach benötigte Sensoren aktivieren. Details im [Benutzerhandbuch](BENUTZERHANDBUCH.md).

## 7. Updates

Reine Codeupdates über Wartung und Updates prüfen, installieren und auf bestätigten Neustart warten. Änderungen an Systemdateien, Abhängigkeiten oder Installationsskripten per CLI:

```bash
cd ~/OpenHomePanel
bash scripts/update.sh
```

Bei älteren Installationen stattdessen cd ~/OpenHeatingControl. Lokale Änderungen vorher prüfen; kein erzwungenes Überschreiben. Seit Commit 1770ed7 ist auch NEUER_CHAT.md im Webupdate erlaubt. Bei älteren Versionen, die deshalb ein Update ablehnen, einmalig das SSH-Updateskript ausführen. Der Updateassistent setzt einen sauberen main-Zweig und die offizielle HTTPS-Remote-Adresse voraus. Vor größeren Änderungen eine Konfigurationssicherung erstellen und Zugangsdaten separat geschützt sichern.

## 8. Softwaretests

In der Administration System → Softwaretests → Alle Softwaretests starten. Alternativ:

```bash
cd ~/OpenHomePanel
.venv/bin/python -m unittest discover -s tests -v
```

Die Webausführung nutzt einen getrennten Prozess, temporäres HOME und ein Zeitlimit von 90 Sekunden. Die Tests ersetzen keine realen Sensor-, HA-, MQTT- oder Installationsprüfungen.

## 9. Fehlerbehebung

| Problem | Prüfen |
|---|---|
| Admin nicht erreichbar | Dienststatus, Bind-Adresse, SSH-Tunnel, Port 8766, admin.password und TLS-Dateien |
| SSL_ERROR_RX_RECORD_TOO_LONG | HTTP/HTTPS-Schema passend zur Einstellung, besonders Port 8765 |
| Display bleibt dunkel | Hardwareprofil, SPI, GPIO-Rechte, Backlight-Polarität, Dienstprotokoll |
| HA offline | URL, Token, Zertifikat, Netzwerk, HTTP-Freigabe |
| Originale HA-Ansicht leer | Relative Ansicht, Freigabe, Neustart, HA-Onlinezustand, HTTPS, Browseranmeldung, Frame-Richtlinien; direkten Link testen |
| MQTT nicht verbunden | Broker, Port, TLS, Zugangsdaten, ACL |
| Sensor fehlt | aktiviert, korrekte GPIO/I²C/1-Wire-Konfiguration, Treiber und Live-Sensordiagnose |
| Update abgelehnt | Git-Stand, lokale Änderungen, Remote, laufende Tests, ggf. CLI-Update |
| HTTP 403 nach Neustart | Adminseite aktualisieren; aktuelle Software holt CSRF-Token vor Schreibanfragen |

Diagnosekommandos:

```bash
ip -4 addr show
ss -ltn
ls -l /dev/spidev* /dev/i2c* /dev/fb* 2>/dev/null
git status
git rev-parse --short HEAD
```

## 10. Konfiguration sichern

Konfiguration liegt in ~/.config/openheatingcontrol/. Die Admin-Sicherung enthält ausgewählte JSON-Konfigurationen, nicht die Passwort-, Token- oder Zertifikatsdateien. Neue Sicherungen (Format 2) enthalten zusätzlich web.json, design.json und design-profiles.json. Bei Wiederherstellung älterer Sicherungen (Format 1) bleiben diese drei Dateien unverändert. Deshalb das gesamte Konfigurationsverzeichnis zusätzlich geschützt und verschlüsselt sichern. Wiederherstellung nur auf passender Hardware und unter dem vorgesehenen Dienstbenutzer; Rechte der Schlüssel und Tokens erhalten.
