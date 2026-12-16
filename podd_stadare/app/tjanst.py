"""Podd-städare: huvudloop för Home Assistant-add-on:en.

Läser poddar.yaml, hämtar nya avsnitt, tar bort Acast-reklam och skriver
privata RSS-flöden under HA:s www-mapp (serveras på /local/...).
"""
import json
import os
import re
import secrets
import shutil
import signal
import sys
import tempfile
import time
import traceback
import urllib.parse
import urllib.request

import yaml

import flode
import webb
from ljud import tid
from kallor import valj_kalla
from stada import stada

HA = os.environ.get("PODD_HA_DIR", "/homeassistant")
DATA = os.environ.get("PODD_DATA_DIR", "/data")
POD_YAML = os.path.join(HA, "podd", "poddar.yaml")
WWW = os.path.join(HA, "www", "podd")
TILLSTAND = os.path.join(DATA, "tillstand.json")
SPARADE = os.path.join(DATA, "sparade.json")      # skrivs av webb.py
EXEMPEL = os.path.join(os.path.dirname(os.path.abspath(__file__)), "poddar.exempel.yaml")


def logg(*a):
    print(time.strftime("%Y-%m-%d %H:%M:%S"), *a, flush=True)


# ---------- inställningar och tillstånd ----------

def las_installningar():
    std = {"extern_url": "", "hemlig_nyckel": "", "intervall_minuter": 60, "behall_avsnitt": 5,
           "pinga_overcast": True, "notifiera": True}
    sokvag = os.path.join(DATA, "options.json")
    if os.path.exists(sokvag):
        with open(sokvag) as f:
            std.update(json.load(f))
    std["extern_url"] = std["extern_url"].rstrip("/")
    return std


NYCKEL_MONSTER = re.compile(r"^[A-Za-z0-9_-]{16,}$")
GAMMAL_ADRESS_DAGAR = 30     # så länge en gammal nyckel hänvisar till den nya
FEL_GRANS = 3                # misslyckade kontroller i rad innan notis
# Ljudfilerna läggs i en undermapp med det här namnet. Supervisor hoppar alltid
# över "**/__pycache__/*" när den säkerhetskopierar /config, så ljudet följer
# inte med i Home Assistants säkerhetskopior. Flöden och OPML följer med.
# Ljudet går att hämta och städa igen; saknas en fil städas avsnittet om.
LJUDMAPP = "__pycache__"


def las_tillstand():
    if os.path.exists(TILLSTAND):
        with open(TILLSTAND) as f:
            t = json.load(f)
    else:
        t = {"nyckel": secrets.token_urlsafe(24), "poddar": {}}
    t.setdefault("slumpnyckel", t["nyckel"])
    t.setdefault("gamla_nycklar", {})        # nyckel -> tidpunkt då den slutar gälla
    t.setdefault("fel_i_rad", {})            # podd-id -> antal misslyckade kontroller
    return t


def valj_nyckel(inst, t):
    """Använd egen nyckel om den är satt, annars den slumpade.

    Byts nyckeln flyttas de städade filerna till den nya adressen. Den gamla
    adressen får i GAMMAL_ADRESS_DAGAR dagar ett flöde med itunes:new-feed-url
    som pekar på den nya, så att Overcast flyttar prenumerationen själv.
    """
    egen = (inst.get("hemlig_nyckel") or "").strip()
    if egen and not NYCKEL_MONSTER.match(egen):
        logg("VARNING: hemlig_nyckel måste vara minst 16 tecken och bara innehålla "
             "a–z, A–Z, 0–9, - och _. Använder den slumpade nyckeln istället.")
        egen = ""
    onskad = egen or t["slumpnyckel"]
    if onskad == t["nyckel"]:
        return
    gammal, ny = os.path.join(WWW, t["nyckel"]), os.path.join(WWW, onskad)
    if os.path.isdir(gammal) and not os.path.exists(ny):
        os.rename(gammal, ny)
    else:
        shutil.rmtree(gammal, ignore_errors=True)
    t["gamla_nycklar"][t["nyckel"]] = time.time() + GAMMAL_ADRESS_DAGAR * 86400
    t["gamla_nycklar"].pop(onskad, None)     # tillbaka till en tidigare nyckel
    t["nyckel"] = onskad
    spara_tillstand(t)
    logg(f"Den hemliga nyckeln är ändrad. De gamla adresserna hänvisar till de nya i "
         f"{GAMMAL_ADRESS_DAGAR} dagar, så Overcast hinner flytta prenumerationerna själv.")


def gamla_nycklar(t):
    """Gamla nycklar som fortfarande ska hänvisa vidare. Utgångna tas bort från disk."""
    for nyckel, slut in list(t["gamla_nycklar"].items()):
        if time.time() > slut:
            shutil.rmtree(os.path.join(WWW, nyckel), ignore_errors=True)
            del t["gamla_nycklar"][nyckel]
            logg("Den gamla adressen med en tidigare nyckel är nu borttagen.")
    return list(t["gamla_nycklar"])


def spara_tillstand(t):
    tmp = TILLSTAND + ".tmp"
    with open(tmp, "w") as f:
        json.dump(t, f, ensure_ascii=False, indent=1)
    os.replace(tmp, TILLSTAND)


def kortnamn(namn):
    s = namn.lower().replace("å", "a").replace("ä", "a").replace("ö", "o")
    return re.sub(r"[^a-z0-9]+", "-", s).strip("-") or "podd"


def las_poddar():
    if not os.path.exists(POD_YAML):
        os.makedirs(os.path.dirname(POD_YAML), exist_ok=True)
        shutil.copy(EXEMPEL, POD_YAML)
        logg(f"Skapade {POD_YAML.replace(HA, '/config')} med ett exempel. Redigera den!")
    with open(POD_YAML) as f:
        innehall = yaml.safe_load(f) or {}
    poddar = []
    for p in innehall.get("poddar") or []:
        if not isinstance(p, dict) or not p.get("url"):
            logg("Hoppar över en podd utan url i poddar.yaml:", p)
            continue
        p.setdefault("namn", p["url"])
        p["id"] = kortnamn(str(p.get("id") or p["namn"]))
        poddar.append(p)
    return poddar


# ---------- Home Assistant och Overcast ----------

def ha_anrop(sokvag, data):
    token = os.environ.get("SUPERVISOR_TOKEN")
    if not token:
        return
    req = urllib.request.Request(
        f"http://supervisor/core/api/{sokvag}", data=json.dumps(data).encode(),
        headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"})
    try:
        urllib.request.urlopen(req, timeout=10).read()
    except Exception as e:
        logg("Kunde inte nå Home Assistant:", e)


def pinga_overcast(flodes_url):
    try:
        urllib.request.urlopen("https://overcast.fm/ping?urlprefix=" +
                               urllib.parse.quote(flodes_url, safe=""), timeout=20).read()
        logg("Pingade Overcast.")
    except Exception as e:
        logg("Overcast-ping misslyckades (inte farligt):", e)


# ---------- en podd ----------

def hantera_podd(p, inst, t):
    pid = p["id"]
    behall = int(p.get("behall_avsnitt", inst["behall_avsnitt"]))
    pt = t["poddar"].setdefault(pid, {"flode": None, "flode_for": None, "avsnitt": {}})
    if "kalla" in pt:                        # tillstånd från version < 0.3
        pt["flode"], pt["flode_for"] = pt.pop("kalla"), pt.pop("kalla_for")

    if pt["flode_for"] != p["url"]:          # ny eller ändrad url
        pt["flode"] = flode.hitta_flode(p["url"], logg)
        pt["flode_for"] = p["url"]
    info = flode.las_flode(flode.hamta(pt["flode"]))
    pt["titel"] = info["titel"]

    mapp = os.path.join(WWW, t["nyckel"], pid)
    ljudmapp = os.path.join(mapp, LJUDMAPP)
    os.makedirs(ljudmapp, exist_ok=True)
    bas = f"{inst['extern_url']}/local/podd/{t['nyckel']}/{pid}/{LJUDMAPP}"
    for guid, a in list(pt["avsnitt"].items()):
        gammal, ny = os.path.join(mapp, a["fil"]), os.path.join(ljudmapp, a["fil"])
        if os.path.exists(gammal) and not os.path.exists(ny):
            os.replace(gammal, ny)              # flytt från tidigare versioner
        if not os.path.exists(ny):              # t.ex. efter återställd säkerhetskopia
            logg(f"[{p['namn']}] Ljudfilen saknas, städar om: {a['titel']}")
            del pt["avsnitt"][guid]
    flodes_url = adress(inst, t, f"{pid}/feed.xml")

    # De senaste `behall` avsnitten, plus äldre som är sparade på sidan.
    sparade = set(webb.las_sparade(SPARADE).get(pid, []))
    aktuella = info["avsnitt"][:behall] + [a for a in info["avsnitt"][behall:]
                                           if a["guid"] in sparade]
    # Sparade avsnitt som originalflödet inte längre har ligger kvar ändå.
    i_flodet = {a["guid"] for a in aktuella}
    aktuella = sorted(aktuella + [a for g, a in pt["avsnitt"].items()
                                  if g in sparade and g not in i_flodet],
                      key=lambda a: a.get("datum") or 0, reverse=True)
    nya = []
    for a in aktuella:
        if a["guid"] in pt["avsnitt"]:
            continue
        logg(f"[{p['namn']}] Städar: {a['titel']}")
        webb.uppdatera(just_nu=f"{p['namn']}: {a['titel']}")
        filnamn = kortnamn(a["guid"])[-40:] + ".mp3"
        with tempfile.TemporaryDirectory(dir=DATA, prefix="arbete-") as tmp:
            original = os.path.join(tmp, "original")
            flode.ladda_ner(a["ljud"], original)
            klar = os.path.join(tmp, "stadad.mp3")
            kalla = valj_kalla(a["ljud"], p.get("kalla"))
            r = stada(original, klar, kalla, a.get("langd_flode"))
            shutil.move(klar, os.path.join(ljudmapp, filnamn))
        n = len(r["pauser"])
        pauser = "1 reklampaus borttagen" if n == 1 else f"{n} reklampauser borttagna"
        if n:
            notis = f"Reklamfri: {pauser} ({tid(r['borttaget_sek'])[:-3]})."
        elif kalla.namn == "ingen":
            notis = "Okänd poddplattform – ingen reklam togs bort."
        else:
            notis = "Ingen reklam hittades."
        if r["varningar"]:
            notis += " Obs: " + " ".join(r["varningar"])
        logg(f"[{p['namn']}] ({kalla.namn}) {notis}")
        a.update(r, fil=filnamn, notis=notis,
                 bytes=os.path.getsize(os.path.join(ljudmapp, filnamn)))
        pt["avsnitt"][a["guid"]] = a
        nya.append(a)
        # publicera direkt efter varje avsnitt så det nyaste syns snabbt
        skriv(info, pt, aktuella, bas, flodes_url, mapp, t)
        spara_tillstand(t)

    # städa bort gamla avsnitt
    behall_guid = {a["guid"] for a in aktuella}
    for guid in list(pt["avsnitt"]):
        if guid not in behall_guid:
            fil = os.path.join(ljudmapp, pt["avsnitt"][guid]["fil"])
            if os.path.exists(fil):
                os.remove(fil)
            del pt["avsnitt"][guid]
    skriv(info, pt, aktuella, bas, flodes_url, mapp, t)
    spara_tillstand(t)

    if nya:
        if inst["pinga_overcast"] and inst["extern_url"]:
            pinga_overcast(flodes_url)
        for a in nya:
            ha_anrop("events/podd_stadare_nytt_avsnitt", {
                "podd": p["namn"], "titel": a["titel"],
                "pauser": len(a["pauser"]), "borttaget_sek": a["borttaget_sek"]})
        if inst["notifiera"]:
            ha_anrop("services/persistent_notification/create", {
                "notification_id": f"podd_stadare_{pid}",
                "title": f"{p['namn']}: {len(nya)} nytt avsnitt" if len(nya) == 1
                else f"{p['namn']}: {len(nya)} nya avsnitt",
                "message": "\n".join(f"- {a['titel']}: {a['notis']}" for a in nya)})
    return flodes_url


def skriv(info, pt, aktuella, bas, flodes_url, mapp, t):
    klara = []
    for a in aktuella:
        s = pt["avsnitt"].get(a["guid"])
        if s:
            klara.append(dict(s, fil_url=f"{bas}/{s['fil']}"))
    flode.skriv_flode(info, klara, flodes_url, os.path.join(mapp, "feed.xml"))
    # Samma flöde på gamla adresser, med hänvisning hit. Ljudfilerna ligger
    # bara på den nya adressen; flödet pekar dit.
    pid = os.path.basename(mapp)
    for nyckel in gamla_nycklar(t):
        gmapp = os.path.join(WWW, nyckel, pid)
        os.makedirs(gmapp, exist_ok=True)
        flode.skriv_flode(info, klara, flodes_url, os.path.join(gmapp, "feed.xml"),
                          ny_adress=flodes_url)


# ---------- huvudloop ----------

def adress(inst, t, del_):
    """Extern adress till en fil under /local/podd/<nyckel>/."""
    return f"{inst['extern_url']}/local/podd/{t['nyckel']}/{del_}"


def skriv_opml(poddar, inst, t):
    """Skriv poddar.opml med alla reklamfria flöden från poddar.yaml."""
    rader = []
    for p in poddar:
        titel = t["poddar"].get(p["id"], {}).get("titel") or p["namn"]
        rader.append((f"{titel} (reklamfri)", adress(inst, t, f"{p['id']}/feed.xml")))
    mapp = os.path.join(WWW, t["nyckel"])
    os.makedirs(mapp, exist_ok=True)
    flode.skriv_opml(rader, os.path.join(mapp, "poddar.opml"))
    return adress(inst, t, "poddar.opml")


def notifiera_fel(inst, t, pid, namn, fel):
    """Räkna misslyckade kontroller i rad och notifiera när de blir för många.

    `fel` är None när kontrollen lyckades; då tas en tidigare felnotis bort.
    """
    antal = t["fel_i_rad"].get(pid, 0)
    if fel is None:
        if antal >= FEL_GRANS:
            logg(f"[{namn}] Fungerar igen.")
            ha_anrop("services/persistent_notification/dismiss",
                     {"notification_id": f"podd_stadare_fel_{pid}"})
        t["fel_i_rad"].pop(pid, None)
        return
    antal += 1
    t["fel_i_rad"][pid] = antal
    if antal == FEL_GRANS and inst["notifiera"]:
        ha_anrop("services/persistent_notification/create", {
            "notification_id": f"podd_stadare_fel_{pid}",
            "title": f"Podd-städare: {namn} fungerar inte",
            "message": f"De senaste {antal} kontrollerna misslyckades, så nya avsnitt "
                       f"kommer inte fram till Overcast.\n\nSenaste felet: {fel}\n\n"
                       "Notisen försvinner av sig själv när det fungerar igen."})


def kor_en_gang(inst, t):
    try:
        poddar = las_poddar()
        notifiera_fel(inst, t, "_yaml", "poddar.yaml", None)
    except Exception as e:
        logg(f"Kunde inte läsa poddar.yaml: {e}")
        notifiera_fel(inst, t, "_yaml", "poddar.yaml", f"Kunde inte läsa poddar.yaml: {e}")
        spara_tillstand(t)
        webb.uppdatera(just_nu=None, fel={"_yaml": str(e)}, senast=time.time())
        return {}, None
    # OPML-filen och adresserna är kända direkt; visa dem innan städningen,
    # som första gången kan ta lång tid.
    webb.uppdatera(poddar=poddar, opml=skriv_opml(poddar, inst, t),
                   adresser={p["id"]: adress(inst, t, f"{p['id']}/feed.xml") for p in poddar})
    flodes_urler, fel = {}, {}
    for p in poddar:
        try:
            flodes_urler[p["namn"]] = hantera_podd(p, inst, t)
            notifiera_fel(inst, t, p["id"], p["namn"], None)
        except Exception as e:
            fel[p["id"]] = str(e)
            logg(f"[{p['namn']}] Fel: {e}")
            traceback.print_exc()
            notifiera_fel(inst, t, p["id"], p["namn"], str(e))
    # ta bort poddar som strukits ur poddar.yaml
    aktiva = {p["id"] for p in poddar}
    webb.SPARADE_FIL = webb.SPARADE_FIL or SPARADE
    webb.rensa_sparade(aktiva)
    for pid in list(t["poddar"]):
        if pid not in aktiva:
            for nyckel in [t["nyckel"], *t["gamla_nycklar"]]:
                shutil.rmtree(os.path.join(WWW, nyckel, pid), ignore_errors=True)
            del t["poddar"][pid]
            logg(f"Tog bort {pid} (finns inte längre i poddar.yaml).")
    for pid in list(t["fel_i_rad"]):                 # felnotiser för borttagna poddar
        if pid not in aktiva and pid != "_yaml":
            if t["fel_i_rad"].pop(pid) >= FEL_GRANS:
                ha_anrop("services/persistent_notification/dismiss",
                         {"notification_id": f"podd_stadare_fel_{pid}"})
    spara_tillstand(t)
    opml = skriv_opml(poddar, inst, t)
    webb.uppdatera(just_nu=None, fel=fel, opml=opml, senast=time.time())
    return flodes_urler, opml


def stada_rester():
    """Ta bort halvfärdiga nedladdningar från en körning som avbröts."""
    for namn in os.listdir(DATA):
        if namn.startswith("arbete-"):
            shutil.rmtree(os.path.join(DATA, namn), ignore_errors=True)


def main():
    # Home Assistant stoppar add-on:en med SIGTERM; avsluta snyggt så att
    # temporära filer hinner tas bort.
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))
    stada_rester()
    inst = las_installningar()
    t = las_tillstand()
    spara_tillstand(t)
    www_fanns = os.path.isdir(os.path.join(HA, "www"))
    os.makedirs(WWW, exist_ok=True)
    if not www_fanns:
        logg("Skapade mappen www. Starta om Home Assistant en gång så att /local/ börjar fungera.")
    valj_nyckel(inst, t)
    if not inst["extern_url"]:
        logg("VARNING: extern_url är inte satt i add-on:ens konfiguration. "
             "Overcast behöver en adress som nås från internet, t.ex. din Nabu Casa-adress.")

    en_gang = "--en-gang" in sys.argv
    webb.uppdatera(inst=inst, www=WWW)
    if not en_gang:
        tillatna = os.environ.get("PODD_WEBB_TILLATNA")   # bara för test utanför HA
        webb.starta(TILLSTAND, tillatna.split(",") if tillatna else None, SPARADE)
    visade = None
    while True:
        start = time.time()
        urler, opml = kor_en_gang(inst, t)
        if opml and (urler, opml) != visade:
            logg("Prenumerera i Overcast (+ → Add URL) på:")
            for namn, url in urler.items():
                logg(f"  {namn}: {url}")
            logg(f"Alla flöden på en gång (OPML, importera i Overcast): {opml}")
            visade = (urler, opml)
        if en_gang:
            break
        vanta = max(60, inst["intervall_minuter"] * 60 - (time.time() - start))
        webb.uppdatera(nasta=time.time() + vanta)
        if webb.KOR_NU.wait(vanta):
            logg("Kontroll startad från add-on:ens sida.")
        webb.KOR_NU.clear()


if __name__ == "__main__":
    main()
