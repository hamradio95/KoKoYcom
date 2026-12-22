import os, sys, subprocess, time, numpy as np

CFG = "/home/koko/sound_mode.txt"
MORSE = {'K':'-.-','O':'---','R':'.-.','I':'..','G':'--.','M':'--','B':'-...','S':'...','T':'-','E':'.','A':'.-','N':'-.','D':'-..',' ':' '}
SR = 44100

def get_mode():
    return open(CFG).read().strip().lower() if os.path.exists(CFG) else "bips"

def play_stereo(left, right):
    st = np.column_stack((left, right)).astype(np.int16).tobytes()
    for dev in ("dmix:MP3", "plughw:0,0"):
        subprocess.run(["aplay", "-D", dev, "-f", "S16_LE", "-r", str(SR), "-c", "2"], input=st, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=False)
    try:
        open("/dev/shm/koko_snd_ping", "w").write(str(time.time()))
    except Exception:
        pass

def tone(freq, dur, vol=14000):
    t = np.arange(int(SR * dur)) / float(SR)
    env = np.minimum(1.0, np.minimum(t * 150, (dur - t) * 150))
    return np.sin(2 * np.pi * freq * t) * vol * env

def say_event(ev):
    if ev == "test_l":
        w = tone(800, 0.45); play_stereo(w, np.zeros_like(w)); return
    if ev == "test_r":
        w = tone(800, 0.45); play_stereo(np.zeros_like(w), w); return
    if ev == "test_st":
        w = tone(800, 0.45); play_stereo(w, w); return
    m = get_mode()
    if m == "off": return
    msgs = {"audio": ("Audio prêt", "KOKO AU", [(700,0.1),(0,0.08),(700,0.1)]),
            "boot": ("KoKoRig actif", "KOKO", [(750,0.1),(0,0.08),(750,0.1),(0,0.08),(900,0.15)]),
            "reboot": ("KoKoRig reboot", "KOKO RST", [(880,0.12),(550,0.22)]),
            "mb_on": ("Mumble connecté", "KOKO MB", [(650,0.09),(0,0.07),(750,0.09),(0,0.07),(850,0.09),(0,0.07),(1000,0.16)]),
            "mb_off": ("Mumble déconnecté", "KOKO OFF", [(780,0.1),(440,0.18)])}
    txt, cw, bips = msgs.get(ev, ("KoKoRig", "KOKO", [(800,0.2)]))
    if m == "bips":
        w = np.concatenate([tone(f, d) for f, d in bips]); play_stereo(w, w)
    elif m == "morse":
        dit = 0.065; parts = []
        for ch in cw:
            if ch == ' ': parts.append(np.zeros(int(SR * dit * 4)))
            else:
                for s in MORSE.get(ch, ''):
                    parts.append(tone(800, dit if s=='.' else dit*3))
                    parts.append(np.zeros(int(SR * dit)))
                parts.append(np.zeros(int(SR * dit * 2)))
        if parts: w = np.concatenate(parts); play_stereo(w, w)
    elif m == "voix":
        if subprocess.run(["which", "espeak-ng"], stdout=subprocess.DEVNULL).returncode == 0:
            subprocess.Popen(f'espeak-ng -v fr "{txt}" --stdout | aplay -D dmix:MP3 >/dev/null 2>&1', shell=True)
        else:
            w = np.concatenate([tone(f, d) for f, d in bips]); play_stereo(w, w)

if __name__ == "__main__":
    say_event(sys.argv[1] if len(sys.argv) > 1 else "boot")
