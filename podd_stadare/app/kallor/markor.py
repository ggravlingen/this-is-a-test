"""Gemensam grund för plattformar som ramar in reklam med ett markörljud."""
import os
from urllib.parse import urlparse

from jingel import hitta, normera_par
from ljud import avkoda, ljudbild, tid, SR

MALLAR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "mallar")


class Markorkalla:
    """Reklam som börjar och slutar med samma korta ljud.

    Markörerna paras ihop två och två (in, ut) och allt däremellan räknas som
    reklam, markörerna inräknade. Om `slutreklam_max` > 0 och det blir en
    ensam markör över nära filens slut, räknas allt därifrån till slutet som
    reklam (en "post-roll" som saknar utljud).
    """
    namn = "markor"
    domaner: tuple[str, ...] = ()
    mallfil = ""
    min_paus = 5.0
    max_paus = 8 * 60.0
    slutreklam_max = 0.0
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

    def hitta_reklam(self, fil):
        from . import Resultat
        markorer, langd = self.hitta_markorer(fil)
        r = Resultat()
        m = list(markorer)

        slutreklam = None
        if (len(m) % 2 == 1 and self.slutreklam_max
                and langd - m[-1][0] <= self.slutreklam_max):
            slutreklam = (m.pop()[0], langd)

        i = 0
        while i < len(m):
            a0 = m[i][0]
            if i + 1 < len(m):
                b1 = m[i + 1][1]
                if self.min_paus <= b1 - a0 <= self.max_paus:
                    r.pauser.append((a0, b1))
                    i += 2
                    continue
            r.varningar.append(f"Reklamljud vid {tid(a0)} saknar partner – den delen rördes inte.")
            i += 1
        if slutreklam:
            r.pauser.append(slutreklam)
        return r
