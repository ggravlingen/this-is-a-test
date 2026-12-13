"""Hitta en jingel (ljudmall) i ett avsnitt.

Skapa mall:  python3 jingel.py mall avsnitt.mp3 12:00.0 12:02.2 mallar/ny_markor.wav
Sök:         python3 jingel.py sok avsnitt.mp3 mallar/ny_markor.wav
"""
import subprocess
import sys
import numpy as np
from scipy.signal import fftconvolve
from ljud import avkoda, ljudbild, sek, tid


def normera_par(X, M):
    """Normera avsnitt och mall med avsnittets statistik så de blir jämförbara."""
    mu, sd = X.mean(0), X.std(0) + 1e-6
    X, M = (X - mu) / sd, (M - mu) / sd
    return X - X.mean(1, keepdims=True), M - M.mean(1, keepdims=True)


def till_sek(s):
    s = str(s)
    if ":" in s:
        m, r = s.split(":")
        return int(m) * 60 + float(r)
    return float(s)


def skapa_mall(avsnitt, start, slut, ut):
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(avsnitt),
                    "-ss", str(till_sek(start)), "-to", str(till_sek(slut)),
                    "-ac", "1", "-ar", "8000", "-map_metadata", "-1",
                    "-fflags", "+bitexact", str(ut)], check=True)


def hitta(X, M, troskel=0.8):
    """Alla ställen där mallen M förekommer i X (normerade ljudbilder).

    Returnerar lista med (start_sek, slut_sek, likhet).
    """
    L = len(M)
    X2 = np.convolve((X ** 2).sum(1), np.ones(L), "valid")
    c = fftconvolve(X, M[::-1, ::-1], mode="valid")[:, 0]
    c = c / (np.sqrt(X2 * (M ** 2).sum()) + 1e-6)
    traffar = []
    i = 0
    while i < len(c):
        if c[i] >= troskel:
            j = min(len(c), i + L)
            k = i + int(np.argmax(c[i:j]))     # bästa punkt i detta område
            traffar.append((sek(k), sek(k + L), float(c[k])))
            i = k + L
        else:
            i += 1
    return traffar


if __name__ == "__main__":
    if sys.argv[1] == "mall":
        skapa_mall(*sys.argv[2:6])
        print("Mall sparad:", sys.argv[5])
    else:
        X, M = normera_par(ljudbild(avkoda(sys.argv[2])),
                           ljudbild(avkoda(sys.argv[3])))
        for a, b, v in hitta(X, M):
            print(f"jingel {tid(a)} – {tid(b)}  likhet {v:.2f}")
