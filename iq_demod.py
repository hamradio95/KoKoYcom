#!/usr/bin/env python3
# iq_demod.py — relais IQ wf_stream (:1235, 2.4 MS/s) -> discriminateur FM -> PCM 48 kHz
# Pipeline cheap : decimation moyenne x10 -> FFT 240 kHz (filtre canal)
#   -> decimation x5 -> 48 kHz complexe -> discriminant FM -> audio
# Usage : python3 iq_demod.py | dsd-fme -fs -i - -o null
#         python3 iq_demod.py | multimon-ng -t raw -a POCSAG1200 -
# Env : RTL_TCP=127.0.0.1:1235  IQ_RATE=2400000  CHAN_HZ=96000
#      OUT_RATE=48000  SQUELCH=1  IQ_DEBUG=1
import os, socket, sys, time
import numpy as np

RTL_TCP   = os.environ.get("RTL_TCP", "127.0.0.1:1235")
IQ_RATE   = float(os.environ.get("IQ_RATE", "480000"))
CHAN_HZ   = float(os.environ.get("CHAN_HZ", "24000"))   # largeur canal occupee
IQ_SHIFT  = float(os.environ.get("IQ_SHIFT_HZ", "-12000"))  # porteuse dans bande R2
OUT_RATE  = int(os.environ.get("OUT_RATE", "48000"))
SQUELCH   = os.environ.get("SQUELCH", "0") == "1"
DEBUG     = os.environ.get("IQ_DEBUG") == "1"

# blocs : 98304 ech IQ = 102 ms @960k -> 24576 @240k = 2xFT exact
BLK   = 98304
D1    = max(1, int(round(IQ_RATE / 240000)))   # -> ~240 kHz
R2    = IQ_RATE / D1
FT    = 12288                   # taille FFT a 240k (19.5 Hz/bin)
D2    = int(round(R2 / OUT_RATE))   # 240k -> 48k = 5

def _recvn(s, n):
    b = bytearray()
    while len(b) < n:
        d = s.recv(n - len(b))
        if not d:
            raise IOError("EOF")
        b += d
    return bytes(b)

def open_source():
    s = socket.create_connection((RTL_TCP.partition(":")[0] or "127.0.0.1",
                                  int(RTL_TCP.partition(":")[2] or 1235)), timeout=5)
    hdr = b""
    while len(hdr) < 12:
        d = s.recv(12 - len(hdr))
        if not d:
            raise IOError("ferme avant greeting")
        hdr += d
    if hdr[:4] != b"RTL0":
        raise IOError("mauvaise signature: %r" % hdr[:4])
    s.settimeout(15)
    return lambda n: _recvn(s, n)

def main():
    out = sys.stdout.buffer
    win = np.hanning(FT).astype(np.float32)
    fr = np.fft.fftshift(np.fft.fftfreq(FT, 1.0 / R2))
    # lowpass audio 12 kHz @ OUT_RATE
    ntap = 65
    tt = np.arange(ntap) - ntap // 2
    lp = np.sinc(2 * 12000 * tt / OUT_RATE) * np.hanning(ntap)
    lp /= lp.sum()
    # lowpass FIR sur y (R2 ~240 kHz) : ne garde que +/-CHAN_HZ/2 autour de DC
    ntap2 = 63
    tt2 = np.arange(ntap2) - ntap2 // 2
    fir = np.sinc(2 * (CHAN_HZ / 2) * tt2 / R2) * np.hanning(ntap2)
    fir /= fir.sum()
    off_hz = 0.0; snr_db = -99.0; bi = 0; n_tot = 0
    osc_step = -2j * np.pi * IQ_SHIFT / R2
    while True:
        try:
            read = open_source()
            while True:
                raw = read(BLK * 2)
                a = np.frombuffer(raw, dtype=np.uint8).astype(np.float32)
                x = np.empty(len(a) // 2, dtype=np.complex64)
                x.real = a[0::2] - 127.5
                x.imag = a[1::2] - 127.5
                x -= x.mean()
                # decime x10 par moyenne -> 240 kHz (aliasing assume, canal fort)
                m = len(x) - (len(x) % D1)
                y = x[:m].reshape(-1, D1).mean(axis=1)
                # pics porteur periodique sur sous-bloc de FT points
                # (desactive par defaut : le porteur FI est fige pres de DC ;
                #  IQ_TRK=1 reactive la poursuite pour debug)
                if os.environ.get("IQ_TRK") and bi % 10 == 0:
                    seg = y[:FT] - y[:FT].mean()
                    sp = np.abs(np.fft.fftshift(np.fft.fft(seg * win))) ** 2
                    mm = np.abs(fr) > 3000
                    if mm.any():
                        sub = sp[mm]; frs = fr[mm]
                        k = int(np.argmax(sub))
                        med = np.median(sub) + 1e-12
                        snr = sub[k] / med
                        if snr > 4.0:
                            off_hz = off_hz * 0.5 + float(frs[k]) * 0.5
                            snr_db = 10 * np.log10(snr)
                        else:
                            snr_db = -99.0
                    if DEBUG:
                        print("[iq_demod] off=%.0f Hz snr=%.1f dB" % (off_hz, snr_db), file=sys.stderr)
                bi += 1
                # heterodyne : ramene la porteuse IQ_SHIFT a DC (phase continue)
                idx = n_tot + np.arange(len(y), dtype=np.float64)
                n_tot += len(y)
                y = y * np.exp(osc_step * idx)
                # lowpass FIR puis decime -> OUT_RATE complexe
                yf = np.convolve(y, fir, mode="same")
                mm2 = len(yf) - (len(yf) % D2)
                if mm2 <= 0:
                    continue
                z2 = yf[:mm2:D2]
                # discriminant FM -> audio
                dd = np.angle(z2[1:] * np.conj(z2[:-1]))
                dd = dd - dd.mean()          # retire l'offset porteur (-12.7 kHz)
                dd = np.convolve(dd, lp, mode="same")
                rms = float(np.sqrt(np.mean(dd * dd))) or 1.0
                if SQUELCH and snr_db < 4.0:
                    v = np.zeros(len(dd), dtype=np.int16)
                else:
                    v = np.clip(dd / rms * 6000.0, -32768, 32767).astype(np.int16)
                out.write(v.astype("<i2").tobytes())
            out.flush()
        except Exception as e:
            print("[iq_demod] KO: %s" % e, file=sys.stderr)
            time.sleep(2)

if __name__ == "__main__":
    main()
