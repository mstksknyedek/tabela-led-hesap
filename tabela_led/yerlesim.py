"""LED modüllerini harf yüzeylerine yerleştirir.

Kural: önce büyük modül. Büyük LED sığan harf yalnızca büyük LED ile döşenir
(gerekirse yan yana / çapraz). Küçük modül yalnızca büyüğün hiç sığmadığı
parçalara (İ'nin noktası, çok dar yüzey) konur.

Yöntem: harf, kenar payı kadar içeri daraltılır. Bu alana sık bir nokta ızgarası
atılır. Her noktada modül farklı açılarda denenir ve harfin içinde kalan, duvara en
uzak açı seçilir (modül harfin çizgisi boyunca yatar). Ardından harfin ortasından
başlayarak modüller "aralık" mesafesiyle seçilir.
"""
from __future__ import annotations

import math

import numpy as np
import shapely
from shapely.geometry import Polygon
from shapely.prepared import prep

ACILAR = list(range(0, 180, 15))


class Modul:
    __slots__ = ("kod", "parca", "x", "y", "aci", "uzunluk", "genislik")

    def __init__(self, kod, parca, x, y, aci, uzunluk, genislik):
        self.kod, self.parca, self.x, self.y = kod, parca, x, y
        self.aci, self.uzunluk, self.genislik = aci, uzunluk, genislik

    def kose_noktalari(self):
        return _dikdortgen_koseleri(np.array([self.x]), np.array([self.y]),
                                    self.aci, self.uzunluk, self.genislik)[0]


def _dikdortgen_koseleri(xs, ys, aci_derece, L, W):
    a = math.radians(aci_derece)
    ux, uy = math.cos(a) * L / 2, math.sin(a) * L / 2
    vx, vy = -math.sin(a) * W / 2, math.cos(a) * W / 2
    ofs = np.array([[ux + vx, uy + vy], [ux - vx, uy - vy],
                    [-ux - vx, -uy - vy], [-ux + vx, -uy + vy]])
    merkez = np.stack([xs, ys], axis=1)[:, None, :]
    return merkez + ofs[None, :, :]


def modul_araligi(modul: dict, kasa_derinligi_mm: float) -> float:
    """İki modül merkezi arası hedef mesafe (kasa derinliğine bağlı)."""
    aralik = kasa_derinligi_mm * float(modul.get("aralik_kat", 1.0))
    # Modüller üst üste binmesin; fabrika kablosu da yetsin.
    alt = math.hypot(modul["uzunluk_mm"], modul["genislik_mm"]) + 2.0
    ust = modul["uzunluk_mm"] + modul["kablo_mm"]
    return max(alt, min(aralik, ust))


def _merkezli_izgara(a, b, adim):
    orta = (a + b) / 2.0
    n = int((b - a) / 2.0 / adim) + 1
    k = orta + adim * np.arange(-n, n + 1)
    return k[(k > a) & (k < b)]


def isik_yaricapi(modul: dict, kasa_derinligi_mm: float) -> float:
    """Modül gövdesinden itibaren ışığın harfi yeterince aydınlattığı mesafe."""
    return float(modul.get("isik_kat", 0.7)) * modul_araligi(modul, kasa_derinligi_mm)


def _adaylar(ic, modul, adim, aydinlik, engel):
    """İç alanda modülün sığdığı merkez noktaları ve en iyi açıları.

    aydinlik: merkezi buraya düşen aday elenir (başka modül zaten aydınlatıyor).
    engel: modül gövdesi buna değemez (mevcut modül gövdeleri).
    """
    L, W = modul["uzunluk_mm"], modul["genislik_mm"]
    minx, miny, maxx, maxy = ic.bounds
    # Izgara iç alanın ortasından başlar; böylece şeridin tam ortası da aday olur.
    xs = _merkezli_izgara(minx, maxx, adim)
    ys = _merkezli_izgara(miny, maxy, adim)
    if len(xs) == 0 or len(ys) == 0:
        return None
    gx, gy = np.meshgrid(xs, ys)
    gx, gy = gx.ravel(), gy.ravel()
    icinde = shapely.contains_xy(ic, gx, gy)
    if aydinlik is not None and not aydinlik.is_empty:
        icinde &= ~shapely.contains_xy(aydinlik, gx, gy)
    gx, gy = gx[icinde], gy[icinde]
    if len(gx) == 0:
        return None

    sinir = ic.boundary
    shapely.prepare(ic)
    shapely.prepare(sinir)
    en_iyi_bosluk = np.full(len(gx), -1.0)
    en_iyi_aci = np.zeros(len(gx))
    for aci in ACILAR:
        koseler = _dikdortgen_koseleri(gx, gy, aci, L, W)
        dikdortgenler = shapely.polygons(koseler)
        sigar = shapely.contains(ic, dikdortgenler)
        if engel is not None and not engel.is_empty:
            sigar &= ~shapely.intersects(engel, dikdortgenler)
        if not sigar.any():
            continue
        bosluk = np.full(len(gx), -1.0)
        bosluk[sigar] = shapely.distance(dikdortgenler[sigar], sinir)
        daha_iyi = bosluk > en_iyi_bosluk + 1e-6
        en_iyi_bosluk[daha_iyi] = bosluk[daha_iyi]
        en_iyi_aci[daha_iyi] = aci
    gecerli = en_iyi_bosluk >= 0
    if not gecerli.any():
        return None
    gx, gy = gx[gecerli], gy[gecerli]
    derinlik = shapely.distance(shapely.points(gx, gy), sinir)
    return gx, gy, en_iyi_aci[gecerli], derinlik


def _sec(gx, gy, acilar, derinlik, aralik, merkez):
    """Ortadan başlayarak aralık mesafesine uyan modülleri seçer.

    Önce çizginin ortasındaki (duvara en uzak) noktalar, eşitlikte parçanın
    merkezine yakın olan seçilir; böylece modüller iki uca doğru eşit dağılır.
    """
    merkeze = (gx - merkez[0]) ** 2 + (gy - merkez[1]) ** 2
    sira = np.lexsort((merkeze, -np.round(derinlik, 0)))
    serbest = np.ones(len(gx), dtype=bool)
    secilen = []
    a2 = aralik * aralik
    for i in sira:
        if not serbest[i]:
            continue
        secilen.append(i)
        serbest &= (gx - gx[i]) ** 2 + (gy - gy[i]) ** 2 >= a2
    return [(float(gx[i]), float(gy[i]), float(acilar[i])) for i in secilen]


def _gecis(parca, parca_no, modul, kenar_mm, yerlesen, kod_tanim, derinlik_mm):
    """Bir modül tipini parçaya bir kez döşer; mevcut modüllerin aydınlattığı yere koymaz."""
    ic = parca.buffer(-kenar_mm, join_style=2)
    if ic.is_empty:
        return []
    aralik = modul_araligi(modul, derinlik_mm)
    adim = max(3.0, min(10.0, modul["genislik_mm"] / 2))
    # Mevcut modüllerin gövdesine değilmez; ışıklarının ulaştığı yere
    # (gövdeden "isik_kat x aralık" mesafe) yeni modül konmaz.
    aydinlik = engel = None
    if yerlesen:
        govdeler = shapely.polygons(np.array([m.kose_noktalari() for m in yerlesen]))
        engel = shapely.union_all(govdeler).buffer(3.0)
        yaricap = np.array([isik_yaricapi(kod_tanim[m.kod], derinlik_mm) for m in yerlesen])
        aydinlik = shapely.union_all(shapely.buffer(govdeler, yaricap))
    sonuc = _adaylar(ic, modul, adim, aydinlik, engel)
    if sonuc is None:
        return []
    gx, gy, acilar, derinlik = sonuc
    return [Modul(modul["kod"], parca_no, x, y, aci, modul["uzunluk_mm"], modul["genislik_mm"])
            for x, y, aci in _sec(gx, gy, acilar, derinlik, aralik, (ic.centroid.x, ic.centroid.y))]


def parcaya_yerlestir(parca: Polygon, parca_no: int, moduller: list, ayarlar: dict) -> list:
    """Bir harfe/parçaya modülleri öncelik sırasıyla yerleştirir.

    Varsayılan kural (karisik_harf = False): bir harfe büyük LED sığıyorsa o harf
    yalnızca büyük LED ile döşenir; karanlık kalan yerlere de büyük LED yan yana ya
    da çapraz eklenir. Küçük modül yalnızca büyüğün hiç sığmadığı parçaya (ör. İ'nin
    noktası, çok dar yüzey) konur.
    """
    kenar = float(ayarlar["kenar_payi_mm"])
    dar_kenar = min(kenar, float(ayarlar.get("dar_kenar_payi_mm", kenar)))
    derinlik_mm = float(ayarlar["kasa_derinligi_mm"])
    karisik = bool(ayarlar.get("karisik_harf", False))
    yerlesen = []
    kod_tanim = {m["kod"]: m for m in moduller}
    for sira_no, modul in enumerate(moduller):
        if yerlesen and not karisik:
            break
        # Büyük modül normal kenar payıyla; küçükler dar yerlere sığmak için
        # gerekirse "dar kenar payı"na kadar duvara yaklaşabilir.
        kenar_mm = kenar if sira_no == 0 else dar_kenar
        yeni = _gecis(parca, parca_no, modul, kenar_mm, yerlesen, kod_tanim, derinlik_mm)
        yerlesen.extend(yeni)
        if yeni:
            # Dolgu: aynı modülle, hâlâ karanlık kalan yerlere (yan yana / çapraz).
            yerlesen.extend(_gecis(parca, parca_no, modul, kenar_mm, yerlesen, kod_tanim, derinlik_mm))
    return yerlesen


def yerlestir(parcalar: list, ayarlar: dict, kodlar: list) -> list:
    """Tüm parçalara seçili modülleri (kodlar öncelik sırasında) yerleştirir."""
    moduller = [m for k in kodlar for m in ayarlar["moduller"] if m["kod"] == k]
    hepsi = []
    for i, p in enumerate(parcalar):
        hepsi.extend(parcaya_yerlestir(p, i, moduller, ayarlar))
    return hepsi


def karanlik_parcalar(parcalar: list, moduller: list) -> list:
    """Hiç LED sığmayan parçaların numaraları."""
    dolu = {m.parca for m in moduller}
    return [i for i in range(len(parcalar)) if i not in dolu]
