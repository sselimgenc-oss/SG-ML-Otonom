"""Takilabilir stratejiler (05 §13). Moduller burada kod icinde acikca import edilir; dinamik yukleme yoktur.
Sifirdan baslangic: kayitli strateji yoktur (yalniz `bos`); yeni stratejiler `registry.register` ile eklenir."""
from . import base, bos, registry  # noqa: F401
