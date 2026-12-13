"""Klipp bort reklam ur ett poddavsnitt.

Vilken reklam som hittas bestäms av en källa (se kallor/): Acast, Podspace osv.

Fristående användning:
  python3 stada.py avsnitt.mp3 --ut stadad.mp3 [--kalla acast|podspace]
"""
import argparse
import json
import os
import subprocess
import tempfile

from kallor import valj_kalla
from ljud import tid


def ljudkodek(fil):
    ut = subprocess.run(
        ["ffprobe", "-v", "error", "-select_streams", "a:0",
         "-show_entries", "stream=codec_name", "-of", "json", fil],
        check=True, capture_output=True, text=True).stdout
    strommar = json.loads(ut).get("streams", [])
    return strommar[0]["codec_name"] if strommar else None


def klipp(infil, bort, langd, utfil):
    """Skriv en MP3 med allt utom intervallen i `bort` (sekunder).

    MP3 kopieras utan omkodning; andra format (t.ex. AAC) kodas om till MP3.
    """
    behall, t = [], 0.0
    for a, b in sorted(bort):
        if a > t:
            behall.append((t, a))
        t = max(t, b)
    if t < langd:
        behall.append((t, langd))
    kodning = ["-c:a", "copy"] if ljudkodek(infil) == "mp3" else \
        ["-c:a", "libmp3lame", "-b:a", "128k"]
    with tempfile.NamedTemporaryFile("w", suffix=".txt", delete=False) as f:
        absin = os.path.abspath(infil).replace("'", "'\\''")
        for a, b in behall:
            f.write(f"file '{absin}'\ninpoint {a:.3f}\noutpoint {b:.3f}\n")
        lista = f.name
    try:
        subprocess.run(["ffmpeg", "-v", "fatal", "-y", "-f", "concat", "-safe", "0",
                        "-i", lista, "-vn", *kodning, "-map_metadata", "-1",
                        "-f", "mp3", utfil], check=True)
    finally:
        os.unlink(lista)
    return sum(b - a for a, b in behall)


def stada(infil, utfil, kalla, forvantad=None):
    """Städa `infil` till `utfil` med `kalla`. Returnerar en sammanfattning (dict).

    `forvantad`: avsnittets längd utan reklam enligt flödet, om känd.
    """
    r = kalla.hitta_reklam(infil, forvantad)
    langd = float(subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration",
         "-of", "csv=p=0", infil], check=True, capture_output=True, text=True).stdout)
    kvar = klipp(infil, r.pauser, langd, utfil)
    return {
        "kalla": kalla.namn,
        "original_sek": round(langd, 2),
        "stadad_sek": round(kvar, 2),
        "borttaget_sek": round(langd - kvar, 2),
        "pauser": [[round(a, 2), round(b, 2)] for a, b in r.pauser],
        "varningar": r.varningar,
    }


def main():
    p = argparse.ArgumentParser()
    p.add_argument("fil")
    p.add_argument("--ut", required=True)
    p.add_argument("--kalla", default="acast")
    a = p.parse_args()
    r = stada(a.fil, a.ut, valj_kalla("", a.kalla))
    print(f"Original: {tid(r['original_sek'])}   Städad: {tid(r['stadad_sek'])}   "
          f"Borttaget: {tid(r['borttaget_sek'])}")
    for s, e in r["pauser"]:
        print(f"  reklam {tid(s)} – {tid(e)}  ({e - s:.0f} s)")
    for v in r["varningar"]:
        print("VARNING:", v)


if __name__ == "__main__":
    main()
