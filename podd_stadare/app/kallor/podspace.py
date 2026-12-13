"""Podspace (Bonnier, bl.a. Di:s poddar).

Reklampauser mitt i avsnittet ramas in av ett tonljud (~2 s) i början och i
slutet. Reklam sist i avsnittet har bara ljudet i början och går till filens
slut.
"""
from .markor import Markorkalla


class Podspace(Markorkalla):
    namn = "podspace"
    domaner = ("pod.space",)
    mallfil = "podspace_markor.wav"
    slutreklam_max = 3 * 60.0
