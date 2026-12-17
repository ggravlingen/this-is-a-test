"""Add-on:ens egen sida, som Home Assistant visar via ingress.

Servern lyssnar bara på ingress-porten och svarar bara Home Assistants
Supervisor, som sköter inloggningen. Inga portar öppnas mot nätverket.
"""
import html
import json
import os
import shutil
import threading
import time
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from ljud import tid

PORT = 8099
SUPERVISOR_IP = "172.30.32.2"

# Delas med huvudloopen. Ersätts som helhet (aldrig ändras på plats), så att
# sidan alltid ser en hel och konsekvent ögonblicksbild.
STATUS = {"just_nu": None, "senast": None, "nasta": None, "fel": {}, "www": None,
          "poddar": [], "inst": {}, "opml": None, "adresser": {}}
KOR_NU = threading.Event()

# Sparade avsnitt ({podd-id: [guid, ...]}) i en egen fil som bara sidan
# ändrar, så att den inte krockar med huvudloopens tillstand.json.
SPARADE_FIL = None
_sparlas = threading.Lock()


def las_sparade(fil=None):
    try:
        with open(fil or SPARADE_FIL) as f:
            return {pid: list(g) for pid, g in json.load(f).items()}
    except (OSError, ValueError, TypeError, AttributeError):
        return {}


def _skriv_sparade(data):
    tmp = SPARADE_FIL + ".tmp"
    with open(tmp, "w") as f:
        json.dump(data, f, ensure_ascii=False, indent=1)
    os.replace(tmp, SPARADE_FIL)


def vaxla_sparad(pid, guid):
    """Spara avsnittet, eller sluta spara det om det redan är sparat."""
    with _sparlas:
        data = las_sparade()
        lista = data.setdefault(pid, [])
        if guid in lista:
            lista.remove(guid)
        else:
            lista.append(guid)
        if not lista:
            del data[pid]
        _skriv_sparade(data)


def rensa_sparade(aktiva):
    """Glöm sparade avsnitt för poddar som har tagits bort ur poddar.yaml."""
    with _sparlas:
        data = las_sparade()
        kvar = {pid: g for pid, g in data.items() if pid in aktiva}
        if kvar != data:
            _skriv_sparade(kvar)


def uppdatera(**andringar):
    global STATUS
    STATUS = {**STATUS, **andringar}


def _klocka(ts):
    return time.strftime("%Y-%m-%d %H:%M", time.localtime(ts)) if ts else "–"


def _kopiera(url):
    u = html.escape(url or "")
    return (f'<div class="adress"><code>{u}</code>'
            f'<button type="button" onclick="kopiera(this, \'{u}\')">Kopiera</button></div>')


def _detaljer(a):
    n = len(a.get("pauser", []))
    delar = [a["kalla"]] if a.get("kalla") else []
    if n:
        delar += ["1 paus" if n == 1 else f"{n} pauser",
                  f'{tid(a.get("borttaget_sek", 0))[:-3]} borttaget']
    else:
        delar.append("ingen reklam hittades")
    return " · ".join(delar)


def _avsnitt_html(pid, a, sparad):
    e = html.escape
    etikett = "Sluta spara" if sparad else "Spara: ligger kvar tills du tar bort stjärnan"
    return f'''<li>
  <form method="post" action="spara" class="stjarna">
    <input type="hidden" name="pid" value="{e(pid)}"><input type="hidden" name="guid" value="{e(a["guid"])}">
    <button type="submit" class="{"pa" if sparad else ""}" title="{etikett}" aria-label="{etikett}"
      aria-pressed="{"true" if sparad else "false"}">{"&#9733;" if sparad else "&#9734;"}</button>
  </form>
  <span class="titel">{e(a["titel"])}</span>
  <small><span class="sparad-text">{"sparad · " if sparad else ""}</span>{e(_detaljer(a))}</small>
</li>'''


def _mb(byte):
    """Megabyte med svensk formatering: '1 234 MB', '12,3 MB'."""
    v = byte / 1e6
    text = f"{v:,.0f}".replace(",", " ") if v >= 10 or v == 0 else f"{v:.1f}".replace(".", ",")
    return f"{text} MB"


def diskanvandning(www, nyckel, poddar):
    """Byte och antal avsnitt per podd, utifrån filerna på disken."""
    rader = []
    for p in poddar:
        mapp = os.path.join(www, nyckel, p["id"]) if www and nyckel else None
        storlek = antal = 0
        if mapp and os.path.isdir(mapp):
            for rot, _, filer in os.walk(mapp):     # ljudet ligger i en undermapp
                for namn in filer:
                    storlek += os.path.getsize(os.path.join(rot, namn))
                    antal += namn.endswith(".mp3")
        rader.append((p, storlek, antal))
    rader.sort(key=lambda r: r[1], reverse=True)
    try:
        ledigt = shutil.disk_usage(www).free if www else None
    except OSError:
        ledigt = None
    return rader, ledigt


def _disk_html(rader, ledigt, titlar):
    e = html.escape
    total = sum(r[1] for r in rader)
    avsnitt = sum(r[2] for r in rader)
    storst = max((r[1] for r in rader), default=0) or 1
    under = [f"{avsnitt} avsnitt i {len(rader)} {'podd' if len(rader) == 1 else 'poddar'}"]
    if ledigt is not None:
        under.append(f"{ledigt / 1e9:.1f} GB ledigt på disken".replace(".", ","))
    staplar = "".join(f'''
    <div class="rad" tabindex="0">
      <span class="namn">{e(titlar.get(p["id"], p["namn"]))}<span class="antal"> · {n} avsnitt</span></span>
      <span class="spar"><span class="stapel" style="width:{100 * b / storst:.1f}%"></span>
        <span class="tips" role="tooltip">{n} avsnitt · {_mb(b)}</span></span>
      <span class="varde">{_mb(b)}</span>
    </div>''' for p, b, n in rader)
    return f'''
<section>
  <h2>Diskanvändning</h2>
  <div class="hero">{_mb(total)}</div>
  <p class="svag">{" · ".join(under)}</p>
  <div class="staplar">{staplar}</div>
</section>'''


def sida(tillstand_fil):
    s = STATUS
    try:
        with open(tillstand_fil) as f:
            t = json.load(f)
    except (OSError, ValueError):
        t = {"poddar": {}}
    e = html.escape
    inst = s["inst"]
    sparade = las_sparade()
    delar = []

    if not inst.get("extern_url"):
        delar.append('<p class="varning">Ingen extern adress är inställd. Fyll i '
                     '<code>extern_url</code> under Konfiguration, annars kan Overcast '
                     'inte hämta flödena.</p>')

    if s["fel"].get("_yaml"):
        delar.append('<p class="varning">poddar.yaml kunde inte läsas, så inga poddar '
                     f'kontrolleras: {e(s["fel"]["_yaml"])}</p>')

    gamla = t.get("gamla_nycklar") or {}
    if gamla:
        slut = time.strftime("%Y-%m-%d", time.localtime(max(gamla.values())))
        delar.append('<p>Den hemliga nyckeln har bytts. De gamla adresserna hänvisar till '
                     f'de nya till och med {slut}, så Overcast flyttar prenumerationerna '
                     'själv. Du behöver inte göra något.</p>')

    if s["opml"]:
        delar.append(f'''
<section>
  <h2>Alla flöden på en gång (OPML)</h2>
  <p>Importera filen i Overcast för att lägga till alla poddar i ett steg.</p>
  {_kopiera(s["opml"])}
  <p><a href="{e(s["opml"])}" target="_blank" rel="noopener">Ladda ner poddar.opml</a></p>
</section>''')

    if s["just_nu"]:
        laget = f'Städar just nu: <b>{e(s["just_nu"])}</b>'
    else:
        laget = f'Nästa kontroll: {_klocka(s["nasta"])}'
    delar.append(f'''
<section>
  <h2>Läge</h2>
  <p>Senaste kontroll: {_klocka(s["senast"])} · {laget}</p>
  <form method="post" action="kontrollera"><button type="submit">Kontrollera nu</button></form>
</section>''')

    if s["poddar"]:
        titlar = {pid: pt.get("titel") for pid, pt in t["poddar"].items() if pt.get("titel")}
        rader, ledigt = diskanvandning(s["www"], t.get("nyckel"), s["poddar"])
        delar.append(_disk_html(rader, ledigt, titlar))

    kort = []
    for p in s["poddar"]:
        pt = t["poddar"].get(p["id"], {})
        titel = pt.get("titel") or p["namn"]
        avsnitt = sorted(pt.get("avsnitt", {}).values(), key=lambda a: a.get("datum") or 0, reverse=True)
        fel = s["fel"].get(p["id"])
        mina = set(sparade.get(p["id"], []))
        rader = "".join(
            _avsnitt_html(p["id"], a, a["guid"] in mina)
            for a in avsnitt) or "<li><small>Inga städade avsnitt än.</small></li>"
        kort.append(f'''
<article>
  <h3>{e(titel)}</h3>
  {f'<p class="varning">Fel vid senaste kontroll: {e(fel)}</p>' if fel else ''}
  {_kopiera(s["adresser"].get(p["id"], ""))}
  <ul>{rader}</ul>
</article>''')
    if kort:
        delar.append('<section><h2>Poddar</h2>' + "".join(kort) + '</section>')
    else:
        delar.append('<section><h2>Poddar</h2><p>Inga poddar ännu. Lägg till dem i '
                     '<code>/config/podd/poddar.yaml</code> och tryck <i>Kontrollera nu</i>.</p></section>')

    return f'''<!DOCTYPE html>
<html lang="sv"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Podd-städare</title>
<style>
  :root {{ color-scheme: light dark; --bg:#fafafa; --kort:#fff; --text:#1c1c1c; --svag:#6b6b6b;
          --kant:#e3e3e3; --accent:#03a9f4; --varn:#b45309; }}
  @media (prefers-color-scheme: dark) {{
    :root {{ --bg:#111; --kort:#1c1c1c; --text:#e6e6e6; --svag:#9a9a9a; --kant:#2e2e2e; --varn:#f59e0b; }} }}
  body {{ font: 15px/1.5 system-ui, sans-serif; background:var(--bg); color:var(--text);
         margin:0; padding:24px; max-width:900px; }}
  header {{ display:flex; align-items:center; gap:12px; margin:0 0 16px; }}
  h1 {{ font-size:24px; margin:0; }}
  .tillbaka {{ background:transparent; color:var(--accent); border:1px solid var(--kant); }} h2 {{ font-size:18px; margin:28px 0 8px; }}
  h3 {{ font-size:16px; margin:0 0 8px; }}
  article {{ background:var(--kort); border:1px solid var(--kant); border-radius:12px;
             padding:16px; margin:12px 0; }}
  .adress {{ display:flex; gap:8px; align-items:center; margin:8px 0; }}
  code {{ flex:1; overflow-wrap:anywhere; background:var(--bg); border:1px solid var(--kant);
          border-radius:6px; padding:6px 8px; font-size:13px; }}
  button {{ background:var(--accent); color:#fff; border:0; border-radius:6px; padding:7px 12px;
            font:inherit; cursor:pointer; white-space:nowrap; }}
  ul {{ list-style:none; padding:0; margin:8px 0 0; }}
  li {{ display:flex; align-items:center; gap:8px; padding:6px 0;
        border-top:1px solid var(--kant); }}
  li .titel {{ flex:1; min-width:0; }}
  .stjarna {{ margin:0; }}
  .stjarna button {{ background:transparent; color:var(--svag); padding:0 4px; font-size:20px;
                     line-height:1; }}
  .stjarna button.pa {{ color:#f5b301; }}
  .stjarna button:hover {{ color:#f5b301; }}
  @media (max-width:560px) {{ li {{ flex-wrap:wrap; }} li small {{ flex-basis:100%; padding-left:32px;
                                white-space:normal; }} }}
  small {{ color:var(--svag); white-space:nowrap; }} a {{ color:var(--accent); }}
  .varning {{ color:var(--varn); }}
  .svag {{ color:var(--svag); margin:4px 0 16px; }}
  .viz {{ --serie:#257de0; }}
  @media (prefers-color-scheme: dark) {{ .viz {{ --serie:#338ced; }} }}
  .hero {{ font-size:48px; font-weight:600; line-height:1.1; letter-spacing:-0.01em; }}
  .rad {{ position:relative; display:grid; grid-template-columns:minmax(120px, 220px) 1fr 72px;
          align-items:center; gap:12px; padding:5px 0; outline:none; }}
  .rad .namn {{ overflow:hidden; text-overflow:ellipsis; white-space:nowrap; }}
  .antal {{ display:none; color:var(--svag); }}
  .spar {{ position:relative; display:block; height:12px; }}
  .stapel {{ display:block; height:12px; min-width:2px; background:var(--serie);
             border-radius:0 4px 4px 0; }}
  .varde {{ text-align:right; font-variant-numeric:tabular-nums; color:var(--text); }}
  .tips {{ display:none; position:absolute; left:0; bottom:calc(100% + 6px); z-index:1; background:var(--kort);
           color:var(--text); border:1px solid var(--kant); border-radius:6px; padding:4px 8px;
           font-size:13px; white-space:nowrap; box-shadow:0 2px 8px rgba(0,0,0,.12); }}
  .rad:hover .tips, .rad:focus .tips {{ display:block; }}
  .rad:hover .stapel, .rad:focus .stapel {{ filter:brightness(1.12); }}
  @media (max-width:560px) {{
    .rad {{ grid-template-columns:1fr auto; row-gap:4px; padding:6px 0 12px; }}
    .spar {{ grid-column:1 / -1; grid-row:2; }}
    .tips, .rad:hover .tips, .rad:focus .tips {{ display:none; }}
    .antal {{ display:inline; }}
  }}
</style></head>
<body class="viz">
<header>
  <button type="button" class="tillbaka" onclick="tillbaka()" aria-label="Tillbaka">&#8592; Tillbaka</button>
  <h1>Podd-städare</h1>
</header>
{"".join(delar)}
<script>
function tillbaka() {{
  // Sidan visas i en iframe i Home Assistant: gå tillbaka i Home Assistants historik.
  const topp = window.top;
  if (topp !== window && topp.history.length > 1) topp.history.back();
  else topp.location.href = "/";
}}
// Stjärnan sparar i bakgrunden, så att sidan inte laddas om och hoppar upp.
// Utan JavaScript fungerar formuläret ändå, med omladdning.
document.addEventListener("submit", async (h) => {{
  const form = h.target;
  if (!form.classList.contains("stjarna")) return;
  h.preventDefault();
  const knapp = form.querySelector("button");
  knapp.disabled = true;
  try {{
    const svar = await fetch(form.action, {{ method: "POST", redirect: "manual",
      body: new URLSearchParams(new FormData(form)) }});
    if (svar.type !== "opaqueredirect" && !svar.ok) throw new Error(svar.status);
    const pa = !knapp.classList.contains("pa");
    knapp.classList.toggle("pa", pa);
    knapp.innerHTML = pa ? "&#9733;" : "&#9734;";
    knapp.setAttribute("aria-pressed", pa);
    const etikett = pa ? "Sluta spara" : "Spara: ligger kvar tills du tar bort stjärnan";
    knapp.title = etikett; knapp.setAttribute("aria-label", etikett);
    form.closest("li").querySelector(".sparad-text").textContent = pa ? "sparad · " : "";
  }} catch (fel) {{
    form.submit();            // något gick fel: gör det på det vanliga sättet
  }} finally {{
    knapp.disabled = false;
  }}
}});
function kopiera(knapp, text) {{
  navigator.clipboard.writeText(text).then(() => {{
    const f = knapp.textContent; knapp.textContent = "Kopierad"; setTimeout(() => knapp.textContent = f, 1500);
  }});
}}
</script>
</body></html>'''


class Hanterare(BaseHTTPRequestHandler):
    tillstand_fil = None
    tillatna = {SUPERVISOR_IP}

    def _tillaten(self):
        if self.client_address[0] in self.tillatna:
            return True
        self.send_error(403)
        return False

    def do_GET(self):
        if not self._tillaten():
            return
        if self.path.split("?")[0] not in ("/", ""):
            self.send_error(404)
            return
        data = sida(self.tillstand_fil).encode()
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(data)

    def do_POST(self):
        if not self._tillaten():
            return
        vag = self.path.split("?")[0]
        if vag == "/kontrollera":
            KOR_NU.set()
        elif vag == "/spara":
            langd = min(int(self.headers.get("Content-Length") or 0), 10000)
            falt = urllib.parse.parse_qs(self.rfile.read(langd).decode("utf-8", "replace"))
            pid, guid = falt.get("pid", [""])[0], falt.get("guid", [""])[0]
            if pid and guid and SPARADE_FIL:
                vaxla_sparad(pid, guid)
                KOR_NU.set()          # uppdatera flödet direkt
        # Tillbaka till sidan, relativt så att det fungerar bakom ingress.
        self.send_response(303)
        self.send_header("Location", "./")
        self.end_headers()

    def log_message(self, *args):
        pass


def starta(tillstand_fil, tillatna=None, sparade_fil=None):
    global SPARADE_FIL
    SPARADE_FIL = sparade_fil
    Hanterare.tillstand_fil = tillstand_fil
    if tillatna:
        Hanterare.tillatna = set(tillatna)
    server = ThreadingHTTPServer(("0.0.0.0", PORT), Hanterare)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server
