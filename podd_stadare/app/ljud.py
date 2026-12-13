"""Gemensamma ljudfunktioner: avkodning och "ljudbild" (log-mel-spektrogram)."""
import subprocess
import numpy as np

SR = 8000          # samplingsfrekvens för analysen (räcker gott för tal/jinglar)
HOP = 400          # 50 ms per ruta
WIN = 1024
BIT = 4096         # rutor per bit, håller minnet nere på en Raspberry Pi


def avkoda(sokvag, sr=SR):
    """Avkoda valfri ljudfil till mono float32 med ffmpeg."""
    ut = subprocess.run(
        ["ffmpeg", "-v", "error", "-i", str(sokvag), "-vn", "-ac", "1",
         "-ar", str(sr), "-f", "s16le", "-"],
        check=True, capture_output=True).stdout
    return np.frombuffer(ut, dtype=np.int16).astype(np.float32) / 32768.0


def _melfilter(n_band=40, sr=SR, nfft=WIN):
    def hz2mel(f): return 2595 * np.log10(1 + f / 700)
    def mel2hz(m): return 700 * (10 ** (m / 2595) - 1)
    pts = mel2hz(np.linspace(hz2mel(60), hz2mel(sr / 2), n_band + 2))
    bins = np.floor((nfft + 1) * pts / sr).astype(int)
    fb = np.zeros((n_band, nfft // 2 + 1), dtype=np.float32)
    for i in range(n_band):
        a, b, c = bins[i], bins[i + 1], bins[i + 2]
        fb[i, a:b] = (np.arange(a, b) - a) / max(b - a, 1)
        fb[i, b:c] = (c - np.arange(b, c)) / max(c - b, 1)
    return fb


_FB = _melfilter()
_FONSTER = np.hanning(WIN).astype(np.float32)


def ljudbild(x):
    """Log-mel-spektrogram, form (rutor, 40). En ruta = 50 ms."""
    n = 1 + max(0, (len(x) - WIN) // HOP)
    ut = np.empty((n, _FB.shape[0]), dtype=np.float32)
    for s in range(0, n, BIT):
        e = min(n, s + BIT)
        idx = np.arange(WIN)[None, :] + HOP * np.arange(s, e)[:, None]
        spek = np.abs(np.fft.rfft(x[idx] * _FONSTER, axis=1)) ** 2
        ut[s:e] = np.log(spek @ _FB.T + 1e-6)
    return ut


def sek(ruta):
    return ruta * HOP / SR


def tid(s):
    m, s = divmod(s, 60)
    return f"{int(m):d}:{s:05.2f}"
