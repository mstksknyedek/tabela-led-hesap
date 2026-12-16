"""LED modüllerini harf yüzeylerine yerleştirir.

Kurallar:
- Önce büyük modül. Büyük LED sığan harf yalnızca büyük LED ile döşenir; küçük
  modül yalnızca büyüğün hiç sığmadığı parçalara (İ'nin noktası, çok dar yüzey)
  konur (ayarlardan değiştirilebilir).
- Harfin her noktasında yerel kalınlık ölçülür. Kalınlığa göre yan yana kaç sıra
  modül gideceği hesaplanır (sıra aralığı) ve sıralar harfin içine eşit dağıtılır.
  Modüller sıra boyunca "LED aralığı" ile dizilir, harf kenarına paralel yatar.
- Sıraların arasında ya da uçlarda karanlık kalan yer varsa aynı modül yan yana /
  çapraz eklenerek doldurulur.
"""
from __future__ import annotations

import math

import numpy as np
import shapely
from shapely.geometry import Polygon

ACILAR = list(range(0, 180, 15))


class Modul:
    __slots__ = ("kod", "parca", "x", "y", "aci", "uzunluk", "genislik")

    def __init__(self, kod, parca, x, y, aci, uzunluk, genislik):
        self.kod, self.parca, self.x, self.y = kod, parca, x, y
        self.aci, self.uzunluk, self.genislik = aci, uzunluk, genislik

    def kose_noktalari(self):
        return _dikdortgen_koseleri(np.array([self.x]), np.array([self.y]),
                                    np.array([self.aci]), self.uzunluk, self.genislik)[0]


def _dikdortgen_koseleri(xs, ys, acilar_derece, L, W):
    a = np.radians(np.broadcast_to(acilar_derece, np.shape(xs)).astype(float))
    c, s = np.cos(a), np.sin(a)
    ux, uy = c * L / 2, s * L / 2
    vx, vy = -s * W / 2, c * W / 2
    koseler = np.empty((len(xs), 4, 2))
    for i, (kx, ky) in enumerate(((1, 1), (1, -1), (-1, -1), (-1, 1))):
        koseler[:, i, 0] = xs + kx * ux + ky * vx
        koseler[:, i, 1] = ys + kx * uy + ky * vy
    return koseler


def _mm(modul, anahtar_mm, anahtar_kat, derinlik, varsayilan_kat):
    deger = modul.get(anahtar_mm)
    if deger:
        return float(deger)
    return derinlik * float(modul.get(anahtar_kat, varsayilan_kat))


def modul_araligi(modul: dict, kasa_derinligi_mm: float) -> float:
    """Aynı sırada iki modül merkezi arası mesafe (sıra boyunca)."""
    aralik = _mm(modul, "aralik_mm", "aralik_kat", kasa_derinligi_mm, 1.25)
    alt = modul["uzunluk_mm"] + 2.0                       # üst üste binmesin
    ust = modul["uzunluk_mm"] + modul["kablo_mm"]          # fabrika kablosu yetsin
    return max(alt, min(aralik, ust))


def sira_araligi(modul: dict, kasa_derinligi_mm: float) -> float:
    """Yan yana iki sıra arası en az mesafe."""
    return max(modul["genislik_mm"] + 2.0,
               _mm(modul, "sira_aralik_mm", "sira_kat", kasa_derinligi_mm, 0.875))


def isik_yaricapi(modul: dict, kasa_derinligi_mm: float) -> float:
    """Modül gövdesinden itibaren ışığın harfi yeterince aydınlattığı mesafe."""
    return float(modul.get("isik_kat", 0.6)) * sira_araligi(modul, kasa_derinligi_mm)


def _merkezli_izgara(a, b, adim):
    orta = (a + b) / 2.0
    n = int((b - a) / 2.0 / adim) + 1
    k = orta + adim * np.arange(-n, n + 1)
    return k[(k > a) & (k < b)]


def _adaylar(ic, modul, adim, aydinlik, engel):
    """Modülün sığdığı merkez noktaları; her biri için açı, duvara uzaklık ve yerel kalınlık.

    aydinlik: merkezi buraya düşen aday elenir (başka modül zaten aydınlatıyor).
    engel: modül gövdesi buna değemez (mevcut modül gövdeleri).
    """
    L, W = modul["uzunluk_mm"], modul["genislik_mm"]
    minx, miny, maxx, maxy = ic.bounds
    gx, gy = np.meshgrid(_merkezli_izgara(minx, maxx, adim), _merkezli_izgara(miny, maxy, adim))
    gx, gy = gx.ravel(), gy.ravel()
    if len(gx) == 0:
        return None
    sec = shapely.contains_xy(ic, gx, gy)
    if aydinlik is not None and not aydinlik.is_empty:
        sec &= ~shapely.contains_xy(aydinlik, gx, gy)
    gx, gy = gx[sec], gy[sec]
    if len(gx) == 0:
        return None

    sinir = ic.boundary
    shapely.prepare(ic)
    shapely.prepare(sinir)
    noktalar = shapely.points(gx, gy)

    # En yakın duvar ve yerel kalınlık: noktadan, en yakın duvarın tersi yönüne
    # ışın atılır; karşı duvara kadar olan mesafe + yakın duvara mesafe = kalınlık.
    kisa = shapely.get_coordinates(shapely.shortest_line(noktalar, sinir)).reshape(-1, 2, 2)
    qx, qy = kisa[:, 1, 0], kisa[:, 1, 1]
    d = np.hypot(gx - qx, gy - qy)
    ux, uy = (gx - qx) / np.maximum(d, 1e-9), (gy - qy) / np.maximum(d, 1e-9)
    uzun = 2.0 * max(maxx - minx, maxy - miny) + 10.0
    isinlar = shapely.linestrings(np.stack([np.stack([gx, gy], 1),
                                            np.stack([gx + ux * uzun, gy + uy * uzun], 1)], 1))
    t = shapely.distance(noktalar, shapely.intersection(isinlar, sinir))
    t = np.where(np.isfinite(t), t, d)
    kalinlik = d + t

    # Açı: önce duvara paralel; sığmazsa duvardan en uzak kalan açı.
    teget = (np.degrees(np.arctan2(uy, ux)) + 90.0) % 180.0
    en_iyi_aci = np.full(len(gx), np.nan)
    en_iyi_bosluk = np.full(len(gx), -1.0)

    def dene(acilar):
        dik = shapely.polygons(_dikdortgen_koseleri(gx, gy, acilar, L, W))
        olur = shapely.contains(ic, dik)
        if engel is not None and not engel.is_empty:
            olur &= ~shapely.intersects(engel, dik)
        return dik, olur

    _dik, paralel_olur = dene(teget)
    en_iyi_aci[paralel_olur] = teget[paralel_olur]
    kalan = ~paralel_olur
    if kalan.any():
        for aci in ACILAR:
            dik, olur = dene(np.full(len(gx), float(aci)))
            olur &= kalan
            if not olur.any():
                continue
            bosluk = np.full(len(gx), -1.0)
            bosluk[olur] = shapely.distance(dik[olur], sinir)
            iyi = bosluk > en_iyi_bosluk + 1e-6
            en_iyi_bosluk[iyi] = bosluk[iyi]
            en_iyi_aci[iyi] = aci
    gecerli = ~np.isnan(en_iyi_aci)
    if not gecerli.any():
        return None
    return gx[gecerli], gy[gecerli], en_iyi_aci[gecerli], d[gecerli], kalinlik[gecerli]


def _sira_hedef_sapmasi(d, kalinlik, W, sira):
    """Noktanın, kalınlığa göre olması gereken en yakın sıra çizgisinden uzaklığı."""
    kullanilir = np.maximum(kalinlik - W, 0.0)              # en dış iki sıra merkezi arası
    n = 1 + np.floor(kullanilir / sira + 1e-6)
    adim = np.where(n > 1, kullanilir / np.maximum(n - 1, 1), 0.0)
    # Duvardan uzaklığa göre en yakın sıra: W/2 + k*adim (k = 0..n-1), tek sırada orta
    k = np.where(adim > 0, np.round((d - W / 2) / np.maximum(adim, 1e-9)), 0)
    k = np.clip(k, 0, n - 1)
    hedef = np.where(n > 1, W / 2 + k * adim, kalinlik / 2)
    return np.abs(d - hedef)


def _sec(gx, gy, acilar, sapma, merkezeuz, aralik, sira):
    """Sıra çizgilerine en yakın adaylardan başlayarak modül seçer.

    İki modül, birinin ekseni boyunca "aralik", ona dik "0,7 x sira" yarıçaplı
    elipsin içinde kalıyorsa ikincisi seçilmez.
    """
    sirala = np.lexsort((merkezeuz, np.round(sapma, 0)))
    serbest = np.ones(len(gx), dtype=bool)
    yan = 0.7 * sira
    secilen = []
    for i in sirala:
        if not serbest[i]:
            continue
        secilen.append(i)
        a = math.radians(acilar[i])
        dx, dy = gx - gx[i], gy - gy[i]
        boy = dx * math.cos(a) + dy * math.sin(a)
        en = -dx * math.sin(a) + dy * math.cos(a)
        serbest &= (boy / aralik) ** 2 + (en / yan) ** 2 >= 1.0
    return [(float(gx[i]), float(gy[i]), float(acilar[i])) for i in secilen]


def _gecis(parca, parca_no, modul, kenar_mm, yerlesen, kod_tanim, derinlik_mm, dolgu):
    """Bir modül tipini parçaya bir kez döşer; mevcut modüllerin aydınlattığı yere koymaz."""
    ic = parca.buffer(-kenar_mm, join_style=2)
    if ic.is_empty:
        return []
    aralik = modul_araligi(modul, derinlik_mm)
    sira = sira_araligi(modul, derinlik_mm)
    adim = max(3.0, min(8.0, modul["genislik_mm"] / 2.5))
    aydinlik = engel = None
    if yerlesen:
        govdeler = shapely.polygons(np.array([m.kose_noktalari() for m in yerlesen]))
        engel = shapely.union_all(govdeler).buffer(3.0)
        yaricap = np.array([isik_yaricapi(kod_tanim[m.kod], derinlik_mm) for m in yerlesen])
        aydinlik = shapely.union_all(shapely.buffer(govdeler, yaricap))
    sonuc = _adaylar(ic, modul, adim, aydinlik, engel)
    if sonuc is None:
        return []
    gx, gy, acilar, d, kalinlik = sonuc
    if dolgu:
        # Karanlık kalan yerler: duvara en uzak noktalardan başla.
        sapma = -d
    else:
        sapma = _sira_hedef_sapmasi(d, kalinlik, modul["genislik_mm"], sira)
        # Sıra çizgisine yakın adaylarla çalış (ızgara adımının yarısı tolerans).
        yakin = sapma <= adim * 0.75
        gx, gy, acilar, sapma = gx[yakin], gy[yakin], acilar[yakin], sapma[yakin]
        if len(gx) == 0:
            return []
    c = ic.centroid
    merkezeuz = (gx - c.x) ** 2 + (gy - c.y) ** 2
    return [Modul(modul["kod"], parca_no, x, y, a, modul["uzunluk_mm"], modul["genislik_mm"])
            for x, y, a in _sec(gx, gy, acilar, sapma, merkezeuz, aralik, sira)]


def parcaya_yerlestir(parca: Polygon, parca_no: int, moduller: list, ayarlar: dict) -> list:
    """Bir harfe/parçaya modülleri öncelik sırasıyla yerleştirir."""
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
        ilk = not yerlesen
        yeni = _gecis(parca, parca_no, modul, kenar_mm, yerlesen, kod_tanim, derinlik_mm, dolgu=not ilk)
        yerlesen.extend(yeni)
        if yeni:
            yerlesen.extend(_gecis(parca, parca_no, modul, kenar_mm, yerlesen, kod_tanim,
                                   derinlik_mm, dolgu=True))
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
