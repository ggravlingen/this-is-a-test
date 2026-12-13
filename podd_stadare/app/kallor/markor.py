"""Gemensam grund för plattformar som ramar in reklam med ett markörljud."""
import os
from urllib.parse import urlparse

from jingel import hitta, normera_par
from ljud import avkoda, ljudbild, tid, SR

MALLAR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "mallar")


class Markorkalla:
    """Reklam som ramas in av ett och samma korta ljud.

    Mitt i avsnittet har varje reklampaus ett markörljud i början och ett i
    slutet; de paras ihop två och två och allt däremellan räknas som reklam,
    markörerna inräknade. Reklam allra först i filen ("pre-roll") har bara
    ett markörljud i slutet, och reklam allra sist ("post-roll") bara ett i
    början. Går antalet inte jämnt upp prövas därför tolkningarna med och
    utan sådan reklam. Är avsnittets längd utan reklam känd (från flödet)
    vinner tolkningen som hamnar närmast den; annars den där flest markörer
    får en partner.
    """
    namn = "markor"
    domaner: tuple[str, ...] = ()
    mallfil = ""
    min_paus = 5.0
    max_paus = 5 * 60.0
    forreklam_max = 4 * 60.0    # en ensam första markör så här nära början = pre-roll
    slutreklam_max = 4 * 60.0   # en ensam sista markör så här nära slutet = post-roll
    troskel = 0.8

    def kanner_igen(self, ljud_url):
        vard = (urlparse(ljud_url).hostname or "").lower()
        return any(vard == d or vard.endswith("." + d) for d in self.domaner)

    def hitta_markorer(self, fil):
        """Returnerar (markörer, längd). Markör = (start, slut, likhet)."""
        ljud = avkoda(fil)
        langd = len(ljud) / SR
        X, M = normera_par(ljudbild(ljud), ljudbild(avkoda(os.path.join(MALLAR, self.mallfil))))
        del ljud
        return hitta(X, M, self.troskel), langd

    def _para(self, m):
        """Para ihop markörer i ordning. Returnerar (pauser, ensamma)."""
        pauser, ensamma, i = [], [], 0
        while i < len(m):
            if i + 1 < len(m) and self.min_paus <= m[i + 1][1] - m[i][0] <= self.max_paus:
                pauser.append((m[i][0], m[i + 1][1]))
                i += 2
            else:
                ensamma.append(m[i])
                i += 1
        return pauser, ensamma

    def tolka(self, markorer, langd, forvantad=None):
        from . import Resultat
        m = list(markorer)
        kan_fore = bool(m) and m[0][1] <= self.forreklam_max
        kan_efter = bool(m) and langd - m[-1][0] <= self.slutreklam_max
        basta = None
        for fore in (False, True):
            for efter in (False, True):
                if (fore and not kan_fore) or (efter and not kan_efter):
                    continue
                if fore and efter and len(m) < 2:
                    continue
                mitt = m[1 if fore else 0: len(m) - 1 if efter else len(m)]
                pauser, ensamma = self._para(mitt)
                if fore:
                    pauser.insert(0, (0.0, m[0][1]))
                if efter:
                    pauser.append((m[-1][0], langd))
                kvar = langd - sum(b - a for a, b in pauser)
                avvikelse = round(abs(kvar - forvantad) / 5) if forvantad else 0
                # närmast förväntad längd (i steg om 5 s), sedan färst ensamma
                # markörer, sedan färst antagna pre/post-rolls
                nyckel = (avvikelse, len(ensamma), fore + efter)
                if basta is None or nyckel < basta[0]:
                    basta = (nyckel, pauser, ensamma)
        r = Resultat()
        if basta:
            _, r.pauser, ensamma = basta
            r.varningar = [f"Reklamljud vid {tid(a)} saknar partner – den delen rördes inte."
                           for a, _, _ in ensamma]
        return r

    def hitta_reklam(self, fil, forvantad=None):
        markorer, langd = self.hitta_markorer(fil)
        return self.tolka(markorer, langd, forvantad)
