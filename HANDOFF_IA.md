# HANDOFF_IA — Guide de Reprise Rapide (Projet IC-R8500 Studio & Domotique)

## 1. Architecture Matérielle & Services Systemd (Raspberry Pi `raspberrypi`)
- **Récepteur :** Icom IC-R8500 piloté via Hamlib `rigctld -m 3042` sur `/dev/serial/by-id/usb-FTDI_FT232R_USB_UART_XXXXXXXX-if00-port0` à `9600 bauds` (Port TCP `4532`).
- **Sortie FI 10.7 MHz :** Clé RTL-SDR alimentant `wf-stream.service` (`wf_stream.py`, `480 kS/s` pour économiser le CPU, ports `1234` et `1235`).
- **Audio Studio :** Carte son USB Sound Blaster MP3+ + `mumble-hq.service` (`96 kbps`).
- **Serveur Web Principal :** `rx-agent.service` (`/home/koko/rx_agent.py`, Flask sur port `8090`).
  - Fichier source UI : `/home/koko/ic-r8500-ui.html` (toujours copier vers `/tmp/ic-r8500-ui_live.html` avec `chown koko:koko` après modification).
  - Moteur LCD Vectoriel : `/home/koko/lcd8500.js` (9 digits `fd1..fd9`, `fd1` calé à `x=240` pour afficher `1090.000.00` sans décalage).
- **Décodeurs Numériques :** `dec-worker.service` (`/home/koko/dec_worker.py` + `iq_demod.py` -> `dsd-fme` et `multimon-ng`), journal dans `/var/lib/rx_decoded.log`.

## 2. Fonctionnalités Implémentées
1. **Écran LCD & Façade :** Lecture temps réel via `/api/status` (`radio_freq()`), pavé numérique `4x4` calé sur la photo, barre VFO/Audio sur 2 lignes pleine largeur.
2. **Gestionnaire de 20 Banques Thématiques + AU (`localStorage: r8500_koko_v7`) :**
   - Priorité absolue aux fréquences `KOKO` (Relais RA, Val-d'Oise 95 DMR, POCSAG, Bus 93, FM Paris, DAB+ `6A/6D/9A/11B`, MeshCore `869.525`, ADS-B `1090`).
   - Colonnes : `CH`, `Fréq MHz`, `Mod` (`FM/WFM/AM/USB/LSB/CW/DMR/TETRA/POCSAG/D-STAR/YSF/DAB+`), `Pas`, `SQL`, `Nom LCD (8 car.)`, `Description`, `Scan`.
   - Sync bidirectionnelle IC-R8500 via `/api/mem?a=read|write|vmem|vvfo`.
3. **Économie CPU & Partage Dongle RTL-SDR :**
   - Boutons `⏸ Waterfall` et `⏸ Anim Audio (CPU)` en façade.
   - Bascule automatique libérant `wf-stream.service` lorsqu'un mode dongle direct (`adsb`, `ism`, `sonde`, `dab`) est sélectionné.
4. **Panneau Prises Connectées (220V Amont + 12V Aval) :** Préparé pour Zigbee2MQTT, RFXCOM 433 MHz, Shelly/Tasmota et Google Home.

## 3. Règles Strictes pour la Prochaine IA
- **Ne jamais modifier `rx_agent.py` sans redémarrer `systemctl restart rx-agent.service`** (ne jamais lancer `python3 rx_agent.py` en manuel en parallèle).
- **Toujours mettre à jour `/tmp/ic-r8500-ui_live.html`** après édition de `/home/koko/ic-r8500-ui.html`.
- **Garder le débit IQ à `480000` (`480 kS/s`)** dans `wf_stream.py` pour préserver le CPU du Pi.
- **L'utilisateur utilise un lecteur d'écran / navigation clavier :** maintenir les régions `aria-live`, le contraste sombre uniforme (pas de boutons blancs) et découper les scripts en petits blocs courts (< 25 lignes) pour PuTTY.

## 5. Temporisation Systemd Anti-Bagottement (Validée)
- `wf-stream.service` : `After=sound.target`, nettoie `/dev/shm/wf_*_off`, `ExecStartPre=/bin/sleep 5` (stabilisation RTL-SDR & MP3+).
- `rx-agent.service` : `After=rigctld-r8500.service wf-stream.service`, accorde `101.1 MHz WFM` et joue `kokorig_sound.py boot`.
- `mumble-hq.service` : `Wants=network-online.target`, `ExecStartPre=/bin/sleep 10`, `RestartSec=6` (évite tout bagottement réseau/ALSA au boot).
- `kokorig-bye.service` : joue `kokorig_sound.py reboot` avant `shutdown.target` / `reboot.target` / `alsa-restore.service`.
