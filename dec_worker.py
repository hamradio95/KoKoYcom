import subprocess, time, re, json, os, select, shutil

DEC_FILE, MODE_FILE = "/dev/shm/dec_frames.json", "/dev/shm/dec_mode.txt"
if not os.path.exists(MODE_FILE): open(MODE_FILE, "w").write("dmr")
frames = []

def push(mode, ts, cc, uid, msg):
    if frames and frames[0]["txt"] == msg and frames[0]["id"] == uid: return
    frames.insert(0, {"t": time.strftime("%H:%M:%S"), "m": mode, "cc": f"{ts} | {cc}", "id": uid, "txt": msg})
    del frames[50:]
    open(DEC_FILE, "w").write(json.dumps(frames))

def has(tool):
    return shutil.which(tool) is not None

def demod(rate):
    """Source IQ FI -> discriminateur FM -> PCM mono."""
    return f"OUT_RATE={rate} python3 /home/koko/iq_demod.py"

def mm(*mods):
    args = " ".join(f"-a {m}" for m in mods)
    return f"{demod(22050)} 2>/dev/null | multimon-ng -t raw {args} - 2>/dev/null"

def pipe(tool_cmd, rate=48000):
    return f"{demod(rate)} 2>/dev/null | {tool_cmd}"

def build_mode(m):
    """Retourne toujours (cmd_shell_ou_None, message_si_indisponible)."""
    m = m.lower()
    if m in ("dmr", "dpmr", "nxdn", "dstar", "ysf", "c4fm", "cafm", "p25", "auto", "voice"):
        if has("dsd-fme"):
            inner = f"{demod(48000)} | stdbuf -oL dsd-fme -fs -i - -o null -N 2>&1"
            inner = "TERM=xterm script -qefc '" + inner.replace("'", "'\\''") + "' /dev/null"
            return inner, None
        return None, "dsd-fme non installe"
    if m in ("pocsag", "flex", "pager", "eas"):
        return mm("POCSAG512", "POCSAG1200", "POCSAG2400", "FLEX", "FLEX_NEXT", "EAS", "AFSK1200", "AFSK2400", "DTMF"), None
    if m in ("cw", "morse"):
        return mm("MORSE_CW", "ZVEI1", "ZVEI2", "ZVEI3", "DZVEI", "PZVEI", "EEA", "EIA", "CCIR"), None
    if m == "afsk":
        return mm("AFSK1200", "AFSK2400", "AFSK2400_2", "AFSK2400_3", "UFSK1200", "FMSFSK", "CLIPFSK"), None
    if m == "aprs":
        if has("direwolf"):
            return pipe("direwolf -r 48000 -b 16 -n 1 -t 0 - 2>/dev/null", 48000), None
        return None, "direwolf non installe"
    if m == "m17":
        if has("m17-cli"):
            return pipe("m17-cli -i - 2>&1", 48000), None
        return None, "m17-cli non installe (compiler https://github.com/edmondsgilbertdesigns/m17)"
    if m == "tetra":
        return None, "TETRA : pas de decodeur leger sur Pi3B+ — utiliser KoKoPro4 (SDRTrunk/DSD+) ou gr-tetra sur DragonOS"
    if m in ("rtty", "ft8", "ft4", "wsjt"):
        return None, "RTTY/FT8/FT4 : WSJT-X trop lourd pour Pi3B+ -> delester sur KoKoPro4/DragonOS"
    if m in ("acars", "vacars", "vdl2"):
        return None, "ACARS/VACARS : acarsdec exige WAV seekable — non supporte ; VDL2 via vdlm2dec a evaluer"
    if m in ("adsb", "ads-b", "1090"):
        subprocess.run(["systemctl", "stop", "wf-stream.service"], check=False)
        subprocess.run(["pkill", "-9", "rtl_tcp"], check=False)
        time.sleep(0.6)
        return "rtl_adsb -f 10700000 -g 45", None
    subprocess.run(["systemctl", "start", "wf-stream.service"], check=False)
    if m in ("sonde", "meteo", "rs"):
        subprocess.run(["systemctl", "stop", "wf-stream.service"], check=False)
        return "rtl_fm -f 403000000 -s 48000 - | multimon-ng -t raw -a AFSK1200 -", None
    if m in ("ism", "433", "rtl433"):
        subprocess.run(["systemctl", "stop", "wf-stream.service"], check=False)
        return "rtl_433 -F json", None
    if m in ("gsm", "umts", "lte"):
        return None, "GSM : gr-gsm trop lourd pour Pi3B+ -> delester sur KoKoPro4/DragonOS"
    return None, f"mode '{m}' inconnu"

cur_proc, cur_mode, last_ts, last_cc = None, "", "TS1", "CC1"
while True:
    m = open(MODE_FILE).read().strip().lower() if os.path.exists(MODE_FILE) else "dmr"
    if m != cur_mode or cur_proc is None or cur_proc.poll() is not None:
        if cur_proc:
            try: cur_proc.kill()
            except Exception: pass
        cur_mode = m
        cmd, err = build_mode(m)
        if cmd:
            cur_proc = subprocess.Popen(["bash", "-c", cmd], stdout=subprocess.PIPE, text=True, errors="replace", bufsize=1)
            push(m.upper(), "SYS", "RDY", "PRÊT", f"Mode {m.upper()} actif (IQ FI)")
        else:
            cur_proc = None
            push(m.upper(), "SYS", "N/A", "ABSENT", err or "indisponible")
        time.sleep(0.5)
        continue
    if cur_proc is None:
        time.sleep(2.0)
        continue
    r, _, _ = select.select([cur_proc.stdout], [], [], 0.25)
    if not r: continue
    ln = cur_proc.stdout.readline().strip()
    ln = re.sub(r"\x1b\[[0-9;?]*[a-zA-Z]|\x1b[()][0-9A-B]|\x1b[=>]", "", ln)
    if not ln or any(x in ln for x in ("Audio In", "OSS", "Note:", "=====", "Enabled demodulators", "Available demodulators", "MBElib", "Build Version", "Enter", "Quit")): continue
    if "Slot 1" in ln or "TS1" in ln: last_ts = "TS1"
    if "Slot 2" in ln or "TS2" in ln: last_ts = "TS2"
    mcc = re.search(r"Color Code[=:\s]+(\d+)", ln, re.I) or re.search(r"\bCC[=:\s]+(\d+)", ln)
    if mcc: last_cc = "CC" + mcc.group(1)
    mts = re.search(r"\bTS[=:\s]+([12])\b", ln)
    if mts: last_ts = "TS" + mts.group(1)
    mtg = re.search(r"TGT[=:\s]+(\d+).*?SRC[=:\s]+(\d+)", ln)
    if mtg:
        push("DMR", last_ts, last_cc, f"TG {mtg.group(1)} <- {mtg.group(2)}", ln[:60])
    elif re.search(r"\bTG[=:\s]+\d+", ln):
        push("DMR", last_ts, last_cc, "TG", ln[:65])
    elif any(k in ln for k in ("Sync:", "DMR", "YSF", "C4FM", "NXDN", "D-STAR", "P25", "M17", "Voice", "Data", "POCSAG", "MORSE", "APRS", "ACARS", "RTTY", "FT8", "ZVEI", "EAS", "FLEX")):
        push(cur_mode.upper(), last_ts, last_cc, "TRAME", ln[:65])
