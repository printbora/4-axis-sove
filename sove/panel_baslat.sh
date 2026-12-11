#!/bin/bash
# SÖVE kontrol paneli. Kart sonradan takılsa da, söküp takılsa da kendiliğinden bağlanır.
# İsteğe bağlı: ./panel_baslat.sh /dev/ttyUSB0   (varsayılan: auto = CH340'ı USB kimliğinden bul)
cd "$(dirname "$0")/panel" && exec python3 sove_panel.py --port "${1:-auto}"
