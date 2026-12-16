"""SVG dosyasındaki harf/şekil yüzeylerini milimetre cinsinden poligonlara çevirir.

Corel'den 1:1 ölçüde çıkarılmış, yazıları eğriye dönüştürülmüş SVG beklenir.
Her alt yolun (subpath) iç içe geçme derinliğine bakılır: çift derinlik dolu yüzey,
tek derinlik boşluktur (ör. "R" harfinin içindeki delik).
"""
from __future__ import annotations

import math

import numpy as np
import svgelements as se
from shapely.geometry import Polygon
from shapely.ops import unary_union

PX_MM = 25.4 / 96.0  # svgelements ölçüleri 96 dpi piksele çevirir
EGRI_ADIM_MM = 2.0   # eğriler bu aralıkla noktalanır


class TabelaCizimi:
    def __init__(self, parcalar, genislik_mm, yukseklik_mm, uyarilar):
        self.parcalar = parcalar          # list[Polygon], mm, y aşağı doğru
        self.genislik_mm = genislik_mm
        self.yukseklik_mm = yukseklik_mm
        self.uyarilar = uyarilar


def _segment_noktalari(seg) -> list:
    if isinstance(seg, se.Move):
        return [(seg.end.x, seg.end.y)]
    if isinstance(seg, (se.Line, se.Close)):
        return [(seg.end.x, seg.end.y)] if seg.end is not None else []
    uzunluk_mm = seg.length(error=1e-3) * PX_MM
    n = max(4, int(math.ceil(uzunluk_mm / EGRI_ADIM_MM)))
    t = np.linspace(0.0, 1.0, n + 1)[1:]
    pts = seg.npoint(t)
    return [(float(x), float(y)) for x, y in pts]


def _halkalar(sekil) -> list:
    """Bir SVG şeklini kapalı halkalara (mm noktaları) ayırır."""
    yol = se.Path(sekil)
    halkalar = []
    for alt in yol.as_subpaths():
        noktalar = []
        for seg in alt:
            noktalar.extend(_segment_noktalari(seg))
        if len(noktalar) >= 3:
            halkalar.append([(x * PX_MM, y * PX_MM) for x, y in noktalar])
    return halkalar


def _halkalardan_yuzey(halkalar):
    """Halkaları iç içe geçme derinliğine göre dolu/boş yüzeye çevirir."""
    poligonlar = []
    for h in halkalar:
        p = Polygon(h)
        if not p.is_valid:
            p = p.buffer(0)
        if p.area > 1e-6:
            poligonlar.append(p)
    if not poligonlar:
        return None
    sirali = sorted(poligonlar, key=lambda p: p.area, reverse=True)
    sonuc = None
    for i, p in enumerate(sirali):
        nokta = p.representative_point()
        derinlik = sum(1 for q in sirali[:i] if q.contains(nokta))
        if derinlik % 2 == 0:
            sonuc = p if sonuc is None else sonuc.union(p)
        elif sonuc is not None:
            sonuc = sonuc.difference(p)
    return sonuc


def svg_oku(yol: str) -> TabelaCizimi:
    svg = se.SVG.parse(yol, reify=True)
    uyarilar = []
    yuzeyler = []
    metin_var = False
    for el in svg.elements():
        if isinstance(el, se.Text):
            metin_var = True
            continue
        if not isinstance(el, se.Shape):
            continue
        if el.values.get("visibility") == "hidden":
            continue
        yuzey = _halkalardan_yuzey(_halkalar(el))
        if yuzey is not None and not yuzey.is_empty:
            yuzeyler.append(yuzey)
    if metin_var:
        uyarilar.append("SVG'de eğriye dönüştürülmemiş yazı var; bu yazılar hesaba katılmadı. "
                        "Corel'de yazıyı seçip Ctrl+Q ile eğriye çevirin.")
    if not yuzeyler:
        raise ValueError("SVG içinde dolu bir şekil bulunamadı.")

    hepsi = unary_union(yuzeyler)
    parcalar = list(hepsi.geoms) if hasattr(hepsi, "geoms") else [hepsi]
    parcalar = [p for p in parcalar if p.area >= 1.0]
    # Soldan sağa, yukarıdan aşağı sırala (rapor ve kablo sırası için).
    parcalar.sort(key=lambda p: (round(p.bounds[0] / 50.0), p.bounds[1]))

    minx, miny, maxx, maxy = hepsi.bounds
    return TabelaCizimi(parcalar, maxx - minx, maxy - miny, uyarilar)
