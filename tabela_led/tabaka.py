"""Tabakaya dizme (nesting) ve sac yanak hesabı.

Tabaka dizimi: harf ve logolar, aralarında kesim payı kalacak şekilde dikdörtgen
tabakalara yerleştirilir. Parçalar 90°'lik açılarla ve kendi uzun eksenine göre
döndürülebilir; küçük parçalar büyüklerin boşluklarına (O'nun içi gibi) girebilir.
Yerleşim ızgara üzerinde yapılır: her parça hücrelere çevrilir, boş yerler FFT ile
korelasyon hesaplanarak bulunur; parça tabakanın boyu boyunca en sola, sonra en
alta yaslanır. Tabakadan uzun parçalar (uzun çubuk gibi) eşit parçalara bölünür ve
eklemeli kesilir.

Yanak: her parçanın dış ve iç kontur uzunluğu. Yanak şeritleri tabakanın uzun
kenarı boyunca kesilir; bir kontur bir şeritten uzunsa ek yeri olur.
"""
from __future__ import annotations

import math

import numpy as np
import shapely
from shapely import affinity
from shapely.geometry import Polygon, box

MALZEMELER = ("paslanmaz", "dekota", "plexi", "aluminyum")


# ---------------------------------------------------------------- ebatlar
def ebat_adi(ebat) -> str:
    """(1500, 3000) mm -> '150×300 cm'"""
    w, h = ebat
    return "%s×%s cm" % (_cm(w), _cm(h))


def _cm(mm):
    v = mm / 10.0
    return ("%g" % round(v, 1)).replace(".", ",")


def malzeme_ebatlari(ayarlar: dict, malzeme: str) -> list:
    """Bir malzemenin standart ve özel ebatları [(w, h, ozel_mi), ...] (mm)."""
    t = ayarlar["tabakalar"][malzeme]
    sonuc = [(float(w), float(h), False) for w, h in t["ebatlar"]]
    sonuc += [(float(w), float(h), True) for w, h in t.get("ozel", [])]
    return sonuc


# ---------------------------------------------------------------- ızgara
def _cozunurluk(w, h):
    return float(min(8.0, max(3.0, math.sqrt(w * h) / 400.0)))


def _maske(poly, r, pay):
    """Parçanın (kesim payının yarısı kadar şişirilmiş) ızgara maskesi.

    Hücre merkezinin şişirilmiş parçaya uzaklığı yarım köşegenden azsa hücre dolu
    sayılır; böylece maskeleri çakışmayan iki parça arasında en az kesim payı kalır.
    Dönüş: (maske[satır, sütun], köken_x, köken_y)
    """
    g = poly.buffer(pay + r * 0.7072, quad_segs=4)
    minx, miny, maxx, maxy = g.bounds
    nx = max(1, int(math.ceil((maxx - minx) / r)))
    ny = max(1, int(math.ceil((maxy - miny) / r)))
    xs = minx + (np.arange(nx) + 0.5) * r
    ys = miny + (np.arange(ny) + 0.5) * r
    X, Y = np.meshgrid(xs, ys)
    shapely.prepare(g)
    m = shapely.contains_xy(g, X, Y)
    return m, minx, miny


def _yonler(poly):
    """Denenecek dönüş açıları: 0/90/180/270 ve parçanın kendi uzun eksenine göre."""
    acilar = [0.0, 90.0, 180.0, 270.0]
    try:
        mrr = poly.minimum_rotated_rectangle
        x, y = mrr.exterior.coords.xy
        kenarlar = [(x[i + 1] - x[i], y[i + 1] - y[i]) for i in range(2)]
        dx, dy = max(kenarlar, key=lambda k: math.hypot(*k))
        teta = -math.degrees(math.atan2(dy, dx))
        for k in range(4):
            a = (teta + 90.0 * k) % 360.0
            if all(abs((a - b + 180.0) % 360.0 - 180.0) > 2.0 for b in acilar):
                acilar.append(a)
    except Exception:  # pragma: no cover
        pass
    return acilar


def _uzun_parcayi_bol(poly, uzun_max, kisa_max):
    """Tabakaya sığmayan uzun parçayı (çubuk, uzun logo) uzun ekseni boyunca böler.

    Dönüş: parça listesi (bölünmediyse tek eleman) ya da sığmıyorsa None.
    """
    mrr = poly.minimum_rotated_rectangle
    x, y = mrr.exterior.coords.xy
    kenarlar = [(x[i + 1] - x[i], y[i + 1] - y[i]) for i in range(2)]
    uzun = max(kenarlar, key=lambda k: math.hypot(*k))
    l = math.hypot(*uzun)
    s = min(math.hypot(*k) for k in kenarlar)
    if l <= uzun_max and s <= kisa_max:
        return [poly]
    if s > kisa_max:
        return None
    aci = math.degrees(math.atan2(uzun[1], uzun[0]))
    duz = affinity.rotate(poly, -aci, origin=(0, 0))
    minx, miny, maxx, maxy = duz.bounds
    k = int(math.ceil((maxx - minx) / (uzun_max * 0.98)))
    adim = (maxx - minx) / k
    parcalar = []
    for i in range(k):
        kesit = duz.intersection(box(minx + i * adim, miny - 1, minx + (i + 1) * adim, maxy + 1))
        for g in getattr(kesit, "geoms", [kesit]):
            if g.geom_type == "Polygon" and g.area > 1.0:
                parcalar.append(affinity.rotate(g, aci, origin=(0, 0)))
    return parcalar


class TabakaSonucu:
    def __init__(self, ebat, tabakalar, sigmayan, bolunen, parca_alani):
        self.ebat = ebat                  # (w, h) mm; w uzun kenar
        self.tabakalar = tabakalar        # [[(parca_no, Polygon), ...], ...] tabaka koordinatında
        self.sigmayan = sigmayan          # tabakaya hiç sığmayan parça numaraları
        self.bolunen = bolunen            # {parca_no: kaç parçaya bölündü}
        self.parca_alani = parca_alani    # mm²

    @property
    def adet(self):
        return len(self.tabakalar)

    @property
    def fire_orani(self):
        if not self.tabakalar:
            return 0.0
        return 1.0 - self.parca_alani / (self.adet * self.ebat[0] * self.ebat[1])

    @property
    def son_tabaka_boy(self):
        """Son tabakada kullanılan boy (mm, tabakanın uzun kenarı yönünde)."""
        if not self.tabakalar:
            return 0.0
        return max(p.bounds[2] for _n, p in self.tabakalar[-1])


def _uzun_kenar(g):
    minx, miny, maxx, maxy = g.bounds
    return max(maxx - minx, maxy - miny)


def _kutu_alan(g):
    minx, miny, maxx, maxy = g.bounds
    return (maxx - minx) * (maxy - miny)


SIRALAMALAR = (lambda g: -g.area, lambda g: -_uzun_kenar(g), lambda g: -_kutu_alan(g))


def tabakaya_diz(parcalar: list, ebat, kesim_payi_mm=6.0, kenar_payi_mm=10.0) -> TabakaSonucu:
    """Parçaları verilen ebattaki tabakalara dizer.

    Birkaç yerleştirme sırası denenir (alan, en uzun kenar, kutu alanı); en az
    tabaka kullanan, eşitlikte son tabakada en kısa boyu kullanan seçilir.
    """
    en_iyi = None
    for sira in SIRALAMALAR:
        s = _diz(parcalar, ebat, kesim_payi_mm, kenar_payi_mm, sira)
        anahtar = (len(s.sigmayan), s.adet, s.son_tabaka_boy)
        if en_iyi is None or anahtar < en_iyi[0]:
            en_iyi = (anahtar, s)
    return en_iyi[1]


def _diz(parcalar, ebat, kesim_payi_mm, kenar_payi_mm, sira_anahtari) -> TabakaSonucu:
    W, H = max(ebat), min(ebat)
    r = _cozunurluk(W, H)
    pay = kesim_payi_mm / 2.0
    e = kenar_payi_mm
    gx = int((W - 2 * e) // r)
    gy = int((H - 2 * e) // r)
    if gx <= 0 or gy <= 0:
        return TabakaSonucu((W, H), [], list(range(len(parcalar))), {}, 0.0)

    # Dizilecek parçalar (tabakadan uzun olanlar bölünür)
    isler, sigmayan, bolunen = [], [], {}
    for i, p in enumerate(parcalar):
        bol = _uzun_parcayi_bol(p, W - 2 * e - kesim_payi_mm, H - 2 * e - kesim_payi_mm)
        if bol is None:
            sigmayan.append(i)
            continue
        if len(bol) > 1:
            bolunen[i] = len(bol)
        isler.extend((i, g) for g in bol)
    isler.sort(key=lambda t: sira_anahtari(t[1]))

    tabakalar, doluluk, fft_cache = [], [], []
    boyut = (gy, gx)

    def secenekler(poly):
        sonuc = []
        for aci in _yonler(poly):
            g = affinity.rotate(poly, aci, origin="centroid") if aci else poly
            m, ox, oy = _maske(g, r, pay)
            if m.shape[0] > gy or m.shape[1] > gx:
                continue
            dolgu = np.zeros(boyut)
            dolgu[:m.shape[0], :m.shape[1]] = m
            sonuc.append((g, m, ox, oy, np.conj(np.fft.rfft2(dolgu))))
        return sonuc

    def en_iyi_yer(t, secs):
        if fft_cache[t] is None:
            fft_cache[t] = np.fft.rfft2(doluluk[t])
        en_iyi = None
        for k, (_g, m, _ox, _oy, mf) in enumerate(secs):
            kor = np.fft.irfft2(fft_cache[t] * mf, s=boyut)
            h_, w_ = m.shape
            gecerli = kor[:gy - h_ + 1, :gx - w_ + 1] < 0.5
            if not gecerli.any():
                continue
            # Tabakanın boyu boyunca en sola, sonra en alta yaslan.
            sutun_bos = gecerli.any(axis=0)
            j = int(np.argmax(sutun_bos))
            i = int(np.argmax(gecerli[:, j]))
            anahtar = (j + w_, i)
            if en_iyi is None or anahtar < en_iyi[0]:
                en_iyi = (anahtar, k, i, j)
        return en_iyi

    for parca_no, poly in isler:
        secs = secenekler(poly)
        if not secs:
            sigmayan.append(parca_no)
            continue
        yer = None
        for t in range(len(tabakalar)):
            yer = en_iyi_yer(t, secs)
            if yer is not None:
                break
        if yer is None:
            tabakalar.append([])
            doluluk.append(np.zeros(boyut))
            fft_cache.append(None)
            t = len(tabakalar) - 1
            yer = en_iyi_yer(t, secs)
            if yer is None:  # pragma: no cover - boş tabakaya sığan seçenek vardı
                tabakalar.pop(); doluluk.pop(); fft_cache.pop()
                sigmayan.append(parca_no)
                continue
        _a, k, i, j = yer
        g, m, ox, oy, _mf = secs[k]
        doluluk[t][i:i + m.shape[0], j:j + m.shape[1]] += m
        fft_cache[t] = None
        tasinmis = affinity.translate(g, e + j * r - ox, e + i * r - oy)
        tabakalar[t].append((parca_no, tasinmis))

    alan = sum(p.area for _n, p in isler)
    return TabakaSonucu((W, H), tabakalar, sorted(set(sigmayan)), bolunen, alan)


def ebatlari_karsilastir(parcalar, ebatlar, kesim_payi_mm, kenar_payi_mm, onbellek=None, ilerleme=None):
    """Her ebat için dizim yapar. onbellek: {(w,h,kesim,kenar): TabakaSonucu}"""
    sonuc = []
    for n, (w, h, *_x) in enumerate(ebatlar):
        anahtar = (max(w, h), min(w, h), float(kesim_payi_mm), float(kenar_payi_mm))
        if onbellek is not None and anahtar in onbellek:
            s = onbellek[anahtar]
        else:
            s = tabakaya_diz(parcalar, (w, h), kesim_payi_mm, kenar_payi_mm)
            if onbellek is not None:
                onbellek[anahtar] = s
        sonuc.append(s)
        if ilerleme:
            ilerleme(n + 1, len(ebatlar))
    return sonuc


def en_ekonomik(sonuclar) -> int:
    """En az toplam tabaka alanı kullanan ebatın sırası (eşitlikte az fire)."""
    adaylar = [(s.adet * s.ebat[0] * s.ebat[1], s.fire_orani, k)
               for k, s in enumerate(sonuclar) if s.adet and not s.sigmayan]
    if not adaylar:
        adaylar = [(s.adet * s.ebat[0] * s.ebat[1], s.fire_orani, k) for k, s in enumerate(sonuclar)]
    return min(adaylar)[2] if adaylar else 0


# ---------------------------------------------------------------- yanak
def yanak_hesapla(parcalar: list, serit_genisligi_mm: float, ebat, fire_orani=0.05) -> dict:
    """Sac yanak uzunluğu, şerit ve tabaka ihtiyacı.

    Her kontur (dış çevre ve her iç boşluk) ayrı bir yanaktır. Şeritler tabakanın
    uzun kenarı boyunca kesilir; şeritten uzun kontur eklenir. Artan şerit parçaları
    başka konturlarda kullanılır (en büyükten küçüğe yerleştirme).
    """
    W, H = max(ebat), min(ebat)
    serit_boy = W
    tabakadan_serit = int(H // serit_genisligi_mm) if serit_genisligi_mm > 0 else 0
    satirlar, parcalar_boy = [], []
    for i, p in enumerate(parcalar):
        dis = p.exterior.length
        ic = sum(h.length for h in p.interiors)
        satirlar.append({"parca": i, "dis_mm": dis, "ic_mm": ic, "toplam_mm": dis + ic})
        parcalar_boy.append(dis * (1 + fire_orani))
        parcalar_boy.extend(h.length * (1 + fire_orani) for h in p.interiors)

    tam_serit, ek_yeri, artiklar = 0, 0, []
    for l in parcalar_boy:
        tam = int(l // serit_boy)
        kalan = l - tam * serit_boy
        tam_serit += tam
        ek_yeri += max(tam + (1 if kalan > 1e-6 else 0) - 1, 0)   # kontur kaç parçadan oluşuyor
        if kalan > 1e-6:
            artiklar.append(kalan)
    # Kalan boyları şeritlere yerleştir (ilk uyan, büyükten küçüğe)
    bos = []
    for l in sorted(artiklar, reverse=True):
        for k in range(len(bos)):
            if bos[k] >= l:
                bos[k] -= l
                break
        else:
            bos.append(serit_boy - l)
    serit = tam_serit + len(bos)
    toplam = sum(s["toplam_mm"] for s in satirlar)
    return {
        "satirlar": satirlar,
        "toplam_mm": toplam,
        "fireli_mm": toplam * (1 + fire_orani),
        "serit_genisligi_mm": serit_genisligi_mm,
        "serit_boy_mm": serit_boy,
        "serit_sayisi": serit,
        "ek_yeri": ek_yeri,
        "tabakadan_serit": tabakadan_serit,
        "tabaka": int(math.ceil(serit / tabakadan_serit)) if tabakadan_serit else 0,
        "alan_m2": toplam * serit_genisligi_mm / 1e6,
        "ebat": (W, H),
    }


# ---------------------------------------------------------------- rapor metinleri
def _v(metin):
    return metin.replace(".", ",")


def tabaka_metni(bolumler) -> str:
    """bolumler: [(bölüm adı, malzeme adı, TabakaSonucu)] -> WhatsApp metni"""
    satirlar = ["*Tabaka*"]
    for ad, malzeme, s in bolumler:
        W, H = s.ebat
        satirlar.append(_v("- %s (%s): %d tabaka %s  ·  fire %%%.0f  ·  son tabakada %.2f m"
                           % (ad, malzeme, s.adet, ebat_adi((H, W)), s.fire_orani * 100, s.son_tabaka_boy / 1000)))
        if s.bolunen:
            satirlar.append("  %d parça tabakadan uzun, eklemeli kesilecek" % len(s.bolunen))
        if s.sigmayan:
            satirlar.append("  %d parça bu tabakaya sığmıyor" % len(s.sigmayan))
    if bolumler:
        satirlar.append(_v("Parçaların alanı: %.2f m²" % (bolumler[0][2].parca_alani / 1e6)))
    return "\n".join(satirlar)


def yanak_metni(y: dict, malzeme: str) -> str:
    W, H = y["ebat"]
    return "\n".join([
        "*Sac yanak (%s)*" % malzeme,
        _v("- Toplam yanak: %.2f m (fire dahil %.2f m)" % (y["toplam_mm"] / 1000, y["fireli_mm"] / 1000)),
        _v("- Şerit: %d adet %g × %.0f cm  ·  ek yeri: %d" % (y["serit_sayisi"], y["serit_genisligi_mm"] / 10,
                                                            y["serit_boy_mm"] / 10, y["ek_yeri"])),
        _v("- Tabaka: %d adet %s (%d şerit/tabaka)" % (y["tabaka"], ebat_adi((H, W)), y["tabakadan_serit"])),
    ])
