import socket as _sk, threading as _th
_iq_clients = []
def _iq_srv():
    srv = _sk.socket(_sk.AF_INET, _sk.SOCK_STREAM)
    srv.setsockopt(_sk.SOL_SOCKET, _sk.SO_REUSEADDR, 1)
    srv.bind(("127.0.0.1", 1235)); srv.listen(4)
    while True:
        c, _ = srv.accept()
        try:
            c.settimeout(5)
            c.sendall(b"RTL0" + (0).to_bytes(8, "big")); _iq_clients.append(c)
        except Exception: pass
_th.Thread(target=_iq_srv, daemon=True).start()
def _iq_push(raw):
    for c in list(_iq_clients):
        try: c.sendall(raw)
        except Exception:
            try: _iq_clients.remove(c); c.close()
            except Exception: pass

_cnt = 0
import asyncio, subprocess, socket, struct, json, os, numpy as np, websockets

FFT = 2048
WIN = np.blackman(FFT).astype(np.float32)
SPEC_OFF_F = "/dev/shm/wf_spectrum_off"
AUDIO_OFF_F = "/dev/shm/wf_audio_off"

class AudioProbe:
    def __init__(self):
        self.wave = np.zeros(128, dtype=np.uint8)
        self.spec = np.zeros(128, dtype=np.uint8)
        self.metrics = {"peak": -90.0, "rms": -90.0, "dev": 0.0, "sinad": 0.0, "thd": 0.0, "hz": 0}

    async def run(self):
        while True:
            try:
                if os.path.exists(AUDIO_OFF_F):
                    await asyncio.sleep(1.0)
                    continue
                proc = await asyncio.create_subprocess_exec(
                    "arecord", "-D", "mp3cap", "-f", "S16_LE", "-r", "24000", "-c", "1", "-t", "raw",
                    stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.DEVNULL
                )
                w_af = np.hanning(2048).astype(np.float32)
                while True:
                    raw = await proc.stdout.readexactly(8192)
                    x = np.frombuffer(raw, dtype=np.int16).astype(np.float32) / 32768.0
                    x = x[:2048] - np.mean(x[:2048])
                    self.wave = np.clip((x[::16][:128] * 1.8 + 1.0) * 127.5, 0, 255).astype(np.uint8)
                    pk = float(np.max(np.abs(x))) + 1e-6
                    rms = float(np.sqrt(np.mean(x * x))) + 1e-6
                    sp = np.abs(np.fft.rfft(x * w_af)) / 1024.0
                    f_idx = int(np.argmax(sp[2:700])) + 2
                    fund_p = float(np.sum(sp[max(1, f_idx-2):f_idx+3]**2)) + 1e-12
                    tot_p = float(np.sum(sp[2:700]**2)) + 1e-12
                    noise_p = max(1e-12, tot_p - fund_p)
                    self.metrics = {
                        "peak": round(max(-90.0, 20.0 * np.log10(pk)), 1),
                        "rms": round(max(-90.0, 20.0 * np.log10(rms)), 1),
                        "dev": round(min(75.0, pk * 5.2 if pk < 0.85 else pk * 75.0), 2),
                        "sinad": round(max(0.0, min(60.0, 10.0 * np.log10(tot_p / noise_p))), 1),
                        "thd": round(min(99.9, 100.0 * np.sqrt(noise_p / tot_p)), 1),
                        "hz": int(round(f_idx * 24000.0 / 2048.0))
                    }
                    bins = np.logspace(np.log10(2), np.log10(740), 129, dtype=int)
                    segs = np.maximum.reduceat(sp[:740], bins[:-1])
                    af_db = 20.0 * np.log10(segs + 1e-5)
                    self.spec = np.clip((af_db + 95.0) * (255.0 / 85.0), 0, 255).astype(np.uint8)
                    await asyncio.sleep(0.08)
            except Exception:
                await asyncio.sleep(1.5)

async def main():
    clients = set()
    af = AudioProbe()
    asyncio.create_task(af.run())

    async def handler(ws):
        clients.add(ws)
        try: await ws.wait_closed()
        finally: clients.remove(ws)

    async def pump():
        subprocess.run(["pkill", "-9", "-f", "rtl_tcp|rtl_sdr"], check=False)
        await asyncio.sleep(0.5)
        subprocess.Popen(["rtl_tcp", "-a", "127.0.0.1", "-p", "1234"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        await asyncio.sleep(2.5)
        reader, writer = await asyncio.open_connection("127.0.0.1", 1234)
        await reader.readexactly(12)
        for c, v in ((0x09, 2), (0x03, 0), (0x08, 1), (0x02, 480000), (0x01, 10700000)):
            writer.write(struct.pack(">Bi", c, v))
        await writer.drain()
        ema = None
        _wf_cnt = 0
        buf = b""
        while True:
            chunk = await reader.readexactly(65536)
            _iq_push(chunk)
            buf += chunk
            while len(buf) >= 4096:
                raw = buf[:4096]
                buf = buf[4096:]
                _wf_cnt += 1
                if _wf_cnt % 32 or not clients:
                    continue
                if os.path.exists(SPEC_OFF_F):
                    rf_u8 = b"\x80" * FFT
                else:
                    iq = np.frombuffer(raw[:FFT*2], dtype=np.uint8).astype(np.float32) - 127.5
                    c = (iq[0::2] + 1j * iq[1::2])
                    c = (c - np.mean(c)) * WIN
                    sp = np.fft.fftshift(np.fft.fft(c))
                    db = 20.0 * np.log10(np.abs(sp) / (FFT * 0.42) + 1e-6)
                    ema = db if ema is None else (0.45 * db + 0.55 * ema)
                    rf_u8 = np.clip((ema + 85.0) * (255.0 / 100.0), 0, 255).astype(np.uint8).tobytes()
                pkt = b"\xAA" + rf_u8 + af.spec.tobytes() + af.wave.tobytes() + json.dumps(af.metrics).encode("utf-8")
                if clients:
                    try:
                        await asyncio.wait_for(asyncio.gather(*(cl.send(pkt) for cl in list(clients)), return_exceptions=True), 0.2)
                    except asyncio.TimeoutError:
                        pass
            await asyncio.sleep(0)

    asyncio.create_task(pump())
    async with websockets.serve(handler, "0.0.0.0", 8091):
        await asyncio.Future()

asyncio.run(main())
