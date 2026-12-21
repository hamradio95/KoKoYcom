# 📻 KoKoYCOM Studio — Console Radio, SDR & Domotique

![Aperçu de l'interface KoKoYCOM Studio](screenshot.png)

> Interface web accessible (100 % clavier et lecteurs d'écran ARIA) pour le pilotage série CI-V via Hamlib (`rigctld`), l'analyse spectrale & Waterfall FI 10.7 MHz, le décodage numérique et le contrôle domotique.

## ✨ Fonctionnalités Principales
- **Pilotage Série CI-V TCP (`rigctld`) :** Contrôle complet de la fréquence (9 digits), des modes (`FM`, `WFM`, `AM`, `USB`, `LSB`, `CW`), du squelch et de 20 banques mémoires thématiques.
- **Waterfall & Spectre HD (FI 10.7 MHz) :** Visualisation spectrale fluide avec économie CPU (`⏸ Waterfall` et bascule automatique du dongle RTL-SDR).
- **Console Studio Sound Blaster MP3+ & Mumble Opus :** Mixeur audio multi-voies, tests de canaux (`800 Hz G / D / G+D`) et alertes sonores configurables (`Bips`, `Morse CW`, `Voix FR`).
- **Multi-décodeurs Numériques :** Intégration de `dsd-fme`, `multimon-ng` et `rtl_adsb` (**DMR, D-STAR, YSF, POCSAG, APRS, CW, ADS-B, DAB+**).
- **Station Remote & Domotique :** Séquence sécurisée d'alimentation `220V Amont + 12V Aval` (Shelly, Tasmota, MQTT) avec zéro charge CPU au repos.

## 📚 Documentation & Guides
- **[📖 Wiki Complet Utilisateur (`WIKI.md`)](WIKI.md)** — Installation, architecture `systemd`, banques mémoires et domotique.
- **[🤖 Fiche Technique de Reprise IA (`HANDOFF_IA.md`)](HANDOFF_IA.md)** — Contexte architecture, ports et conventions pour reprise instantanée.

## 🖼️ Ajouter votre propre photo de façade (Usage personnel local)
Pour des raisons de respect du droit d'auteur, aucune photographie issue de catalogues constructeurs n'est distribuée sur ce dépôt GitHub : par défaut, l'interface utilise la **façade vectorielle SVG libre de droits**.

Si vous possédez le récepteur et souhaitez afficher votre propre photographie en arrière-plan sur votre installation personnelle :
1. Préparez votre image au format PNG (dimensions idéales : **1380 × 510 pixels**).
2. Renommez le fichier en **`icr8500_clean.png`**.
3. Déposez-le simplement à la racine du répertoire de l'application sur votre Raspberry Pi (au même niveau que `ic-r8500-ui.html`). *(Ce fichier est automatiquement ignoré par `.gitignore` afin de ne jamais être republié).*

## ⚖️ Mentions Légales & Licence
- **Licence :** Code source publié sous licence libre **GNU GPL-3.0**.
- **Marques :** *Icom* et *IC-R8500* sont des marques déposées de *Icom Incorporated*, citées uniquement à titre de compatibilité technique.
