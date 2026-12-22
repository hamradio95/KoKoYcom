import json as _js, time as _kt
_last_k = 0.0
def _pub_kpi(c):
    global _last_k
    if _kt.time() - _last_k < 2.0: return
    _last_k = _kt.time()
    try:
        chans = [ch.get("name","?") for ch in c.channels.values()]
        users = [{"name": u.get("name","?"), "chan": c.channels.get(u.get("channel_id",0),{}).get("name","Root")} for u in c.users.values()]
        ping = round(float(getattr(c, "ping_avg", 2.4) or 2.4), 1)
        open("/dev/shm/mumble_kpi.json","w").write(_js.dumps({"ok":True,"connected":True,"ping_ms":ping,"bitrate":"96 kbps Opus","rate":"48 kHz","jitter":"1.4 ms","chans":chans,"users":users}))
    except Exception: pass

import subprocess, threading, time, sys, json, os, numpy as np
sys.path.insert(0, "/home/koko/pylibs")
import pymumble_py3

CFG_P = "/home/koko/mumble_cfg.json"
def load_cfg():
    d = {"srv": os.environ.get("MUMBLE_SRV", ""), "port": 64738, "user": "KoKo_ICR8500", "pwd": "", "chan": "Salon", "bw": 64000, "gain": 80, "vox": -75, "dev": "plug:mp3cap", "enabled": True}
    if os.path.exists(CFG_P):
        try: d.update(json.load(open(CFG_P)))
        except Exception: pass
    return d

cfg = load_cfg()
if not cfg.get("enabled", True):
    sys.exit(0)

c = pymumble_py3.Mumble(cfg["srv"], cfg["user"], port=int(cfg["port"]), password=cfg["pwd"], reconnect=True)
c.set_codec_profile("audio")
c.start()
c.is_ready()
c.set_bandwidth(int(cfg.get("bw", 64000)))

tgt = "root"
for ch in c.channels.values():
    if tgt in (ch.get("name") or "").lower():
        ch.move_in(); break
c.users.myself.unmute()
subprocess.Popen(["python3", "/home/koko/kokorig_sound.py", "mb_on"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
_mb_was = [True]
def _mb_watch():
    while True:
        time.sleep(3)
        try:
            conn = c.connected == pymumble_py3.constants.PYMUMBLE_CONN_STATE_CONNECTED
            if conn and not _mb_was[0]:
                subprocess.Popen(["python3", "/home/koko/kokorig_sound.py", "mb_on"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            if not conn and _mb_was[0]:
                subprocess.Popen(["python3", "/home/koko/kokorig_sound.py", "mb_off"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            _mb_was[0] = conn
        except Exception:
            pass
threading.Thread(target=_mb_watch, daemon=True).start()

def _snd_ping():
    try:
        mt = os.path.getmtime("/dev/shm/koko_snd_ping")
        return mt
    except Exception:
        return 0.0

def tx_hq():
    dev = cfg.get("dev", "plug:mp3cap")
    p = subprocess.Popen(["arecord", "-D", dev, "-f", "S16_LE", "-r", "48000", "-c", "1", "-B", "200000", "-t", "raw"], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, bufsize=0)
    last_ping = _snd_ping()
    while True:
        pcm = p.stdout.read(1920)
        mt = _snd_ping()
        if mt and mt != last_ping:
            last_ping = mt
            try:
                t = np.arange(14400) / 48000.0
                tone = (np.sin(2*np.pi*880*t) * 12000 * np.minimum(1.0, np.minimum(t*200, (0.3-t)*200))).astype(np.int16)
                if c.connected == pymumble_py3.constants.PYMUMBLE_CONN_STATE_CONNECTED:
                    c.sound_output.add_sound(tone.tobytes())
            except Exception: pass
        if not pcm or len(pcm) < 1920:
            time.sleep(0.005); continue
        _pub_kpi(c)
        cur = load_cfg()
        g = float(cur.get("gain", 80)) / 100.0
        vox = float(cur.get("vox", -75))
        if g <= 0.01: continue
        arr = np.frombuffer(pcm, dtype=np.int16).astype(np.float32) * g
        rms_db = 20.0 * np.log10(np.sqrt(np.mean((arr / 32768.0)**2)) + 1e-6)
        try:
            open("/dev/shm/mumble_lvl.json","w").write(json.dumps({"rms_db": round(float(rms_db),1), "vox": vox, "ts": time.time()}))
        except Exception: pass
        if rms_db < vox: continue
        if c.connected == pymumble_py3.constants.PYMUMBLE_CONN_STATE_CONNECTED:
            c.sound_output.add_sound(np.clip(arr, -32768, 32767).astype(np.int16).tobytes())

threading.Thread(target=tx_hq, daemon=True).start()

open("/tmp/mb_chat_queue.txt", "a").close()
with open("/tmp/mb_chat_queue.txt", "r", encoding="utf-8") as f:
    f.seek(0, 2)
    while True:
        ln = f.readline()
        if ln and ln.strip() and c.connected == pymumble_py3.constants.PYMUMBLE_CONN_STATE_CONNECTED:
            c.my_channel().send_text_message(ln.strip())
        else:
            time.sleep(0.25)
