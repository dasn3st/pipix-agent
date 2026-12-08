#!/usr/bin/env python3
"""Eine Gefahrenliste fuer CLI und Bot: diese Befehle fragen auch im Automodus nach."""
import os
import re

GEFAEHRLICH = [re.compile(m, re.I) for m in (
    r'\b(reboot|poweroff|shutdown|halt)\b', r'\binit\s+[06]\b',
    r'systemctl\s+(reboot|poweroff|halt|stop|disable|mask|kill)\b',
    r'\brm\s+(-\S+\s+)*-\S*[rRf]', r'\b(mkfs\S*|wipefs|fdisk|sfdisk|parted|dd)\b',
    r'\b(passwd|chpasswd|userdel|deluser|usermod|visudo)\b', r'\b(chmod|chown)\s+-R\b',
    r'\b(apt|apt-get|dpkg)\s+(remove|purge|autoremove|-r|-P)\b',
    r'(curl|wget)\b[^|]*\|\s*(sudo\s+)?\w*sh\b', r'>\s*/dev/(sd|mmcblk|nvme)',
    r'\b(iptables|nft|ufw)\b.*(-F\b|flush|reset|disable)', r'\bcrontab\s+-r\b',
    r'\bkill(all)?\b.*\b(pipix|python|sshd?)\b', r':\(\)\s*\{',
    r'(' + re.escape(os.path.dirname(os.path.abspath(__file__))) + r'|~/pipix|\.config/pipix|/etc/systemd|/boot/|\.ssh/|/etc/(passwd|shadow|sudoers))',
)]


def ist_gefaehrlich(befehl):
    return any(m.search(str(befehl or '')) for m in GEFAEHRLICH)
