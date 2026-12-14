"""RSS: hitta en podds flöde, läsa avsnitt och skriva det städade flödet."""
import collections
import html
import os
import re
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from email.utils import format_datetime, parsedate_to_datetime

UA = "Mozilla/5.0 (podd-stadare; Home Assistant add-on)"

NS = {
    "itunes": "http://www.itunes.com/dtds/podcast-1.0.dtd",
    "content": "http://purl.org/rss/1.0/modules/content/",
    "atom": "http://www.w3.org/2005/Atom",
}
for _p, _u in NS.items():
    ET.register_namespace(_p, _u)


def hamta(url, timeout=60):
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()


def ladda_ner(url, sokvag):
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=600) as r, open(sokvag, "wb") as f:
        while bit := r.read(1 << 16):
            f.write(bit)


# ---------- hitta flödet ----------

def _ar_poddflode(data):
    return b"<rss" in data[:2000] and b"<enclosure" in data


def _normalisera(s):
    return re.sub(r"[^a-z0-9åäö]", "", s.lower())


def hitta_flode(url, logg=print):
    """Ta en webbsida eller ett RSS-flöde och returnera poddens RSS-adress."""
    data = hamta(url)
    if _ar_poddflode(data):
        return url
    sida = data.decode("utf-8", "replace")

    # 1) <link rel="alternate" type="application/rss+xml" href="...">
    for tagg in re.findall(r"<link[^>]+>", sida, re.I):
        if "rss+xml" in tagg.lower():
            m = re.search(r'href="([^"]+)"', tagg)
            if m:
                kandidat = html.unescape(m.group(1))
                try:
                    if _ar_poddflode(hamta(kandidat)):
                        return kandidat
                except Exception:
                    pass

    # 2) Acast-spelare inbäddade på sidan (även via sidans bloggflöde)
    texter = [sida]
    for tagg in re.findall(r"<link[^>]+>", sida, re.I):
        if "rss+xml" in tagg.lower() and "comments" not in tagg.lower():
            m = re.search(r'href="([^"]+)"', tagg)
            if m:
                try:
                    texter.append(hamta(html.unescape(m.group(1))).decode("utf-8", "replace"))
                except Exception:
                    pass
    ids = collections.Counter()
    for t in texter:
        ids.update(re.findall(r"(?:embed|shows|play)\.acast\.com/(?:\$/)?([A-Za-z0-9-]{20,})", t))
        ids.update(re.findall(r"acast\.com/public/shows/([A-Za-z0-9-]{20,})", t))
    rubrik = re.search(r"<title>([^<]*)</title>", sida, re.I)
    sajtnamn = ""
    if rubrik:
        sajtnamn = _normalisera(re.split(r"\s[-–—|:»]\s", html.unescape(rubrik.group(1)))[0])
    basta = None
    for show_id, _ in ids.most_common():
        kandidat = f"https://feeds.acast.com/public/shows/{show_id}"
        try:
            titel = las_flode(hamta(kandidat))["titel"]
        except Exception:
            continue
        if sajtnamn and sajtnamn in _normalisera(titel):
            logg(f"Hittade flödet \"{titel}\": {kandidat}")
            return kandidat
        basta = basta or (kandidat, titel)
    if basta:
        logg(f"Osäker gissning: \"{basta[1]}\" ({basta[0]}). "
             "Ange RSS-adressen direkt i poddar.yaml om det är fel podd.")
        return basta[0]
    raise RuntimeError(f"Hittade inget poddflöde på {url}. Ange RSS-adressen direkt.")


# ---------- läsa flöde ----------

def _text(el, sokvag):
    x = el.find(sokvag, NS)
    return x.text.strip() if x is not None and x.text else ""


def _sekunder(varde):
    """'1:02:03', '62:03' eller '3723' -> sekunder. None om okänt."""
    try:
        delar = [float(x) for x in varde.split(":")]
        s = sum(v * 60 ** i for i, v in enumerate(reversed(delar)))
        return s if s > 0 else None
    except ValueError:
        return None


def _bild(el):
    x = el.find("itunes:image", NS)
    if x is not None and x.get("href"):
        return x.get("href")
    return _text(el, "image/url")


def las_flode(data):
    rot = ET.fromstring(data)
    kanal = rot.find("channel")
    info = {
        "titel": _text(kanal, "title"),
        "lank": _text(kanal, "link"),
        "beskrivning": _text(kanal, "description"),
        "sprak": _text(kanal, "language"),
        "forfattare": _text(kanal, "itunes:author"),
        "bild": _bild(kanal),
        "avsnitt": [],
    }
    for item in kanal.findall("item"):
        enc = item.find("enclosure")
        if enc is None or not enc.get("url"):
            continue
        datum = _text(item, "pubDate")
        try:
            ts = parsedate_to_datetime(datum).timestamp()
        except Exception:
            ts = 0
        info["avsnitt"].append({
            "langd_flode": _sekunder(_text(item, "itunes:duration")),
            "guid": _text(item, "guid") or enc.get("url"),
            "titel": _text(item, "title"),
            "beskrivning": _text(item, "content:encoded") or _text(item, "description"),
            "lank": _text(item, "link"),
            "datum": ts,
            "bild": _bild(item),
            "sasong": _text(item, "itunes:season"),
            "nummer": _text(item, "itunes:episode"),
            "typ": _text(item, "itunes:episodeType"),
            "ljud": enc.get("url"),
        })
    info["avsnitt"].sort(key=lambda a: a["datum"], reverse=True)
    return info


# ---------- skriva flöde ----------

def _sub(el, tagg, text=None, **attr):
    if ":" in tagg:
        p, n = tagg.split(":")
        tagg = f"{{{NS[p]}}}{n}"
    x = ET.SubElement(el, tagg, {k: str(v) for k, v in attr.items()})
    if text is not None:
        x.text = str(text)
    return x


def _hms(s):
    s = int(round(s))
    return f"{s // 3600}:{s // 60 % 60:02d}:{s % 60:02d}"


def skriv_flode(info, avsnitt, flodes_url, sokvag, ny_adress=None):
    """Skriv RSS för de städade avsnitten. `avsnitt`: lista av dict (nyast först).

    `ny_adress`: flödet har flyttat dit (itunes:new-feed-url), för gamla adresser.
    """
    rss = ET.Element("rss", {"version": "2.0"})
    k = ET.SubElement(rss, "channel")
    _sub(k, "title", f"{info['titel']} (reklamfri)")
    _sub(k, "link", info["lank"] or flodes_url)
    _sub(k, "description", info["beskrivning"])
    if info["sprak"]:
        _sub(k, "language", info["sprak"])
    _sub(k, "atom:link", href=flodes_url, rel="self", type="application/rss+xml")
    _sub(k, "itunes:block", "Yes")          # håll flödet borta från poddkataloger
    if ny_adress:
        _sub(k, "itunes:new-feed-url", ny_adress)
    if info["forfattare"]:
        _sub(k, "itunes:author", info["forfattare"])
    if info["bild"]:
        _sub(k, "itunes:image", href=info["bild"])
        bild = _sub(k, "image")
        _sub(bild, "url", info["bild"])
        _sub(bild, "title", info["titel"])
        _sub(bild, "link", info["lank"] or flodes_url)
    for a in avsnitt:
        i = _sub(k, "item")
        _sub(i, "title", a["titel"])
        _sub(i, "guid", a["guid"], isPermaLink="false")
        if a["datum"]:
            _sub(i, "pubDate", format_datetime(datetime.fromtimestamp(a["datum"], timezone.utc)))
        if a.get("lank"):
            _sub(i, "link", a["lank"])
        _sub(i, "description", a["beskrivning"])
        _sub(i, "content:encoded", a["beskrivning"])
        _sub(i, "enclosure", url=a["fil_url"], length=a["bytes"], type="audio/mpeg")
        _sub(i, "itunes:duration", _hms(a["stadad_sek"]))
        if a.get("bild"):
            _sub(i, "itunes:image", href=a["bild"])
        if a.get("sasong"):
            _sub(i, "itunes:season", a["sasong"])
        if a.get("nummer"):
            _sub(i, "itunes:episode", a["nummer"])
        if a.get("typ"):
            _sub(i, "itunes:episodeType", a["typ"])
    ET.indent(rss)
    tmp = sokvag + ".tmp"
    ET.ElementTree(rss).write(tmp, encoding="utf-8", xml_declaration=True)
    os.replace(tmp, sokvag)


def skriv_opml(poddar, sokvag):
    """Skriv en OPML-fil. `poddar`: lista av (titel, flödesadress)."""
    opml = ET.Element("opml", {"version": "1.0"})
    head = ET.SubElement(opml, "head")
    ET.SubElement(head, "title").text = "Podd-städaren: reklamfria poddar"
    lista = ET.SubElement(ET.SubElement(opml, "body"), "outline", {"text": "feeds"})
    for titel, url in poddar:
        ET.SubElement(lista, "outline", {"type": "rss", "text": titel,
                                         "title": titel, "xmlUrl": url})
    ET.indent(opml)
    tmp = sokvag + ".tmp"
    ET.ElementTree(opml).write(tmp, encoding="utf-8", xml_declaration=True)
    os.replace(tmp, sokvag)
