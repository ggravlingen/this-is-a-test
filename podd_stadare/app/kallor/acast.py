"""Acast: reklampauser inramade av två toner (~2 s) i början och i slutet.

Reklam först eller sist i avsnittet har bara ett av ljuden (hanteras av
Markorkalla).
"""
from .markor import Markorkalla


class Acast(Markorkalla):
    namn = "acast"
    domaner = ("acast.com",)
    mallfil = "acast_markor.wav"
