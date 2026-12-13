"""Podspace (Bonnier, bl.a. Dagens industris och Expressens poddar).

Reklampauser mitt i avsnittet ramas in av ett tonljud (~2 s) i början och i
slutet. Reklam sist i avsnittet har bara ljudet i början och går till filens
slut (hanteras av Markorkalla).
"""
from .markor import Markorkalla


class Podspace(Markorkalla):
    namn = "podspace"
    domaner = ("pod.space",)
    mallfil = "podspace_markor.wav"
