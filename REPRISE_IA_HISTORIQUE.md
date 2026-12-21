# KOKO IC-R8500 STUDIO — WIKIPÉDIA LIBRE & FIL DE REPRISE IA

## 1. ARCHITECTURE MATÉRIELLE & LOGICIELLE (100 % LIBRE)
- **Récepteur :** Icom IC-R8500 (0.1 – 2000 MHz, tous modes) piloté via port série RS-232C / CI-V (`9600 bauds`, câble FTDI USB `XXXXXXXX`) et démon permanent Hamlib `rigctld` (`127.0.0.1:4532`).
- **Analyse Spectrale Panoramique :** Sortie FI `10.7 MHz` arrière -> Clé RTL-SDR -> `rtl_tcp` (`127.0.0.1:1234`) -> `wf_stream.py` (WebSocket `:8091`, FFT 2048 points, span 2.4 MHz).
- **Chaîne Audio Studio & Diffusion :** Sortie `REC OUT` -> Carte Sound Blaster MP3+ (`plughw:MP3,0`) -> `mumble_hq.py` (Opus 96 kbps vers serveur Murmur `192.168.X.X:64738`, salon racine `Root`) + buffer visuel RAM `/dev/shm/af_live.bin`.
- **Décodeurs Numériques Libres :** `dsd-fme` (DMR TS1/TS2 & Color Code, C4FM/YSF, NXDN, D-STAR, P25), `multimon-ng` (POCSAG 512/1200/2400, FLEX, CW Morse, DTMF), `direwolf` (APRS 1200 bauds), `dump1090` (ADS-B 1090 MHz).

## 2. HISTORIQUE DES ÉVOLUTIONS & CORRECTIFS APPLIQUÉS
1. Remplacement des appels `rigctl` unitaires par le démon socket TCP `rigctld` (`4532`) pour éliminer les collisions CI-V.
2. Détourage HD (`1380x510`) de la façade IC-R8500 avec double mode (`Mode Photo` + `Mode Dessin` vectoriel SVG) et zonage complet des touches, jacks, potentiomètres et vernier VFO.
3. Unification du flux audio sur `mumble_hq.py` avec partage RAM `/dev/shm/af_live.bin` (suppression du conflit ALSA `dsnoop` et de la saturation CPU).
4. Intégration de l'analyseur spectral 2.4 MHz (échelles dB/MHz, repère rouge RX, clic/double-clic accord direct, mémorisation `localStorage`).

## 3. PROMPT DE REPRISE IMMÉDIATE POUR L'IA GOOGLE
> "Nous reprenons le projet KoKo IC-R8500 Studio sur raspberrypi (192.168.X.X:8090, dépôt Git /home/koko/icr8500-studio-git). L'architecture CI-V (rigctld :4532), le Waterfall SDR (:8091) et l'audio Mumble (salon Root) sont en place. Consulte /home/koko/icr8500-studio-git/REPRISE_IA_HISTORIQUE.md et poursuivons la feuille de route."
