"""Add-on:ens egen sida, som Home Assistant visar via ingress.

Servern lyssnar bara på ingress-porten och svarar bara Home Assistants
Supervisor, som sköter inloggningen. Inga portar öppnas mot nätverket.
"""
import html
import json
import os
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from ljud import tid

PORT = 8099
SUPERVISOR_IP = "172.30.32.2"

# Delas med huvudloopen. Ersätts som helhet (aldrig ändras på plats), så att
# sidan alltid ser en hel och konsekvent ögonblicksbild.
STATUS = {"just_nu": None, "senast": None, "nasta": None, "fel": {},
          "poddar": [], "inst": {}, "opml": None, "adresser": {}}
KOR_NU = threading.Event()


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


def sida(tillstand_fil):
    s = STATUS
    try:
        with open(tillstand_fil) as f:
            t = json.load(f)
    except (OSError, ValueError):
        t = {"poddar": {}}
    e = html.escape
    inst = s["inst"]
    delar = []

    if not inst.get("extern_url"):
        delar.append('<p class="varning">Ingen extern adress är inställd. Fyll i '
                     '<code>extern_url</code> under Konfiguration, annars kan Overcast '
                     'inte hämta flödena.</p>')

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

    kort = []
    for p in s["poddar"]:
        pt = t["poddar"].get(p["id"], {})
        titel = pt.get("titel") or p["namn"]
        avsnitt = sorted(pt.get("avsnitt", {}).values(), key=lambda a: a.get("datum", 0), reverse=True)
        fel = s["fel"].get(p["id"])
        rader = "".join(
            f'<li><span>{e(a["titel"])}</span><small>{e(_detaljer(a))}</small></li>'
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
  li {{ display:flex; justify-content:space-between; gap:12px; padding:6px 0;
        border-top:1px solid var(--kant); }}
  small {{ color:var(--svag); white-space:nowrap; }} a {{ color:var(--accent); }}
  .varning {{ color:var(--varn); }}
</style></head>
<body>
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
        if self.path.split("?")[0] == "/kontrollera":
            KOR_NU.set()
        # Tillbaka till sidan, relativt så att det fungerar bakom ingress.
        self.send_response(303)
        self.send_header("Location", "./")
        self.end_headers()

    def log_message(self, *args):
        pass


def starta(tillstand_fil, tillatna=None):
    Hanterare.tillstand_fil = tillstand_fil
    if tillatna:
        Hanterare.tillatna = set(tillatna)
    server = ThreadingHTTPServer(("0.0.0.0", PORT), Hanterare)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server
