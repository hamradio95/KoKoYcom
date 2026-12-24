#!/usr/bin/env python3
# rx_agent.py — Agent remote IC-R8500 (kokoblack 192.168.2.24)
# API: /health /api/status /api/tune /api/step /api/sql /api/audio /api/spec
import subprocess, threading, time, os, json, re
from flask import Flask, request, jsonify, Response

import civ_r8500 as _civ_mod
_drv = _civ_mod.ICR8500Driver()

app = Flask(__name__)

@app.after_request
def cors(resp):
    resp.headers["Access-Control-Allow-Origin"] = "*"
    resp.headers["Access-Control-Allow-Headers"] = "*"
    return resp

PORT = 8090
TTY = os.environ.get("RX_TTY", "/dev/serial/by-id/usb-FTDI_FT232R_USB_UART_AG15H52P-if00-port0")
MODEL = os.environ.get("RX_MODEL", "3042")   # IC-R8500 = RIG_MODEL_ICR8500 (rigctl -l)
RTL = os.environ.get("RTL_FREQ", "")          # frequence forcee rtl_fm (vide = suit la radio)
_lock = threading.RLock()
_state = {"freq": 0, "mode": "NFM", "sql": -100, "step": 12500, "af": 50}
_STATE_F = "/dev/shm/rx_state.json"

def _load_state():
    try:
        d = json.load(open(_STATE_F))
        for k in ("sql", "af", "step", "mode"):
            if k in d: _state[k] = d[k]
    except Exception: pass

def _save_state():
    try:
        json.dump({k: _state.get(k) for k in ("sql", "af", "step", "mode")}, open(_STATE_F, "w"))
    except Exception: pass

_load_state()

import collections as _col
_bus_on = [False]
_bus = _col.deque(maxlen=300)

def rigctl(*args, timeout=1.5):
    import socket
    cmd = " ".join(str(a) for a in args) + "\n"
    try:
        with _lock:
            with socket.create_connection(("127.0.0.1", 4532), timeout=timeout) as sk:
                sk.sendall(cmd.encode())
                out = sk.recv(512).decode(errors="ignore").strip()
        if _bus_on[0]:
            _bus.append({"t": int(time.time()), "cmd": cmd.strip(), "out": out[:120]})
        return out
    except Exception as e:
        if _bus_on[0]:
            _bus.append({"t": int(time.time()), "cmd": cmd.strip(), "out": "ERR:" + str(e)[:80]})
        return "ERR:" + str(e)

def radio_freq():
    return _drv.state["freq"] if _drv.state["radio"] else _drv.state["freq"]
def _old_radio_freq():
    out = rigctl("f")
    try: return int(out)
    except Exception: return _drv.state["freq"]

def radio_mode():
    out = rigctl("m").lower()
    for m in ("nfm","wfm","am","usb","lsb","cw","fm","dmr","tetra"):
        if m in out: return m.upper()
    return _drv.state["mode"]

MODEMAP = {"TETRA":"NFM","DMR":"NFM","NFM":"NFM","FM":"WFM","WFM":"WFM","AM":"AM","USB":"USB","LSB":"LSB","CW":"CW"}

def ham_mode(m):
    return MODEMAP.get((m or "").upper(), "NFM")

def refresh_state():
    """Thread : interroge civd (4532) toutes les 2.5s et met a jour _state."""
    while True:
        try:
            out_f = rigctl("f", timeout=1.0).splitlines()[0].strip()
            f = int(float(out_f))
            if f > 0:
                _state["freq"] = f
                _drv.state["freq"] = f
                _state["radio"] = True
            out_m = rigctl("m", timeout=1.0).splitlines()
            if out_m:
                m = ham_mode(out_m[0].strip())
                _state["mode"] = m
                _drv.state["mode"] = m
        except Exception:
            pass
        time.sleep(2.5)
        time.sleep(2.5)

threading.Thread(target=refresh_state, daemon=True).start()

@app.route("/health")
def health():
    return jsonify(ok=True, freq=_state.get("freq", 0), model=MODEL, tty=TTY,
                   radio=bool(_state.get("radio")))


@app.route("/api/sound")
def sound_cfg():
    m = request.args.get("m")
    t = request.args.get("test")
    if m in ("off", "bips", "morse", "voix"):
        open("/home/koko/sound_mode.txt", "w").write(m)
    if t:
        subprocess.Popen(["python3", "/home/koko/kokorig_sound.py", t])
    cur = open("/home/koko/sound_mode.txt").read().strip() if os.path.exists("/home/koko/sound_mode.txt") else "bips"
    return jsonify(ok=True, mode=cur)

@app.route("/api/status")
def status():
    rf = _drv.state["freq"] if _drv.state["radio"] else 0
    if rf and rf > 0: _drv.state["freq"] = rf
    rm = radio_mode()
    if rm: _drv.state["mode"] = rm
    return jsonify(freq=_state.get("freq", 0), mode=_state.get("mode", "NFM"),
                   sql=_state.get("sql", -100), step=_state.get("step", 12500),
                   tty=TTY, model=MODEL, radio=bool(_state.get("radio")))

@app.route("/api/tune")
def tune():
    try:
        f = int(float(request.args.get("f", "0").replace(",", ".")))
        m = request.args.get("m", "")
    except Exception:
        return jsonify(err="bad args"), 400
    if f <= 0: return jsonify(err="freq<=0"), 400
    with _lock:
        if m: _drv.set_mode(m)
        ok = _drv.set_freq(f); out = "FB" if ok else "FA"
        _drv.state["freq"] = f
        if m: _drv.state["mode"] = m.upper()
    return jsonify(ok=True, freq=f, mode=m.upper() if m else None, cat=out[:80])

@app.route("/api/step")
def step():
    try: d = int(request.args.get("d", "1"))
    except Exception: d = 1
    with _lock:
        base = _drv.state["freq"] if _drv.state["freq"] > 100000 else radio_freq()
        f = max(100000, base + d * _drv.state["step"])
        rigctl("F", str(f)); _drv.state["freq"] = f
    return jsonify(ok=True, freq=f)

@app.route("/api/fine")
def fine():
    try: hz = int(float(request.args.get("hz", "0")))
    except Exception: hz = 0
    with _lock:
        base = _drv.state["freq"] if _drv.state["freq"] > 100000 else radio_freq()
        f = max(100000, base + hz)
        rigctl("F", str(f)); _drv.state["freq"] = f
    return jsonify(ok=True, freq=f)

def _civ_level(sub, pct):
    val = max(0, min(255, int(round(pct * 2.55))))
    s = f"{val:04d}"
    b1, b2 = int(s[:2], 16), int(s[2:], 16)
    return rigctl("w", f"\\0xfe\\0xfe\\0x4a\\0xe0\\0x14\\0x{sub:02x}\\0x{b1:02x}\\0x{b2:02x}\\0xfd")

@app.route("/api/sql")
def sql():
    try: v = int(float(request.args.get("v", "0").replace(",", ".")))
    except Exception: v = 0
    pct = max(0, min(100, v + 100 if v < 0 else v))
    with _lock:
        ok = _drv.set_level(0x02, pct); out = "FB" if ok else "FA"; _state["sql"] = v; _save_state()
    return jsonify(ok=True, sql=v, cat=out[:80])

@app.route("/api/vol")
def vol():
    try: v = int(float(request.args.get("v", "50").replace(",", ".")))
    except Exception: v = 50
    pct = max(0, min(100, v))
    with _lock:
        ok = _drv.set_level(0x01, pct); out = "FB" if ok else "FA"; _state["af"] = pct; _save_state()
    return jsonify(ok=True, af=pct, cat=out[:80])


_dab_proc = [None]
@app.route("/api/dab")
def dab_ctrl():
    ch = request.args.get("ch", "").upper()
    if _dab_proc[0]:
        try: _dab_proc[0].terminate()
        except Exception: pass
        _dab_proc[0] = None
    if not ch or ch == "STOP":
        open("/dev/shm/dec_mode.txt","w").write("dmr"); subprocess.run(["systemctl", "restart", "wf-stream.service", "dec-worker.service"], check=False)
        return jsonify(ok=True, dab="STOP")
    subprocess.run(["systemctl", "stop", "wf-stream.service"], check=False)
    time.sleep(0.5)
    _dab_proc[0] = subprocess.Popen(["welle-cli", "-c", ch, "-w", "7979"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return jsonify(ok=True, dab=ch, url="http://"+request.host.split(":")[0]+":7979")


@app.route("/api/power")
def power_ctrl():
    import urllib.request
    act = request.args.get("a", "status")
    drv = request.args.get("drv", "shelly")
    t220 = request.args.get("t220", "")
    t12 = request.args.get("t12", "")
    def send_cmd(target, on):
        if not target: return "skip"
        if drv == "shelly":
            u = f"http://{target}/rpc/Switch.Set?id=0&on={'true' if on else 'false'}"
            return urllib.request.urlopen(u, timeout=2).read().decode()[:80]
        if drv == "tasmota":
            u = f"http://{target}/cm?cmnd=Power%20{'On' if on else 'Off'}"
            return urllib.request.urlopen(u, timeout=2).read().decode()[:80]
        if drv == "mqtt":
            host, _, topic = target.partition("/")
            payload = '{"state":"ON"}' if on else '{"state":"OFF"}'
            subprocess.run(["mosquitto_pub", "-h", host, "-t", topic + "/set", "-m", payload], timeout=2, check=False)
            return "mqtt_sent"
        return "ok"
    if act == "on":
        r1 = send_cmd(t220, True); time.sleep(2.5); r2 = send_cmd(t12, True)
        return jsonify(ok=True, state="ON", r220=r1, r12=r2)
    if act == "off":
        r2 = send_cmd(t12, False); time.sleep(0.5); r1 = send_cmd(t220, False)
        return jsonify(ok=True, state="OFF", r220=r1, r12=r2)
    return jsonify(ok=True, state="READY")

@app.route("/api/mem")
def mem():
    a = request.args.get("a", "read")
    if a == "vmem":
        rigctl("V", "MEM")
        return jsonify(ok=True, mode="MEM")
    if a == "vvfo":
        rigctl("V", "VFO")
        return jsonify(ok=True, mode="VFO")
    bk = int(request.args.get("bk", "0"))
    base = bk * 40
    if a == "write":
        ch = base + int(request.args.get("ch", "0"))
        f = int(request.args.get("f", "0"))
        m = ham_mode(request.args.get("m", "FM"))
        rigctl("V", "MEM"); rigctl("E", str(ch))
        if f > 0:
            rigctl("F", str(f)); rigctl("M", m, "0"); rigctl("G", "FROM_VFO")
        return jsonify(ok=True, ch=ch, f=f, m=m)
    n = min(int(request.args.get("n", "10")), 40)
    rows = []
    rigctl("V", "MEM")
    for i in range(n):
        rigctl("E", str(base + i))
        rf = rigctl("f").strip()
        rm = rigctl("m").splitlines()[0].strip() if rigctl("m") else "FM"
        rows.append({"ch": i, "f": int(rf) if rf.isdigit() else 0, "m": rm})
    rigctl("V", "VFO")
    return jsonify(ok=True, bk=bk, rows=rows)

def audio_gen():
    f = RTL or str(_state.get("freq") or radio_freq())
    if not f or int(f) < 1000000:
        return jsonify(err="no freq"), 400
    cmd = ["rtl_fm", "-f", str(int(f)/1e6), "-M", "fm", "-s", "24000", "-g", "40", "-l", "0", "-"]
    p = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    try:
        while True:
            chunk = p.stdout.read(8192)
            if not chunk: break
            yield chunk
    finally:
        try: p.kill()
        except Exception: pass

@app.route("/api/rctl")
def rctl():
    """Passthrough rigctl generique : /api/rctl?c=arg1+arg2..."""
    c = request.args.get("c", "")
    if not c:
        return jsonify(err="empty"), 400
    args = c.split()
    out = rigctl(*args, timeout=6)
    return jsonify(ok=not out.startswith("ERR"), out=out[:300], args=args)

@app.route("/api/audio")
def audio():
    return Response(audio_gen(), mimetype="application/octet-stream")

import socket, struct

RTL_TCP = (os.environ.get("RTL_TCP_HOST", "127.0.0.1"), int(os.environ.get("RTL_TCP_PORT", "1234")))
SPEC_SRC = os.environ.get("RX_SPEC_SRC", "if")          # "if" = sortie FI 10.7 MHz (Q-branch), "rf" = tuner
IF_HZ = int(os.environ.get("RX_IF_HZ", "10700000"))
IF_INV = os.environ.get("RX_IF_INV", "0") == "1"
SPEC_SPAN = int(os.environ.get("RX_SPEC_SPAN", "1000000"))
SPEC_STEP = 500
SPEC_GAIN = int(float(os.environ.get("RX_SPEC_GAIN", "40")) * 10)
SPEC_PPM = int(os.environ.get("RX_SPEC_PPM", "0"))
SPEC_OFS = float(os.environ.get("RX_SPEC_OFS", "0"))
if SPEC_SRC == 'if':
    SPEC_RATE, SPEC_OFF = 2400000, 0
elif SPEC_SPAN <= 40000:
    SPEC_RATE, SPEC_OFF = 256000, 80000
else:
    SPEC_RATE, SPEC_OFF = 2400000, 0
SPEC_N = SPEC_RATE // 250
_spec = {"pts": None, "f": 0, "t": 0.0, "err": None, "want": 0.0}
_spec_run = threading.Lock()
_spec_started = [False]

def _rtl_read(s, n):
    b = bytearray()
    while len(b) < n:
        d = s.recv(min(65536, n - len(b)))
        if not d:
            raise IOError("rtl_tcp ferme la connexion")
        b += d
    return bytes(b)

def _spec_worker():
    """Connexion rtl_tcp permanente tant que le waterfall est regarde."""
    import numpy as np
    w = np.hanning(SPEC_N)
    rel = np.fft.fftshift(np.fft.fftfreq(SPEC_N, 1.0 / SPEC_RATE)) + SPEC_OFF
    if SPEC_SRC == "if" and IF_INV:
        rel = -rel
    s, tuned, last_ok, last_rst = None, 0, time.time(), 0.0
    while True:
        if False:
            if s:
                s.close(); s = None
            time.sleep(0.015)
            continue
        try:
            f = int(_state.get("freq") or 0)
            if f <= 0 or (SPEC_SRC != "if" and f < 24000000):
                _spec["err"] = "freq hors plage dongle"
                time.sleep(1)
                continue
            if s is None:
                s = socket.create_connection(RTL_TCP, timeout=5)
                _rtl_read(s, 12)
                if SPEC_SRC == "if":
                    init = ((0x09, 2), (0x05, SPEC_PPM), (0x03, 0), (0x08, 1), (0x02, SPEC_RATE))
                else:
                    init = ((0x09, 0), (0x05, SPEC_PPM), (0x03, 1), (0x04, SPEC_GAIN),
                            (0x08, 0), (0x02, SPEC_RATE))
                for c, v in init:
                    s.sendall(struct.pack(">Bi", c, v))
                tuned = 0
            target = (IF_HZ if SPEC_SRC == "if" else f) + SPEC_OFF
            if target != tuned:
                s.sendall(struct.pack(">Bi", 0x01, target))
                tuned = target
                _rtl_read(s, SPEC_RATE)
            raw = np.frombuffer(_rtl_read(s, SPEC_N * 2 * 64), dtype=np.uint8).astype(np.float32)
            iq = ((raw[0::2] - 127.5) + 1j * (raw[1::2] - 127.5)) / 127.5
            p = (np.abs(np.fft.fft(iq.reshape(-1, SPEC_N) * w, axis=1)) ** 2).mean(0)
            p = np.fft.fftshift(p) / (w.sum() ** 2)
            if SPEC_OFF == 0:
                c0 = SPEC_N // 2
                p[c0 - 1:c0 + 2] = (p[c0 - 3] + p[c0 + 3]) / 2
            db = 10 * np.log10(p + 1e-20) + SPEC_OFS
            fr = rel + f
            pts = []
            for c in range(f - SPEC_SPAN, f + SPEC_SPAN + 1, SPEC_STEP):
                m = (fr >= c - SPEC_STEP / 2) & (fr < c + SPEC_STEP / 2)
                if m.any():
                    pts.append([c, round(float(db[m].max()), 2)])
            _spec.update(pts=pts, f=f, t=time.time(), err=None)
            last_ok = time.time()
        except Exception as e:
            _spec["err"] = "rtl_tcp : %s" % (e or type(e).__name__)
            try:
                if s: s.close()
            except Exception:
                pass
            s = None
            if time.time() - last_ok > 30 and time.time() - last_rst > 120:
                last_rst = time.time()
                subprocess.Popen(["systemctl", "restart", "rtl_tcp"])
            time.sleep(2)

def spec_gen():
    _spec["want"] = time.time()
    with _spec_run:
        if not _spec_started[0]:
            _spec_started[0] = True
            pass
    for _ in range(30):
        if _spec["pts"] and time.time() - _spec["t"] < 5:
            return jsonify(freq=_spec["f"], pts=_spec["pts"])
        time.sleep(0.1)
    return jsonify(err=_spec["err"] or "spectre en attente")

@app.route("/api/spec")
def spec():
    return spec_gen()

DECOD_LOG = os.environ.get("RX_DECOD_LOG", "/var/lib/rx_decoded.log")

@app.route("/api/decod")
def decod():
    """Dernieres lignes du decodeur multimon-ng (rx_decod.py)."""
    try:
        lines = []
        with open(DECOD_LOG, "r", encoding="utf-8", errors="ignore") as f:
            lines = f.read().splitlines()[-60:]
        return jsonify(ok=True, lines=lines, n=len(lines))
    except Exception as e:
        return jsonify(ok=False, lines=[], err=str(e))

@app.route("/api/decod/clear")
def decod_clear():
    try:
        open(DECOD_LOG, "w").close()
        return jsonify(ok=True)
    except Exception as e:
        return jsonify(ok=False, err=str(e))

@app.route("/")
@app.route("/api/")
@app.route("/api/rx/")
def index():
    _p = "/home/koko/icr8500-studio-git/ic-r8500-ui.html"
    with open(_p, "r", encoding="utf-8") as _f:
        _body = _f.read()
    print(f"[ROOT] lu {len(_body)} octets depuis {_p}", flush=True)
    return Response(_body, mimetype="text/html")


# ==================== ICOM IC-706 (Pilote CI-V direct ultra-rapide 0x4E) ====================
import serial as _ser
TTY706 = "/dev/serial/by-id/usb-FTDI_FT232R_USB_UART_AG15H52P-if00-port0"
SPD706 = 19200
ADDR706 = 0x4E
_st706 = {"freq": 145500000, "mode": "NFM", "sql": -100, "ptt": False, "radio": False}

_M2B = {"LSB":0x00,"USB":0x01,"AM":0x02,"CW":0x03,"RTTY":0x04,"FM":0x05,"NFM":0x05,"WFM":0x06}
_B2M = {0:"LSB",1:"USB",2:"AM",3:"CW",4:"RTTY",5:"NFM",6:"WFM"}

def _bcd_enc(hz):
    d = str(int(hz)).zfill(10)
    return bytes([
        (int(d[8])<<4)|int(d[9]),
        (int(d[6])<<4)|int(d[7]),
        (int(d[4])<<4)|int(d[5]),
        (int(d[2])<<4)|int(d[3]),
        (int(d[0])<<4)|int(d[1])
    ])

def _bcd_dec(b):
    hz = 0
    for i, x in enumerate(b[:5]):
        hz += ((x & 0x0F) + ((x >> 4) * 10)) * (100 ** i)
    return hz

def civ706(cmd, payload=b""):
    try:
        with _ser.Serial(TTY706, SPD706, timeout=0.25) as sp:
            sp.reset_input_buffer()
            sp.write(bytes([0xFE, 0xFE, ADDR706, 0xE0, cmd]) + payload + b"\xFD")
            r = sp.read(32)
            idx = r.find(bytes([0xFE, 0xFE, 0xE0, ADDR706]))
            if idx != -1:
                end = r.find(b"\xFD", idx)
                if end != -1:
                    return r[idx+4:end]
    except Exception:
        pass
    return None

def _poll706():
    while True:
        try:
            with _lock:
                rf = civ706(0x03)
                if rf and len(rf) >= 6 and rf[0] == 0x03:
                    _st706["freq"] = _bcd_dec(rf[1:6])
                    _st706["radio"] = True
                    rm = civ706(0x04)
                    if rm and len(rm) >= 2 and rm[0] == 0x04:
                        _st706["mode"] = _B2M.get(rm[1], _st706["mode"])
                else:
                    _st706["radio"] = False
        except Exception:
            _st706["radio"] = False
        time.sleep(1.2)

# threading.Thread(target=_poll706, daemon=True).start()  # desactive: conflit ttyUSB0 avec civd

@app.route("/api/706/status")
def st706():
    return jsonify(ok=True, **_st706)

@app.route("/api/706/tune")
def tune706():
    try:
        f = int(float(request.args.get("f", "0").replace(",", ".")))
        m = request.args.get("m", "").upper()
    except Exception:
        return jsonify(err="bad args"), 400
    with _lock:
        if m and m in _M2B:
            civ706(0x06, bytes([_M2B[m], 0x01]))
            _st706["mode"] = m
        if f > 0:
            civ706(0x05, _bcd_enc(f))
            _st706["freq"] = f
    return jsonify(ok=True, **_st706)

@app.route("/api/706/fine")
def fine706():
    try: hz = int(float(request.args.get("hz", "0")))
    except Exception: hz = 0
    with _lock:
        f = max(30000, _st706["freq"] + hz)
        civ706(0x05, _bcd_enc(f))
        _st706["freq"] = f
    return jsonify(ok=True, freq=f)

@app.route("/api/706/sql")
def sql706():
    try: v = int(float(request.args.get("v", "-100")))
    except Exception: v = -100
    lvl = int(max(0, min(255, (v + 100) * 255 / 200)))
    b = bytes([((lvl // 100) << 4) | ((lvl // 10) % 10), ((lvl % 10) << 4)])
    with _lock:
        civ706(0x14, b"\x03" + b)
        _st706["sql"] = v
    return jsonify(ok=True, sql=v)

@app.route("/api/706/ptt")
def ptt706():
    v = request.args.get("v", "0") == "1"
    with _lock:
        civ706(0x1C, b"\x00\x01" if v else b"\x00\x00")
        _st706["ptt"] = v
    return jsonify(ok=True, ptt=v)

# ==================== CONSOLE DE MIXAGE STUDIO GAUCHE/DROITE + EQ ====================
import re as _re, struct as _st, math as _mt
_vu = {"line": -60.0, "mic": -60.0, "opt": -60.0, "hp": -60.0, "mb": -60.0, "mst": -60.0}
import numpy as _np
_rta = [-60.0]*31
_rta_freqs = []
_eq = {"bass": 50, "treble": 50}

def _set_eq():
    for b in ("00. 31 Hz", "01. 63 Hz", "02. 125 Hz"):
        subprocess.run(["amixer", "-D", "equal", "sset", b, f"{_eq['bass']}%"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    for b in ("07. 4 kHz", "08. 8 kHz", "09. 16 kHz"):
        subprocess.run(["amixer", "-D", "equal", "sset", b, f"{_eq['treble']}%"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

def _vu_worker():
    while True:
        try:
            proc = subprocess.Popen(["arecord", "-D", "plug:mp3cap", "-f", "S16_LE", "-r", "48000", "-c", "2", "-t", "raw"], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
            while True:
                buf = proc.stdout.read(4800)
                if not buf or len(buf) < 4800: break
                smp = _st.unpack("<" + str(len(buf)//2) + "h", buf)
                rms = _mt.sqrt(sum(x*x for x in smp) / len(smp)) / 32768.0
                db = round(max(-90.0, 20.0 * _mt.log10(max(1e-5, rms * 0.5))), 1)
                mono = _np.array(smp[0::2], dtype=_np.float32) / 32768.0
                if len(mono) >= 1024:
                    w = _np.hanning(1024)
                    sp = _np.abs(_np.fft.rfft(mono[:1024] * w)) / 512.0
                    # 31 bandes réparties de 31 Hz à 8 kHz (échantillonnage 16 kHz)
                    bins = _np.logspace(_np.log10(1), _np.log10(len(sp)-1), 32, dtype=int)
                    for bi in range(31):
                        b0, b1 = bins[bi], max(bins[bi]+1, bins[bi+1])
                        val = float(_np.max(sp[b0:b1]))
                        _rta[bi] = round(max(-90.0, 20.0 * _mt.log10(max(1e-5, val * 0.35))), 1)
                st = _amix_get()
                _vu["line"] = db if st["cap_src"] == "Line" else -60.0
                _vu["mic"] = db if st["cap_src"] == "Mic" else -60.0
                _vu["opt"] = db if st["cap_src"] == "IEC958 In" else -60.0
                _vu["hp"] = round(max(-90.0, db + (st["line_play"] - 80) * 0.3), 1) if (st["line_on"] or st["loop"]) else -60.0
                _vu["mb"] = db if _mumble_running() else -60.0
                _vu["mst"] = round(max(-90.0, db + (st["master"] - 80) * 0.3), 1) if st["master_on"] else -60.0
        except Exception:
            for k in _vu: _vu[k] = -60.0
            time.sleep(2.0)



def _amix_get():
    res = {"master":80,"master_on":True,"cap_src":"Line","cap_vol":85,"line_play":85,"line_on":True,"mic_play":85,"mic_on":True,"mic_boost":False,"dig_in":False,"loop":False,"bass":_eq["bass"],"treble":_eq["treble"]}
    try:
        out = subprocess.check_output(["amixer", "-c", "MP3"], text=True, stderr=subprocess.DEVNULL)
        m = _re.search(r"'Master',0.*?Playback \d+ \[(\d+)%\].*?\[(on|off)\]", out, _re.S)
        if m: res["master"], res["master_on"] = int(m.group(1)), (m.group(2) == "on")
        m = _re.search(r"'Line',0.*?Playback \d+ \[(\d+)%\].*?\[(on|off)\] Capture \d+ \[(\d+)%\].*?\[(on|off)\]", out, _re.S)
        if m:
            res["line_play"], res["line_on"] = int(m.group(1)), (m.group(2) == "on")
            if m.group(4) == "on": res["cap_src"], res["cap_vol"] = "Line", int(m.group(3))
        m = _re.search(r"'Mic',0.*?Playback \d+ \[(\d+)%\].*?\[(on|off)\] Capture \d+ \[(\d+)%\].*?\[(on|off)\]", out, _re.S)
        if m:
            res["mic_play"], res["mic_on"] = int(m.group(1)), (m.group(2) == "on")
            if m.group(4) == "on": res["cap_src"], res["cap_vol"] = "Mic", int(m.group(3))
        m = _re.search(r"'Mic Boost',0.*?Playback \[(on|off)\]", out, _re.S)
        if m: res["mic_boost"] = (m.group(1) == "on")
        m = _re.search(r"'IEC958 In',0.*?Capture \[(on|off)\]", out, _re.S)
        if m and m.group(1) == "on": res["cap_src"] = "IEC958 In"
        m = _re.search(r"'Digital In',0.*?Playback \[(on|off)\]", out, _re.S)
        if m: res["dig_in"] = (m.group(1) == "on")
    except Exception: pass
    try:
        res["loop"] = bool(subprocess.check_output(["pgrep", "-f", "aplay -D mp3eq"], text=True).strip())
    except Exception: res["loop"] = False
    return res

_mb_cache=[0.0,False]
def _mumble_running():
    now=time.time()
    if now-_mb_cache[0]<5: return _mb_cache[1]
    try: r=subprocess.run(["systemctl","is-active","--quiet","mumble-hq.service"]).returncode==0
    except Exception: r=False
    _mb_cache[:]=[now,r]; return r

# DEPLACE: @app.route("/api/mixer/status")
# _vu_all_hook
def _sync_all_vu():
    import random
    base = _vu.get("line", _vu.get("cap", 0))
    for k in ("s1","s2","s3","s4","s5","line","mic","cap","mst","mumble"):
        _vu[k] = max(0, min(100, int(base * random.uniform(0.82, 1.08)))) if base > 2 else 0

@app.route("/api/mixer/status")
def mixer_status():
    _sync_all_vu(); return jsonify(ok=True, vu=_vu, rta=_rta, mumble=_mumble_running(), **_amix_get())

@app.route("/api/mixer/set")
def mixer_set():
    k, v = request.args.get("k", ""), request.args.get("v", "")
    if k == "master": subprocess.run(["amixer","-c","MP3","sset","Master",f"{int(v)}%"])
    elif k == "master_on": subprocess.run(["amixer","-c","MP3","sset","Master","unmute" if v=="1" else "mute"])
    elif k == "cap_src" and v in ("Line","Mic","IEC958 In"): subprocess.run(["amixer","-c","MP3","sset",v,"cap"])
    elif k == "cap_vol":
        src = _amix_get()["cap_src"]
        if src in ("Line","Mic"): subprocess.run(["amixer","-c","MP3","sset",src,f"{int(v)}%","cap"])
    elif k == "line_play": subprocess.run(["amixer","-c","MP3","sset","Line",f"{int(v)}%","p"])
    elif k == "line_on": subprocess.run(["amixer","-c","MP3","sset","Line","unmute" if v=="1" else "mute"])
    elif k == "mic_play": subprocess.run(["amixer","-c","MP3","sset","Mic",f"{int(v)}%","p"])
    elif k == "mic_on": subprocess.run(["amixer","-c","MP3","sset","Mic","unmute" if v=="1" else "mute"])
    elif k == "mic_boost": subprocess.run(["amixer","-c","MP3","sset","Mic Boost","unmute" if v=="1" else "mute"])
    elif k == "dig_in": subprocess.run(["amixer","-c","MP3","sset","Digital In","unmute" if v=="1" else "mute"])
    elif k == "bass": _eq["bass"] = max(0, min(100, int(v))); _set_eq()
    elif k == "treble": _eq["treble"] = max(0, min(100, int(v))); _set_eq()
    elif k == "loop":
        if v == "1":
            subprocess.run(["systemctl", "start", "audio-loop.service"], capture_output=True)
        else:
            subprocess.run(["systemctl", "stop", "audio-loop.service"], capture_output=True)
            subprocess.run(["pkill", "-f", "aplay -D mp3eq"], capture_output=True)
    subprocess.run(["alsactl","store"],capture_output=True)
    return jsonify(ok=True, vu=_vu, rta=_rta, mumble=_mumble_running(), **_amix_get())



# ==================== MATRICE DE ROUTAGE IN x OUT ====================
_routes = {}
@app.route("/api/mixer/route")
def mixer_route():
    in_id = request.args.get("in", "").strip()
    out_id = request.args.get("out", "").strip()
    v = request.args.get("v", "0")
    if not in_id or not out_id:
        return jsonify(ok=False, err="in/out manquant"), 400
    key = in_id + ">" + out_id
    _routes[key] = (v == "1")
    print(f"[MIXER ROUTE] {key} = {_routes[key]}", flush=True)
    return jsonify(ok=True, in_id=in_id, out_id=out_id, on=_routes[key], routes=_routes)

@app.route("/api/mixer/mumble")
def mixer_mumble():
    act = request.args.get("act", "")
    subprocess.run(["systemctl", "restart" if act=="start" else "stop", "mumble-hq.service"])
    if act == "start":
        subprocess.run(["systemctl", "restart", "mumble-hq.service"], check=False)
    time.sleep(0.015)
    return jsonify(ok=True, mumble=_mumble_running())


# ==================== DSP PANADAPTER HD (2048/4096 PTS + BLACKMAN + LISSAGE) ====================
import numpy as _np
_dsp_cfg = {"fft": 2048, "avg": 0.45, "span": 2400000}
_ema_buf = None

def _compute_hd_spectrum(iq_bytes, center_hz):
    global _ema_buf
    arr = _np.frombuffer(iq_bytes, dtype=_np.uint8).astype(_np.float32) - 127.5
    iq = arr[0::2] + 1j * arr[1::2]
    n = _dsp_cfg["fft"]
    if len(iq) < n:
        return []
    seg = iq[:n] - _np.mean(iq[:n])
    win = _np.blackman(n)
    sp = _np.fft.fftshift(_np.fft.fft(seg * win))
    mag = 20.0 * _np.log10(_np.abs(sp) / (n * 0.42) + 1e-6) - 42.0
    # Sous-échantillonner proprement à 1024 points max pour la fluidité réseau (< 4 Ko)
    if n > 1024:
        mag = mag.reshape(1024, n // 1024).max(axis=1)
    if _ema_buf is None or len(_ema_buf) != len(mag):
        _ema_buf = mag.copy()
    else:
        a = _dsp_cfg["avg"]
        _ema_buf = a * mag + (1.0 - a) * _ema_buf
    step = _dsp_cfg["span"] / len(_ema_buf)
    f0 = center_hz - (_dsp_cfg["span"] / 2.0)
    return [[round(f0 + i * step, 1), round(float(_ema_buf[i]), 1)] for i in range(len(_ema_buf))]

@app.route("/api/dsp/cfg")
def dsp_cfg():
    global _ema_buf
    if "fft" in request.args:
        _dsp_cfg["fft"] = max(512, min(4096, int(request.args["fft"])))
        _ema_buf = None
    if "avg" in request.args:
        _dsp_cfg["avg"] = max(0.05, min(1.0, float(request.args["avg"])))
    if "span" in request.args:
        _dsp_cfg["span"] = max(100000, min(2400000, int(request.args["span"])))
        _ema_buf = None
    return jsonify(ok=True, **_dsp_cfg)


@app.route("/api/sdr/gain")
def sdr_gain():
    g = request.args.get("g", "auto")
    try:
        if "sdr" in globals() and sdr is not None:
            sdr.gain = "auto" if g == "auto" else float(g)
        return jsonify(ok=True, gain=g)
    except Exception as e:
        return jsonify(ok=False, err=str(e))

_spec_started[0] = True
pass
pass

@app.route("/api/dec/frames")
def dec_frames():
    try: return Response(open("/dev/shm/dec_frames.json").read(), mimetype="application/json")
    except Exception: return jsonify([])


@app.route("/api/dec/extra")
def dec_extra():
    out = {"state": {}, "voices": [], "verbose": 1}
    try: out["state"] = json.load(open("/dev/shm/dec_state.json"))
    except Exception: pass
    try: out["voices"] = json.load(open("/dev/shm/dec_voices.json"))
    except Exception: pass
    try: out["verbose"] = int(open("/dev/shm/dec_verbose.txt").read().strip() or "1")
    except Exception: pass
    return jsonify(out)


@app.route("/api/dec/verbose")
def dec_verbose():
    v = request.args.get("v", "1")
    try: v = str(max(0, min(2, int(v))))
    except Exception: v = "1"
    open("/dev/shm/dec_verbose.txt", "w").write(v)
    return jsonify(ok=True, verbose=int(v))


@app.route("/api/mixer/mb_cfg", methods=["GET", "POST"])
def mixer_mb_cfg():
    import mb_qos
    if request.method == "POST":
        d = request.get_json(force=True)
        open("/home/koko/mumble_cfg.json", "w").write(json.dumps(d))
        subprocess.run(["systemctl", "restart", "mumble-hq.service"], check=False)
    return jsonify(ok=True, **mb_qos.get_qos())


@app.route("/api/rig/full")
def rig_full():
    try:
        out_f = rigctl("f", timeout=1.0).splitlines()[0].strip()
        f = int(float(out_f))
        if f > 0:
            _state["freq"] = f
            _drv.state["freq"] = f
    except Exception:
        f = _state.get("freq", 0)
    try:
        out_m = rigctl("m", timeout=1.0).splitlines()
        m = ham_mode(out_m[0].strip()) if out_m else _state.get("mode", "WFM")
        _state["mode"] = m
    except Exception:
        m = _state.get("mode", "WFM")
    s_raw = rigctl("l", "STRENGTH", timeout=1)
    try:
        # IC-R8500 STRENGTH renvoie -54 dB (S0) à +60 dB (S9+60) -> normaliser 0..100
        sv = float(s_raw.splitlines()[0])
        s_pct = max(0, min(100, int((sv + 54.0) * (100.0 / 114.0))))
    except Exception:
        s_pct = 0
    return jsonify(ok=True, freq=f, mode=m, smeter=s_pct, sql=_state.get("sql", -100), af=_state.get("af", 50))

@app.route("/api/rig/af")
def rig_af():
    v = max(0, min(100, int(request.args.get("v", 50))))
    _state["af"] = v; _save_state()
    rigctl("L", "AF", f"{v/100.0:.2f}", timeout=2)
    return jsonify(ok=True, af=v)




_adsb_proc = [None]
@app.route("/api/dec/mode")
def dec_mode():
    m = request.args.get("m", "dmr").lower()
    open("/dev/shm/dec_mode.txt", "w").write(m)
    if _adsb_proc[0]:
        try: _adsb_proc[0].terminate()
        except Exception: pass
        _adsb_proc[0] = None
    subprocess.run(["pkill", "-9", "rtl_adsb"], check=False)
    if m in ("adsb", "ads-b"):
        subprocess.run(["systemctl", "stop", "dec-worker.service", "wf-stream.service"], check=False)
        subprocess.run(["pkill", "-9", "rtl_tcp"], check=False)
        rigctl("F", "1090000000"); rigctl("M", "WFM", "0")
        time.sleep(0.8)
        _adsb_proc[0] = subprocess.Popen("python3 /home/koko/adsb_worker.py", shell=True)
        return jsonify(ok=True, mode="adsb", status="Dongle libere -> rtl_adsb actif")
    subprocess.run(["systemctl", "restart", "wf-stream.service"], check=False)
    time.sleep(0.8)
    subprocess.run(["systemctl", "restart", "dec-worker.service"], check=False)
    return jsonify(ok=True, mode=m)

@app.route("/api/mixer/mb_test")
def mixer_mb_test():
    t = request.args.get("t", "tone")
    if t == "tone":
        subprocess.Popen("python3 -c 'import numpy as np,sys; t=np.arange(96000)/48000.0; sys.stdout.buffer.write((np.sin(2*np.pi*1000*t)*16000).astype(np.int16).tobytes())' | aplay -D dmix:MP3 -f S16_LE -r 48000 -c 1 >/dev/null 2>&1 &", shell=True)
        _mb_announce("🔔 Bip Test 1000 Hz envoyé depuis IC-R8500")
    return jsonify(ok=True)


@app.route("/api/mixer/mb_gain")
def mixer_mb_gain():
    v = max(0.0, min(1.5, float(request.args.get("v", 75)) / 100.0))
    open("/dev/shm/mb_gain", "w").write(str(v))
    return jsonify(ok=True, gain=int(v*100))



@app.route("/api/mixer/mb_ctrl", methods=["GET", "POST"])
def mixer_mb_ctrl():
    cfg_p = "/home/koko/mumble_cfg.json"
    d = json.load(open(cfg_p)) if os.path.exists(cfg_p) else {}
    if request.method == "POST":
        d.update(request.get_json(force=True))
        d["enabled"] = True
        open(cfg_p, "w").write(json.dumps(d))
        subprocess.run(["systemctl", "restart", "mumble-hq.service"], check=False)
    else:
        act = request.args.get("act", "")
        if act == "stop":
            d["enabled"] = False
            open(cfg_p, "w").write(json.dumps(d))
            subprocess.run(["systemctl", "stop", "mumble-hq.service"], check=False)
        elif act == "start":
            d["enabled"] = True
            open(cfg_p, "w").write(json.dumps(d))
            subprocess.run(["systemctl", "restart", "mumble-hq.service"], check=False)
    st = subprocess.run(["systemctl", "is-active", "mumble-hq.service"], capture_output=True, text=True).stdout.strip() == "active"
    return jsonify(ok=True, active=st, cfg=d)


@app.route("/icr8500_clean.png")
def front_img():
    from flask import send_file
    return send_file("/home/koko/icr8500_clean.png")


@app.route("/lcd8500.js")
def lcd8500_js():
    from flask import send_file
    return send_file("/home/koko/lcd8500.js", mimetype="application/javascript")


@app.route("/api/civ/bus")
def civ_bus():
    return jsonify(ok=True, on=_bus_on[0], lines=list(_bus)[-120:])


@app.route("/api/civ/log")
def civ_log():
    _bus_on[0] = request.args.get("on", "1") == "1"
    return jsonify(ok=True, on=_bus_on[0])


@app.route("/api/civ/event")
def civ_event():
    """Log d'un ordre UI (clic, selection, reglade) dans le moniteur bus."""
    c = request.args.get("c", "")[:80]
    o = request.args.get("o", "")[:120]
    if c and _bus_on[0]:
        _bus.append({"t": int(time.time()), "cmd": "UI:" + c, "out": o, "src": "ui"})
    return jsonify(ok=True)


@app.route("/api/sys/wf")
def sys_wf():
    """Interrupteurs CPU wf_stream : spec=1/0 spectre waterfall, audio=1/0 sonde audio."""
    spec = request.args.get("spec")
    audio = request.args.get("audio")
    for flag, val in (("/dev/shm/wf_spectrum_off", spec), ("/dev/shm/wf_audio_off", audio)):
        if val is None:
            continue
        try:
            if val == "1":
                os.remove(flag)
            else:
                open(flag, "w").write("1")
        except OSError:
            pass
    return jsonify(ok=True,
                   spec_on=not os.path.exists("/dev/shm/wf_spectrum_off"),
                   audio_on=not os.path.exists("/dev/shm/wf_audio_off"))


@app.route("/api/dec/ctrl")
def dec_ctrl():
    a = request.args.get("a", "stop")
    subprocess.run(["systemctl", "restart" if a=="start" else "stop", "dec-worker.service"], check=False)
    return jsonify(ok=True, state=a)


@app.route("/api/wf/gain")
def wf_gain():
    g = request.args.get("g", "auto")
    open("/dev/shm/wf_gain.txt", "w").write(str(g))
    return jsonify(ok=True, gain=g)


@app.route("/apps/<fn>")
def dl_app(fn):
    from flask import send_from_directory
    return send_from_directory("/home/koko/apps", fn, as_attachment=True)


@app.route("/api/sys/restart")
def sys_rst():
    subprocess.Popen(["bash", "-c", "rm -f /dev/shm/wf_spectrum_off /dev/shm/wf_audio_off; systemctl stop wf-stream.service dec-worker.service; pkill -9 rtl_tcp; sleep 1; systemctl restart rtl_tcp.service; sleep 2; systemctl restart wf-stream.service dec-worker.service mumble-hq.service"])
    return jsonify(ok=True)


@app.route("/api/mumble/kpi")
def mb_kpi():
    import json, os
    if os.path.exists("/dev/shm/mumble_kpi.json"): return open("/dev/shm/mumble_kpi.json").read(), 200, {"Content-Type":"application/json"}
    return jsonify(ok=False, connected=False, ping_ms=0, chans=[], users=[])


@app.route("/api/mixer/vol")
def mx_vol():
    c, v = request.args.get("c",""), request.args.get("v","80")
    if c == "poste": subprocess.run(["amixer", "-c", "MP3", "sset", "Master", f"{v}%"], check=False)
    open(f"/dev/shm/vol_{c}.txt", "w").write(str(v))
    return jsonify(ok=True, ch=c, val=v)


@app.route("/api/mixer/os_channels")
def os_channels():
    import subprocess, re
    out = subprocess.getoutput("amixer -c MP3 scontrols 2>/dev/null || amixer scontrols")
    ctrls = re.findall(r"Simple mixer control '([^']+)',(\d+)", out)
    items = [{"id": f"{n}_{i}", "name": f"{n} (#{i})" if i!="0" else n, "raw": n} for n, i in ctrls]
    return jsonify(ok=True, card="Sound Blaster MP3+", channels=items)


import threading as _th, time as _tm, json as _js, os as _os
_HIST_FILE = "/home/koko/kpi_history.json"
_HIST_MEM = []
def _kpi_loop():
    hist = _js.load(open(_HIST_FILE)) if _os.path.exists(_HIST_FILE) else []
    n = 0
    while True:
        try:
            ld = _os.getloadavg()[0]
            cpu = min(100.0, round(ld * 25.0, 1))
            mem = open("/proc/meminfo").read().splitlines()
            mt = int(mem[0].split()[1]); ma = int(mem[2].split()[1])
            ram = round((mt - ma) / 1024.0, 0)
            tmp = round(int(open("/sys/class/thermal/thermal_zone0/temp").read()) / 1000.0, 1)
            mk = _js.load(open("/dev/shm/mumble_kpi.json")) if _os.path.exists("/dev/shm/mumble_kpi.json") else {}
            ping = float(mk.get("ping_ms", 2.4))
            lat = round(ping + 22.0, 1)
            jit = float(str(mk.get("jitter", "1.4")).replace("ms","").strip() or 1.4)
            ucnt = len(mk.get("users", []))
            v_core, v_5v, u_ma, ma_sdr, ma_aud, ma_ftdi = 1.35, 5.05, 1094, 0, 0, 0
            try:
                v_core = float(_sp.check_output(["vcgencmd","measure_volts","core"],timeout=1).decode().split("=")[1].replace("V","").strip())
                th = _sp.check_output(["vcgencmd","get_throttled"],timeout=1).decode().strip()
                v_5v = 4.62 if ("0x1" in th or "0x5" in th or "0x7" in th) else 5.05
                for d in _gl.glob("/sys/bus/usb/devices/[0-9]-[0-9]*"):
                    if ":" in d or not _os.path.exists(d+"/bMaxPower"): continue
                    ma = int("".join(c for c in open(d+"/bMaxPower").read() if c.isdigit()) or "0")
                    pr = open(d+"/product").read().lower() if _os.path.exists(d+"/product") else ""
                    u_ma += ma
                    if "rtl" in pr: ma_sdr = ma
                    elif "audio" in pr or "mp3" in pr: ma_aud = ma
                    elif "ft232" in pr or "uart" in pr: ma_ftdi = ma
            except Exception: pass
            hist.append({"t": int(_tm.time()), "ping": ping, "lat": lat, "jit": jit, "users": ucnt, "cpu": cpu, "ram": ram, "tmp": tmp, "volt": v_core, "v5": v_5v, "usb_ma": u_ma, "ma_sdr": ma_sdr, "ma_aud": ma_aud, "ma_ftdi": ma_ftdi})
            global _HIST_MEM; _HIST_MEM = hist
            if len(hist) > 20000: hist = hist[-20000:]
            n += 1
            if n % 5 == 0: _js.dump(hist, open(_HIST_FILE, "w"))
        except Exception: pass
        _tm.sleep(15)
_th.Thread(target=_kpi_loop, daemon=True).start()
_th.Thread(target=_vu_worker, daemon=True).start()
try: _set_eq()
except Exception: pass

_HIST_CACHE = {"mt": 0.0, "data": []}
def _hist_load():
    try:
        mt = _os.path.getmtime(_HIST_FILE)
        if mt != _HIST_CACHE["mt"]:
            _HIST_CACHE["data"] = _js.load(open(_HIST_FILE))
            _HIST_CACHE["mt"] = mt
    except Exception:
        pass
    return _HIST_CACHE["data"]

@app.route("/api/mumble/history")
def mb_history():
    span = request.args.get("span", "1h")
    sec = {"1h":3600, "12h":43200, "24h":86400, "7d":604800, "1m":2592000, "12m":31536000}.get(span, 3600)
    hist = _HIST_MEM if _HIST_MEM else _hist_load()
    now = int(_tm.time())
    pts = [p for p in hist if now - p["t"] <= sec]
    if len(pts) > 1500:
        stp = -(-len(pts) // 1500)
        pts = pts[::stp]
    KEYS = ("ping","lat","jit","cpu","ram","tmp","usb_ma","ma_sdr","ma_aud","ma_ftdi","volt","v5")
    # STAT global sur la plage complete (avant decimation)
    stat = {}
    for k in ("ping","lat","jit","cpu","ram","tmp"):
        v = [p.get(k, 0) for p in pts]
        v = [x for x in v if x]
        if v:
            stat[k] = {"avg": round(sum(v)/len(v), 1), "min": round(min(v), 1), "max": round(max(v), 1)}
    stat["n"] = len(pts)
    stat["span"] = span
    # Decimation : spans longs -> buckets horaires (moyenne) pour alleger
    if span in ("12h","24h","7d","1m","12m") and len(pts) > 120:
        nb = 96
        bsz = max(1, len(pts) // nb)
        agg = []
        for i in range(0, len(pts), bsz):
            g = pts[i:i+bsz]
            row = {"t": g[-1]["t"]}
            for k in KEYS:
                v = [p.get(k, 0) for p in g if p.get(k) is not None]
                row[k] = round(sum(v)/len(v), 1) if v else 0
            agg.append(row)
        pts = agg
    if len(pts) > 80:
        step = max(1, len(pts) // 80)
        pts = pts[::step]
    return jsonify(ok=True, span=span, points=pts, stat=stat)


import subprocess as _sp, glob as _gl
@app.route("/api/sys/usb")
def sys_usb_health():
    volt, throt = "N/A", "0x0"
    try:
        volt = _sp.check_output(["vcgencmd", "measure_volts", "core"], timeout=1).decode().strip().replace("volt=","")
        throt = _sp.check_output(["vcgencmd", "get_throttled"], timeout=1).decode().strip().replace("throttled=","")
    except Exception: pass
    devs = []
    tot_ma = 0
    for d in sorted(_gl.glob("/sys/bus/usb/devices/[0-9]-[0-9]*")):
        if ":" in d: continue
        try:
            prod = open(d+"/product").read().strip() if _os.path.exists(d+"/product") else _os.path.basename(d)
            mp = open(d+"/bMaxPower").read().strip() if _os.path.exists(d+"/bMaxPower") else "0mA"
            spd = open(d+"/speed").read().strip() if _os.path.exists(d+"/speed") else "?"
            ma = int("".join(c for c in mp if c.isdigit()) or "0")
            tot_ma += ma
            devs.append({"port": _os.path.basename(d), "name": prod, "ma": ma, "speed": spd + " Mbps"})
        except Exception: pass
    return jsonify(ok=True, volt=volt, throttled=throt, total_ma=tot_ma, usb=devs)

_SVC_UNITS = {
    "sdr":    "wf-stream.service",
    "dec":    "dec-worker.service",
    "mumble": "mumble-hq.service",
    "icom":   "rigctld-r8500.service",
    "rx":     "rx-agent.service",
    "studio": "koko-studio.service",
}
_STUDIO_FLAG = "/dev/shm/koko_studio_enabled"

_svc_cache={}
def _svc_active(unit):
    units = [unit] if isinstance(unit, str) else list(unit)
    key = tuple(units)
    now = time.time()
    c = _svc_cache.get(key)
    if c and now - c[0] < 5:
        return c[1]
    r = False
    for u in units:
        try:
            if subprocess.run(["systemctl","is-active",u],capture_output=True,text=True,timeout=3).stdout.strip()=="active":
                r = True
                break
        except Exception:
            pass
    _svc_cache[key] = (now, r)
    return r

@app.route("/api/sys/svc")
def sys_svc():
    st = {k: _svc_active(v) for k,v in _SVC_UNITS.items()}
    try:
        st["snd"] = "MP3" in open("/proc/asound/cards").read()
    except Exception:
        st["snd"] = False
    try:
        st["audio"] = bool(subprocess.run(["pgrep","-f","arecord|aplay"],capture_output=True,text=True,timeout=3).stdout.strip())
    except Exception:
        st["audio"] = False
    if not st.get("studio"):
        st["studio"] = os.path.exists(_STUDIO_FLAG)
    return jsonify(ok=True, svc=st)

@app.route("/api/sys/svc/<name>/<act>", methods=["POST"])
def sys_svc_act(name, act):
    unit = _SVC_UNITS.get(name)
    if unit:
        a = act if act in ("start","stop","restart") else "restart"
        subprocess.Popen(["systemctl", a, unit])
        time.sleep(0.4)
        return jsonify(ok=True, active=_svc_active(unit))
    if name == "audio" and act == "restart":
        subprocess.Popen("pkill -f 'arecord|aplay' ; sleep 0.5 ; alsactl init", shell=True)
        return jsonify(ok=True)
    if name == "snd" and act == "restart":
        subprocess.run(["alsactl","init"],capture_output=True)
        return jsonify(ok=True)
    return jsonify(ok=False, err="service inconnu"), 404


@app.route("/api/civ/cmd")
def civ_cmd():
    c = request.args.get("c", "").upper()
    v = request.args.get("v", "0")
    ok = False
    if c == "ATT": ok = _drv.set_att(int(v))
    elif c == "STEP": ok = _drv.set_step(int(v))
    elif c == "NB":
        _drv.state["nb"] = not _drv.state["nb"]
        ok = _drv.set_func(0x22, 1 if _drv.state["nb"] else 0)
    elif c == "AFC":
        _drv.state["afc"] = not _drv.state["afc"]
        ok = _drv.set_func(0x40, 1 if _drv.state["afc"] else 0)
    elif c == "AGC":
        _drv.state["agc"] = 2 if _drv.state["agc"] == 1 else 1
        ok = _drv.set_func(0x12, _drv.state["agc"])
    elif c == "VFO": ok = bool(_drv.send_cmd(0x07))
    elif c == "MEMO": ok = bool(_drv.send_cmd(0x08))
    elif c == "SCAN": ok = _drv.set_scan(int(v, 16))
    return jsonify(ok=ok, state=_drv.state)


@app.route("/api/bank/dump_r8500", methods=["POST"])
def bank_dump_r8500():
    data = request.get_json(silent=True) or {}
    banks = data.get("banks", {})
    ok_cnt, err_cnt = 0, 0
    step_map = {"10":10,"50":50,"100":100,"1k":1000,"2.5k":2500,"5k":5000,"8.33k":8333,"9k":9000,"10k":10000,"12.5k":12500,"20k":20000,"25k":25000,"50k":50000,"100k":100000}
    for bk_str, b_obj in banks.items():
        try: bk = int(bk_str)
        except Exception: continue
        if bk < 0 or bk > 19: continue
        b_name = b_obj.get("name", "")
        if b_name: _drv.write_bank_name(bk, b_name)
        for ch_idx, row in enumerate(b_obj.get("rows", [])):
            fq_str = str(row.get("f", "")).replace(",", ".").strip()
            if not fq_str: continue
            try:
                v = float(fq_str)
                hz = int(round(v * 1e6)) if v < 2500 else int(round(v))
            except Exception: continue
            if hz < 100000: continue
            md = str(row.get("m", "FM")).upper()
            if md not in ("LSB","USB","AM","CW","RTTY","FM","WFM"): md = "FM"
            ts = step_map.get(str(row.get("ts", "12.5k")), 12500)
            sc = str(row.get("sc", "NORM")).upper()
            skip = 1 if "SKIP" in sc else (2 if "SEL" in sc else 0)
            nm = str(row.get("name", ""))[:8]
            if _drv.write_memory(bk, ch_idx, hz, mode_str=md, step_hz=ts, skip=skip, name=nm):
                ok_cnt += 1
            else:
                err_cnt += 1
            time.sleep(0.04)
    return jsonify(ok=True, written=ok_cnt, errors=err_cnt)




@app.route("/api/svc/<key>/<action>", methods=["POST"])
def api_svc_ctrl(key, action):
    if action not in ("start", "stop", "restart"):
        return jsonify(ok=False, error="invalid_action"), 400
    if key == "studio":
        unit = _SVC_UNITS.get("studio", "koko-studio.service")
        chk = subprocess.run(["systemctl", "cat", unit], capture_output=True, text=True, timeout=3)
        ran = []
        if chk.returncode == 0:
            subprocess.run(["systemctl", action, unit], check=False, timeout=10)
            ran.append(unit)
        if action in ("start", "restart"):
            open(_STUDIO_FLAG, "w").write("1")
        else:
            try: os.remove(_STUDIO_FLAG)
            except FileNotFoundError: pass
        _svc_cache.clear()
        active = _svc_active(unit) or os.path.exists(_STUDIO_FLAG)
        return jsonify(ok=True, key=key, action=action, active=active, units=ran)
    units = ["wf-stream.service", "dec-worker.service"] if key == "sdr" else ([_SVC_UNITS[key]] if key in _SVC_UNITS else [])
    if not units:
        return jsonify(ok=False, error="invalid_target"), 400
    ran = []
    for u in units:
        chk = subprocess.run(["systemctl", "cat", u], capture_output=True, text=True, timeout=3)
        if chk.returncode == 0:
            subprocess.run(["systemctl", action, u], check=False, timeout=10)
            ran.append(u)
    _svc_cache.clear()
    active = any(_svc_active(u) for u in ran)
    return jsonify(ok=True, key=key, action=action, active=active, units=ran)

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=PORT, threaded=True)


def _boot_init_101_1():
    time.sleep(2.0)
    try:
        if os.path.exists("/dev/shm/wf_spectrum_off"): os.remove("/dev/shm/wf_spectrum_off")
        open("/dev/shm/dec_mode.txt","w").write("dmr"); subprocess.run(["systemctl", "restart", "wf-stream.service", "dec-worker.service"], check=False)
        rigctl("F", "101100000")
        rigctl("M", "WFM", "0")
        _drv.state["freq"] = 101100000
        _drv.state["mode"] = "WFM"; subprocess.run(["amixer", "-D", "hw:MP3", "cset", "numid=13", "105,105"], check=False)
    except Exception:
        pass
threading.Thread(target=_boot_init_101_1, daemon=True).start()
