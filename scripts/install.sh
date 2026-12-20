#!/usr/bin/env bash
# Guided installation for Debian/Raspberry Pi OS, retaining existing settings.
set -euo pipefail
cd "$(dirname "$0")/.."
if [[ $EUID -eq 0 ]]; then echo "Bitte als normaler Benutzer mit sudo-Rechten starten."; exit 1; fi
if [[ ! -t 0 ]]; then echo "Interaktives Terminal erforderlich."; exit 1; fi
if ! command -v apt-get >/dev/null || ! command -v systemctl >/dev/null; then
    echo "Debian/Raspberry Pi OS mit systemd erforderlich."; exit 1
fi
command -v sudo >/dev/null || { echo "sudo fehlt."; exit 1; }
project=$(pwd -P)
user=$(id -un)
[[ "$project" =~ ^/[a-zA-Z0-9_./-]+$ && "$user" =~ ^[a-zA-Z0-9_-]+$ ]] || { echo "Nicht unterstützter Pfad oder Benutzername."; exit 1; }
echo "OpenHomePanel – Installationsassistent"
echo "Vorhandene Konfigurationen und Zugangsdaten bleiben erhalten."
cfg="$HOME/.config/openheatingcontrol"
if [[ -f "$cfg/hardware.json" ]]; then
    mode=existing
    echo "Vorhandenes Hardwareprofil wird beibehalten."
else
    echo "1) Raspberry Pi mit AZ-Touch (ILI9341 / XPT2046)"
    echo "2) Debian-VM / Headless / Webpanel"
    echo "3) Linux-Framebuffer (ohne Touch)"
    if [[ -r /proc/device-tree/model ]] && grep -aq "Raspberry Pi" /proc/device-tree/model; then default=1; else default=2; fi
    read -r -p "Betriebsart [$default]: " mode
    mode=${mode:-$default}
    [[ "$mode" =~ ^[123]$ ]] || { echo "Ungültige Betriebsart."; exit 1; }
fi
if [[ -f "$cfg/admin.json" || -f "$cfg/admin.password" ]]; then
    admin_bind=existing
    echo "Vorhandene Admin-Konfiguration bleibt erhalten."
else
    read -r -p "Admin-Zugriff: 1) SSH-Tunnel, 2) HTTPS im LAN [1]: " access
    access=${access:-1}
    case "$access" in
      1) admin_bind=127.0.0.1 ;;
      2)
        read -r -p "Feste private IPv4-Adresse dieses Geräts: " admin_bind
        python3 -c 'import ipaddress,sys; a=ipaddress.IPv4Address(sys.argv[1]); sys.exit(not(a.is_private and not(a.is_unspecified or a.is_loopback or a.is_link_local)))' "$admin_bind"
        ip -4 -o addr show | awk '{print $4}' | cut -d/ -f1 | grep -Fxq "$admin_bind" || { echo "Adresse ist diesem Gerät nicht zugeordnet."; exit 1; }
        ;;
      *) echo "Ungültige Auswahl."; exit 1 ;;
    esac
fi
echo "Installationspfad: $project"
echo "Betriebsart: $mode"
echo "Admin: $admin_bind"
read -r -p "Systempakete installieren und Dienst einrichten? [j/N]: " answer
[[ "$answer" =~ ^[jJyY]$ ]] || exit 0
sudo apt-get update
sudo apt-get install -y python3 python3-venv python3-pil fonts-dejavu-core git openssl ca-certificates iproute2
if [[ "$mode" == 1 ]]; then
    sudo apt-get install -y python3-spidev python3-smbus2
    if ! python3 -c 'import RPi.GPIO' 2>/dev/null; then
        sudo apt-get install -y python3-rpi.gpio
    fi
    for group in gpio spi i2c; do
        if getent group "$group" >/dev/null; then sudo usermod -aG "$group" "$user"; fi
    done
    if command -v raspi-config >/dev/null; then
        sudo raspi-config nonint do_spi 0
        sudo raspi-config nonint do_i2c 0
    fi
fi
python3 -m venv --system-site-packages .venv
.venv/bin/python -m pip install -r requirements.txt
umask 077
mkdir -p "$cfg"
.venv/bin/python - "$mode" "$admin_bind" <<'PY'
import json,sys,secrets,os,socket
from pathlib import Path
from app.hardware_profile import DEFAULT
root=Path.home()/".config/openheatingcontrol"
mode,bind=sys.argv[1:]
def write_new(name,data):
    p=root/name
    try:
        with p.open("x") as f:
            json.dump(data,f,indent=2,ensure_ascii=False)
            f.write("\n")
    except FileExistsError:
        pass
if mode!="existing":
    profile=dict(DEFAULT)
    if mode=="2": profile.update(display="none",touch="none")
    if mode=="3": profile.update(display="framebuffer",touch="none")
    write_new("hardware.json",profile)
    print("Hardwareprofil eingerichtet.")
write_new("web.json",{"enabled":True,"bind":"127.0.0.1","port":8765,"control":False})
if bind!="existing":
    write_new("admin.json",{"bind":bind})
    try:
        with (root/"admin.password").open("x") as f:
            f.write(secrets.token_urlsafe(24)+"\n")
        print("Neues Admin-Passwort erstellt (siehe unten).")
    except FileExistsError:
        pass
PY
if [[ "$admin_bind" != existing && "$admin_bind" != 127.0.0.1 ]]; then
    if [[ ! -e "$cfg/admin.key" && ! -e "$cfg/admin.crt" ]]; then
        openssl req -x509 -newkey rsa:3072 -sha256 -nodes -days 365 -keyout "$cfg/admin.key" -out "$cfg/admin.crt" -subj "/CN=$admin_bind" -addext "subjectAltName=IP:$admin_bind"
        chmod 600 "$cfg/admin.key"
    elif [[ ! -f "$cfg/admin.key" || ! -f "$cfg/admin.crt" ]]; then
        echo "Unvollständiges TLS-Schlüsselpaar – bitte manuell prüfen."; exit 1
    fi
fi
.venv/bin/python -c 'from app.panel_core import PanelCore; from app.hardware_profile import load; from app.web_admin import start_admin; PanelCore(); load()'
bash scripts/install-service.sh
echo
echo "Installation abgeschlossen."
echo "Admin-Benutzer: admin"
echo "Passwort lokal anzeigen: cat ~/.config/openheatingcontrol/admin.password"
if [[ "$admin_bind" == 127.0.0.1 ]]; then
    echo "SSH-Tunnel vom Arbeitsplatz: ssh -L 8766:127.0.0.1:8766 $user@<Panel-IP>"
    echo "Administration: http://127.0.0.1:8766/admin"
elif [[ "$admin_bind" != existing ]]; then
    echo "Administration: https://$admin_bind:8766/admin"
    echo "Selbstsigniertes Zertifikat: Fingerabdruck vor dem Vertrauen vergleichen."
    openssl x509 -in "$cfg/admin.crt" -noout -fingerprint -sha256
else
    echo "Vorhandene Admin-Adresse bleibt erhalten."
fi
if [[ "$mode" == 1 ]]; then
    echo "Falls SPI/I2C neu aktiviert wurden: Raspberry Pi neu starten."
fi
