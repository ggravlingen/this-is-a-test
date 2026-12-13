"""Reklamkällor: ett protokoll per plattform som lägger in reklam.

Varje källa vet hur just dess reklam känns igen i en ljudfil. Nya plattformar
läggs till genom att skriva en klass som uppfyller `Reklamkalla` och lägga den
i `KALLOR`.
"""
from dataclasses import dataclass, field
from typing import Protocol, runtime_checkable



@dataclass
class Resultat:
    """Vad en källa hittade i en ljudfil. Tider i sekunder."""
    pauser: list[tuple[float, float]] = field(default_factory=list)
    varningar: list[str] = field(default_factory=list)


@runtime_checkable
class Reklamkalla(Protocol):
    namn: str          # används i poddar.yaml (kalla: ...) och i loggen

    def kanner_igen(self, ljud_url: str) -> bool:
        """Sant om avsnittets ljudadress kommer från den här plattformen."""
        ...

    def hitta_reklam(self, fil: str, forvantad: float | None = None) -> Resultat:
        """Hitta reklampauserna i en nedladdad ljudfil.

        `forvantad` är avsnittets längd utan reklam enligt flödet (sekunder),
        om den är känd. Källan får använda den för att välja tolkning.
        """
        ...


from .markor import Markorkalla  # noqa: E402
from .acast import Acast         # noqa: E402
from .podspace import Podspace   # noqa: E402


class Ingen:
    """Används när ingen känd plattform passar: avsnittet publiceras orört."""
    namn = "ingen"

    def kanner_igen(self, ljud_url):
        return False

    def hitta_reklam(self, fil, forvantad=None):
        return Resultat()


KALLOR: list[Reklamkalla] = [Acast(), Podspace()]
INGEN = Ingen()


def valj_kalla(ljud_url: str, namn: str | None = None) -> Reklamkalla:
    """Välj källa: angiven i poddar.yaml, annars utifrån ljudadressen."""
    if namn:
        for k in [*KALLOR, INGEN]:
            if k.namn == namn.lower():
                return k
        raise ValueError(f"Okänd källa '{namn}'. Välj bland: "
                         + ", ".join(k.namn for k in [*KALLOR, INGEN]))
    for k in KALLOR:
        if k.kanner_igen(ljud_url):
            return k
    return INGEN


__all__ = ["Reklamkalla", "Resultat", "Markorkalla", "KALLOR", "valj_kalla"]
