"""Acast: reklampauser inramade av två toner (~2 s) i början och i slutet."""
from .markor import Markorkalla


class Acast(Markorkalla):
    namn = "acast"
    domaner = ("acast.com",)
    mallfil = "acast_markor.wav"
