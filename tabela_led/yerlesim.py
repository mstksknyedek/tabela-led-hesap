"""LED modüllerini harf yüzeylerine eşit ışık verecek şekilde yerleştirir.

Kurallar:
- Önce büyük modül. Her harf tek tip modülle döşenir: büyük LED harfin yeterli
  kısmını (varsayılan %92) aydınlatıyorsa büyük; ince kollu / tırnaklı harfte ya
  da büyüğün sığmadığı parçada (İ'nin noktası) harf baştan küçük modülle döşenir
  ve hangisi daha iyi aydınlatıyorsa o seçilir (ayarlardan değiştirilebilir).
- Kaç modül gerektiği yüzey alanından bulunur: harfin her bölgesinde yerel kalınlık
  ölçülür, kalınlığa göre yan yana sıra sayısı (sıra aralığı) ve sıra boyunca
  modül aralığı (LED aralığı) bir "modül yoğunluğu" verir.
- Modüller yüzeye eşit yayılır (ağırlıklı Lloyd / merkezsel Voronoi dağılımı):
  her modül kendi payına düşen yüzeyin ortasına oturur. Böylece birleşim yerlerinde
  yığılma, uçlarda karanlık kalmaz; simetrik harfte dizilim de simetrik çıkar.
- Modül harf kenarına paralel yatar (kıvrımda, çaprazda döner); gövdesi kenar
  payının içinde kalır ve başka modüle değmez.
"""
from __future__ import annotations

import math

import numpy as np
import shapely
from shapely.geometry import Polygon

ACILAR = np.arange(0, 180, 15, dtype=float)
LLOYD_TUR = 150
LLOYD_ORTALAMA = 30
MODUL_BOSLUK_MM = 10.0  # iki modül gövdesi arası en az boşluk (kablo payı)
GENIS_ALAN_SIRA = 4.0   # kalınlığı bu kadar sıra aralığını aşan alan "geniş alan" sayılır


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


# ---------------------------------------------------------------- aralıklar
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
    """Yan yana iki sıra arası mesafe."""
    return max(modul["genislik_mm"] + 2.0,
               _mm(modul, "sira_aralik_mm", "sira_kat", kasa_derinligi_mm, 0.875))


def isik_yaricapi(modul: dict, kasa_derinligi_mm: float) -> float:
    """Modül gövdesinden itibaren ışığın harfi yeterince aydınlattığı mesafe."""
    return float(modul.get("isik_kat", 0.6)) * sira_araligi(modul, kasa_derinligi_mm)


# ---------------------------------------------------------------- geometri
def _izgara(geom, adim):
    minx, miny, maxx, maxy = geom.bounds

    def eksen(a, b):
        orta = (a + b) / 2.0
        n = int((b - a) / 2.0 / adim) + 1
        k = orta + adim * np.arange(-n, n + 1)
        return k[(k > a) & (k < b)]

    gx, gy = np.meshgrid(eksen(minx, maxx), eksen(miny, maxy))
    gx, gy = gx.ravel(), gy.ravel()
    if len(gx) == 0:
        return gx, gy
    icinde = shapely.contains_xy(geom, gx, gy)
    return gx[icinde], gy[icinde]


def _duvar_yonu(geom, gx, gy):
    """Her nokta için en yakın duvara uzaklık ve duvardan içeri doğru birim yön."""
    sinir = geom.boundary
    shapely.prepare(sinir)
    noktalar = shapely.points(gx, gy)
    kisa = shapely.get_coordinates(shapely.shortest_line(noktalar, sinir)).reshape(-1, 2, 2)
    qx, qy = kisa[:, 1, 0], kisa[:, 1, 1]
    d = np.hypot(gx - qx, gy - qy)
    ux, uy = (gx - qx) / np.maximum(d, 1e-9), (gy - qy) / np.maximum(d, 1e-9)
    return d, ux, uy


def _adaylar(ic, modul, adim, maske):
    """Modülün sığdığı merkez noktaları ve her nokta için tercih sırasına dizilmiş açılar.

    Tercih: önce harf kenarına paralel açı, sonra ona en yakın açılar.
    Dönüş: (x, y, acilar[n, k], olur[n, k]) ya da None.
    """
    L, W = modul["uzunluk_mm"], modul["genislik_mm"]
    gx, gy = _izgara(ic, adim)
    if maske is not None and len(gx):
        sec = shapely.contains_xy(maske, gx, gy)
        gx, gy = gx[sec], gy[sec]
    if len(gx) == 0:
        return None
    shapely.prepare(ic)
    _d, ux, uy = _duvar_yonu(ic, gx, gy)
    teget = (np.degrees(np.arctan2(uy, ux)) + 90.0) % 180.0
    # Açı seçenekleri: teğet + 15°'lik açılar, teğete yakınlık sırasıyla
    secenek = np.concatenate([teget[:, None], np.broadcast_to(ACILAR, (len(gx), len(ACILAR)))], 1)
    fark = np.abs((secenek - teget[:, None] + 90.0) % 180.0 - 90.0)
    fark[:, 0] = -1.0
    sira = np.argsort(fark, axis=1, kind="stable")
    secenek = np.take_along_axis(secenek, sira, 1)
    olur = np.zeros(secenek.shape, dtype=bool)
    for j in range(secenek.shape[1]):
        dik = shapely.polygons(_dikdortgen_koseleri(gx, gy, secenek[:, j], L, W))
        olur[:, j] = shapely.contains(ic, dik)
    sigar = olur.any(1)
    if not sigar.any():
        return None
    return gx[sigar], gy[sigar], secenek[sigar], olur[sigar]


TEK_BLOK_NOKTA = 3000   # bundan az örnek noktası olan parça tek parça hesaplanır
BLOK_MM = 250.0


def _bloklar(sx, sy, yaricap):
    """Büyük parçalarda komşuluk hesaplarını bölgelere ayırır.

    (sorgu_indisleri, aday_indisleri) çiftleri üretir: adaylar, sorgu bloğunun
    çevresindeki "yaricap" kadar genişletilmiş kutudaki noktalardır. Küçük parçada
    tek blok döner (sonuç birebir aynıdır).
    """
    hepsi = np.arange(len(sx))
    if len(sx) <= TEK_BLOK_NOKTA:
        yield hepsi, hepsi
        return
    bx = np.floor((sx - sx.min()) / BLOK_MM).astype(np.int64)
    by = np.floor((sy - sy.min()) / BLOK_MM).astype(np.int64)
    anahtar = bx * (int(by.max()) + 1) + by
    sira = np.argsort(anahtar, kind="stable")
    sinir = np.flatnonzero(np.diff(anahtar[sira])) + 1
    for q in np.split(sira, sinir):
        x0, x1 = sx[q].min() - yaricap, sx[q].max() + yaricap
        y0, y1 = sy[q].min() - yaricap, sy[q].max() + yaricap
        aday = hepsi[(sx >= x0) & (sx <= x1) & (sy >= y0) & (sy <= y1)]
        yield q, aday


def _yerel_kalinlik(sx, sy, d, yayma_mm=25.0, parti=512):
    """Her noktada harf kalınlığı: noktayı içine alan en büyük iç teğet dairenin çapı.

    (Uçlarda, köşelerde ve birleşimlerde de doğru sonuç verir.)
    """
    sonuc = np.empty(len(sx))
    for q, a in _bloklar(sx, sy, float(d.max()) if len(d) else 0.0):
        ax, ay, ad = sx[a], sy[a], d[a]
        for i in range(0, len(q), parti):
            qi = q[i:i + parti]
            icinde = (ax[None, :] - sx[qi, None]) ** 2 + (ay[None, :] - sy[qi, None]) ** 2 <= (ad * ad)[None, :]
            sonuc[qi] = 2.0 * np.max(np.where(icinde, ad[None, :], 0.0), axis=1)
    sonuc = np.maximum(sonuc, 2.0 * d)
    # Sivri köşelerde hiçbir iç daire noktaya ulaşmaz; komşuların kalınlığı alınır.
    yayilmis = np.empty(len(sx))
    for q, a in _bloklar(sx, sy, yayma_mm):
        ax, ay, asn = sx[a], sy[a], sonuc[a]
        for i in range(0, len(q), parti):
            qi = q[i:i + parti]
            yakin = (ax[None, :] - sx[qi, None]) ** 2 + (ay[None, :] - sy[qi, None]) ** 2 <= (yayma_mm * yayma_mm)
            yayilmis[qi] = np.max(np.where(yakin, asn[None, :], 0.0), axis=1)
    return yayilmis


def _yerel_yon(sx, sy, kalinlik, varsayilan_x, varsayilan_y, parti=512):
    """Her noktada harfin uzandığı yön: çevresindeki yüzey noktalarının ana ekseni.

    Çevre yarıçapı o noktadaki harf kalınlığı kadardır. Çevre yuvarlaksa (geniş
    alan, birleşim) en yakın kenara paralel yön kullanılır.
    """
    tx, ty = varsayilan_x.copy(), varsayilan_y.copy()
    belirgin_hepsi = np.zeros(len(sx), dtype=bool)
    r2 = kalinlik * kalinlik
    for q, a in _bloklar(sx, sy, float(kalinlik.max()) if len(kalinlik) else 0.0):
        for i in range(0, len(q), parti):
            _yon_parti(sx, sy, q[i:i + parti], a, r2, tx, ty, belirgin_hepsi)
    return tx, ty, belirgin_hepsi


def _yon_parti(sx, sy, qi, a, r2, tx, ty, belirgin_hepsi):
    """Bir grup noktanın yönünü komşularının ana ekseninden bulur."""
    dx = sx[a][None, :] - sx[qi, None]
    dy = sy[a][None, :] - sy[qi, None]
    icinde = (dx * dx + dy * dy) <= r2[qi, None]
    sayi = np.maximum(icinde.sum(1), 1)
    mx = np.where(icinde, dx, 0).sum(1) / sayi
    my = np.where(icinde, dy, 0).sum(1) / sayi
    cxx = np.where(icinde, dx * dx, 0).sum(1) / sayi - mx * mx
    cyy = np.where(icinde, dy * dy, 0).sum(1) / sayi - my * my
    cxy = np.where(icinde, dx * dy, 0).sum(1) / sayi - mx * my
    iz = cxx + cyy
    fark = np.sqrt(np.maximum((cxx - cyy) ** 2 + 4 * cxy * cxy, 0.0))
    uzama = (iz + fark) / np.maximum(iz - fark, 1e-9)
    aci = 0.5 * np.arctan2(2 * cxy, cxx - cyy)
    belirgin = uzama >= 1.5
    j = qi[belirgin]
    tx[j], ty[j] = np.cos(aci[belirgin]), np.sin(aci[belirgin])
    belirgin_hepsi[j] = True


# ---------------------------------------------------------------- dağılım
def _genel_yon(sx, sy):
    """Parçanın genel uzanma yönü (derece). Belirgin değilse yatay (0°)."""
    if len(sx) < 3:
        return 0.0
    ex, ey = sx - sx.mean(), sy - sy.mean()
    cxx, cyy, cxy = (ex * ex).mean(), (ey * ey).mean(), (ex * ey).mean()
    iz, fark = cxx + cyy, math.sqrt(max((cxx - cyy) ** 2 + 4 * cxy * cxy, 0.0))
    if (iz + fark) / max(iz - fark, 1e-9) < 1.5:
        return 0.0
    return math.degrees(0.5 * math.atan2(2 * cxy, cxx - cyy)) % 180.0


def _en_yakin_modul(ux_, uy_, px, py, tx, ty, nx, ny, aralik, en_olcek, bloklar, komsu_r):
    """Her yüzey noktasının (harf yönüne göre ölçeklenmiş mesafeyle) en yakın modülü.

    Büyük parçalarda her blok yalnızca çevresindeki modüllere bakar.
    """
    etiket = np.empty(len(ux_), dtype=np.int64)
    tum = np.arange(len(px))
    for q in bloklar:
        if len(bloklar) == 1:
            aday = tum
        else:
            x0, x1 = ux_[q].min() - komsu_r, ux_[q].max() + komsu_r
            y0, y1 = uy_[q].min() - komsu_r, uy_[q].max() + komsu_r
            aday = tum[(px >= x0) & (px <= x1) & (py >= y0) & (py <= y1)]
            if len(aday) == 0:
                aday = tum
        dx = px[aday][None, :] - ux_[q, None]
        dy = py[aday][None, :] - uy_[q, None]
        boy = (dx * tx[q, None] + dy * ty[q, None]) / aralik
        en = (dx * nx[q, None] + dy * ny[q, None]) / en_olcek[q, None]
        etiket[q] = aday[np.argmin(boy * boy + en * en, axis=1)]
    return etiket


def _sira_sayisi(kalinlik, kenar, modul, sira):
    """Harf kalınlığına göre yan yana kaç sıra modül gideceği."""
    kullanilir = np.maximum(kalinlik - 2 * kenar - modul["genislik_mm"], 0.0)
    return 1 + np.floor(kullanilir / sira + 1e-6)


def _en_uzak_nokta_baslangic(cx, cy, n, ilk):
    secilen = [ilk]
    mesafe = (cx - cx[ilk]) ** 2 + (cy - cy[ilk]) ** 2
    for _ in range(n - 1):
        j = int(np.argmax(mesafe))
        secilen.append(j)
        mesafe = np.minimum(mesafe, (cx - cx[j]) ** 2 + (cy - cy[j]) ** 2)
    return np.array(secilen)


def _yakin_aday(px, py, cx, cy):
    """Her (px, py) noktasına en yakın aday indeksi."""
    sonuc = np.empty(len(px), dtype=int)
    for i in range(len(px)):
        sonuc[i] = int(np.argmin((cx - px[i]) ** 2 + (cy - py[i]) ** 2))
    return sonuc


def _esit_dagit(parca, parca_no, modul, kenar_mm, derinlik_mm, maske=None):
    """Bir modül tipini parçanın yüzeyine eşit yoğunlukta dağıtır."""
    ic = parca.buffer(-kenar_mm, join_style=2)
    if ic.is_empty:
        return []
    L, W = modul["uzunluk_mm"], modul["genislik_mm"]
    aralik = modul_araligi(modul, derinlik_mm)
    sira = sira_araligi(modul, derinlik_mm)

    aday_adim = max(3.0, min(6.0, W / 3.0))
    adaylar = _adaylar(ic, modul, aday_adim, maske)
    if adaylar is None:
        return []
    cx, cy, aci_sec, aci_olur = adaylar

    # Yüzeyden örnek noktalar ve her birinin modül yoğunluğu (ağırlık)
    yuzey = parca if maske is None else parca.intersection(maske)
    ornek_adim = max(4.0, min(10.0, math.sqrt(aralik * sira) / 8.0))
    sx, sy = _izgara(yuzey, ornek_adim)
    if len(sx) == 0:
        sx, sy = cx.copy(), cy.copy()
    d_ornek, nx, ny = _duvar_yonu(parca, sx, sy)
    kalinlik = _yerel_kalinlik(sx, sy, d_ornek)
    tx, ty, yon_belirgin = _yerel_yon(sx, sy, kalinlik, -ny, nx)   # harf yönü
    # Geniş iç alan (logo, yıldız, kalın blok): belirgin bir akış yok ve kenardan
    # uzak. Ustalar burayı tek yönde düzenli sıralarla doldurur; dağınık açılar
    # gece benekli görünür. Bu bölgede tek ortak yön kullanılır.
    genis = (~yon_belirgin) & (kalinlik >= GENIS_ALAN_SIRA * sira) & (d_ornek > kenar_mm + W + 0.5 * sira)
    genel_aci = _genel_yon(sx, sy)
    if genis.any():
        tx[genis] = math.cos(math.radians(genel_aci))
        ty[genis] = math.sin(math.radians(genel_aci))
    nx, ny = -ty, tx
    satir = _sira_sayisi(kalinlik, kenar_mm, modul, sira)
    # Bir modülün payı: harf yönünde "aralık", yanlara "kalınlık / sıra sayısı"
    en_olcek = np.maximum(kalinlik, modul["genislik_mm"]) / satir
    agirlik = 1.0 / (en_olcek * aralik)          # birim alana düşen modül
    n = int(round(float(agirlik.sum()) * ornek_adim * ornek_adim))
    n = max(1, min(n, len(cx)))

    # Başlangıç: duvara en uzak adaydan başlayıp birbirinden en uzak adaylar
    d_aday = shapely.distance(shapely.points(cx, cy), ic.boundary)
    gen = _en_uzak_nokta_baslangic(cx, cy, n, int(np.argmax(d_aday)))
    px, py = cx[gen].astype(float), cy[gen].astype(float)

    # Ağırlıklı, yöne duyarlı Lloyd: her yüzey noktası, kendi harf yönünde "aralık",
    # dik yönde "kalınlık / sıra sayısı" ölçeğiyle en yakın modüle ait sayılır; böylece her
    # modülün payı harf boyunca uzanan bir dikdörtgen olur. Modül, payının ağırlık
    # merkezine taşınır; en sonda sığdığı en yakın aday noktaya oturtulur.
    # Ölçüm noktaları her turda ızgara adımından küçük bir miktar kaydırılır
    # (düşük tutarsızlıklı dizi); son turların ortalaması alınır. Böylece modüller
    # ızgaranın birkaç milimetrelik basamaklarına takılmaz.
    komsu_r = 3.0 * max(aralik, float(en_olcek.max()))
    bloklar = [q for q, _a in _bloklar(sx, sy, 0.0)]
    birikim_x, birikim_y, birikim = np.zeros(n), np.zeros(n), 0
    altin = 0.6180339887498949
    for tur in range(LLOYD_TUR):
        ox = ((tur * altin) % 1.0 - 0.5) * ornek_adim
        oy = ((tur * altin * altin) % 1.0 - 0.5) * ornek_adim
        ux_, uy_ = sx + ox, sy + oy
        etiket = _en_yakin_modul(ux_, uy_, px, py, tx, ty, nx, ny, aralik, en_olcek, bloklar, komsu_r)
        toplam = np.bincount(etiket, weights=agirlik, minlength=n)
        yeni_x = np.bincount(etiket, weights=agirlik * ux_, minlength=n)
        yeni_y = np.bincount(etiket, weights=agirlik * uy_, minlength=n)
        dolu = toplam > 0
        hx, hy = px.copy(), py.copy()
        hx[dolu] = yeni_x[dolu] / toplam[dolu]
        hy[dolu] = yeni_y[dolu] / toplam[dolu]
        px, py = hx, hy
        if tur >= LLOYD_TUR - LLOYD_ORTALAMA:
            birikim_x += px
            birikim_y += py
            birikim += 1
    px, py = birikim_x / birikim, birikim_y / birikim

    # Her modülün yönü: payına düşen yüzeyin uzandığı yön (ana eksen). Pay neredeyse
    # yuvarlaksa (geniş alan) payındaki ortalama harf yönü kullanılır.
    etiket = _en_yakin_modul(sx, sy, px, py, tx, ty, nx, ny, aralik, en_olcek, bloklar, komsu_r)
    hedef_aci = np.zeros(n)
    iki_aci = 2.0 * np.arctan2(ty, tx)
    en_yakin_ornek = np.argmin((sx[:, None] - px[None, :]) ** 2 + (sy[:, None] - py[None, :]) ** 2, axis=0)
    for g in range(n):
        o = en_yakin_ornek[g]
        if genis[o]:
            hedef_aci[g] = genel_aci
            continue
        if yon_belirgin[o]:
            # Modülün oturduğu yerde harfin akışı belirgin: o yöne yat.
            hedef_aci[g] = math.degrees(math.atan2(ty[o], tx[o])) % 180.0
            continue
        uye = etiket == g
        if uye.sum() < 3:
            hedef_aci[g] = (math.degrees(math.atan2(ty[uye].sum(), tx[uye].sum())) if uye.any() else 0.0) % 180.0
            continue
        ex, ey = sx[uye] - sx[uye].mean(), sy[uye] - sy[uye].mean()
        cxx, cyy, cxy = (ex * ex).mean(), (ey * ey).mean(), (ex * ey).mean()
        iz, fark = cxx + cyy, math.sqrt(max((cxx - cyy) ** 2 + 4 * cxy * cxy, 0.0))
        uzama = (iz + fark) / max(iz - fark, 1e-9)
        if uzama >= 1.3:
            hedef_aci[g] = math.degrees(0.5 * math.atan2(2 * cxy, cxx - cyy)) % 180.0
        else:
            w_ = agirlik[uye]
            hedef_aci[g] = math.degrees(0.5 * math.atan2((w_ * np.sin(iki_aci[uye])).sum(),
                                                         (w_ * np.cos(iki_aci[uye])).sum())) % 180.0

    # Kenara hizalama: hedef yön en yakın harf kenarına 25°'den yakınsa tam paralel yap.
    _dk, kx_, ky_ = _duvar_yonu(parca, px, py)
    kenar_aci = (np.degrees(np.arctan2(ky_, kx_)) + 90.0) % 180.0
    sapma = np.abs((kenar_aci - hedef_aci + 90.0) % 180.0 - 90.0)
    genis_modul = genis[en_yakin_ornek]
    sapma = np.where(genis_modul, 180.0, sapma)       # geniş alanda kenara hizalanmaz
    hedef_aci = np.where(sapma <= 25.0, kenar_aci, hedef_aci)

    # Sıra çizgisine oturtma (ustaların döşemesi gibi): o noktadaki harf kalınlığı
    # k ve sıra sayısı n ise sıralar kenardan k/(2n), 3k/(2n), ... uzaklıktadır
    # (tek sıra: tam orta; iki sıra: ¼ ve ¾). Modül, kenara dik yönde en yakın
    # sıra çizgisine kaydırılır; böylece sıralar kenara paralel düz çizgi olur.
    k_g = kalinlik[en_yakin_ornek]
    n_g = satir[en_yakin_ornek]
    sira_genisligi = k_g / n_g
    j = np.clip(np.round((_dk - sira_genisligi / 2.0) / sira_genisligi), 0, n_g - 1)
    hedef_d = np.maximum(sira_genisligi / 2.0 + j * sira_genisligi, kenar_mm + W / 2.0)
    kenara_paralel = sapma <= 25.0
    kaydir = np.where(kenara_paralel, hedef_d - _dk, 0.0)
    rx, ry = px + kx_ * kaydir, py + ky_ * kaydir     # kx_, ky_: kenardan içeri yön

    # Modül merkezinin olabileceği bölge (gövde eni kadar içeride); ince kollarda
    # bu bölge harfin orta çizgisine yakın dar bir şerittir.
    orta_bolge = ic.buffer(-W / 2.0 + 0.05, join_style=2)

    # Son yerleşim: harfin ortasındakiler önce; çakışan modül en yakın uygun
    # aday nokta/açıya kaydırılır, hiç yer yoksa konmaz.
    yerlesen = []
    govdeler = []
    d_p = shapely.distance(shapely.points(px, py), ic.boundary)
    yaricap = 0.5 * aralik + aday_adim
    merkezler = []
    engel_r = 2.0 * L + MODUL_BOSLUK_MM + yaricap + 60.0
    for i in np.argsort(-d_p, kind="stable"):
        uzak = np.hypot(cx - px[i], cy - py[i])
        yakinlar = np.where(uzak <= yaricap)[0]
        yakinlar = yakinlar[np.argsort(uzak[yakinlar], kind="stable")]
        # Yalnızca yakındaki modüller engel olabilir (büyük harflerde hızlı kalır).
        yakin_govde = [g for g, (gx_, gy_) in zip(govdeler, merkezler)
                       if math.hypot(gx_ - px[i], gy_ - py[i]) <= engel_r]
        engel = shapely.union_all(yakin_govde).buffer(MODUL_BOSLUK_MM) if yakin_govde else None
        if engel is not None:
            shapely.prepare(engel)
        bulundu = _tam_yer_dene(rx[i], ry[i], hedef_aci[i], ic, engel, L, W)
        # Olmazsa modülü biraz kaydırarak hedef yöne (±20°) yakın sığdırmayı dene;
        # olmazsa çevirerek sığdır.
        for tolerans in ((20.0, 90.0) if bulundu is None else ()):
            for c in yakinlar:
                secenek = np.concatenate([[hedef_aci[i]], aci_sec[c][aci_olur[c]]])
                fark = np.abs((secenek - hedef_aci[i] + 90.0) % 180.0 - 90.0)
                for k in np.argsort(fark, kind="stable"):
                    if fark[k] > tolerans:
                        break
                    govde = Polygon(_dikdortgen_koseleri(np.array([cx[c]]), np.array([cy[c]]),
                                                         np.array([secenek[k]]), L, W)[0])
                    if not ic.contains(govde):
                        continue
                    if engel is None or not engel.intersects(govde):
                        bulundu = (c, secenek[k], govde)
                        break
                if bulundu:
                    break
            if bulundu:
                break
        if bulundu is None:
            bulundu = _ince_yer_ara(px[i], py[i], hedef_aci[i], ic, orta_bolge, engel, L, W)
        if bulundu is None:
            continue
        if len(bulundu) == 3:
            c, aci, govde = bulundu
            mx, my = float(cx[c]), float(cy[c])
        else:
            _c, aci, govde, mx, my = bulundu
        govdeler.append(govde)
        merkezler.append((float(mx), float(my)))
        yerlesen.append(Modul(modul["kod"], parca_no, float(mx), float(my), float(aci) % 180.0, L, W))
    return yerlesen


def _tam_yer_dene(x, y, hedef, ic, engel, L, W):
    """Modülü tam olarak sıra çizgisindeki noktaya, hedef yönde (±6°) koymayı dener."""
    acilar = hedef + np.array([0.0, -3.0, 3.0, -6.0, 6.0])
    govdeler = shapely.polygons(_dikdortgen_koseleri(np.full(5, x), np.full(5, y), acilar, L, W))
    olur = shapely.contains(ic, govdeler)
    if engel is not None:
        olur &= ~shapely.intersects(engel, govdeler)
    if not olur.any():
        return None
    j = int(np.argmax(olur))
    return (None, acilar[j], govdeler[j], x, y)


def _ince_yer_ara(x, y, hedef, ic, orta_bolge, engel, L, W):
    """Izgarada uygun aday bulunamadığında (ince kol, tırnak) modülü noktaya en yakın
    orta çizgiye oturtup yönünü ve yerini ince adımlarla dener."""
    if orta_bolge.is_empty:
        return None
    from shapely.geometry import Point
    from shapely.ops import nearest_points
    nokta = Point(x, y)
    if not orta_bolge.contains(nokta):
        nokta = nearest_points(orta_bolge, nokta)[0]
        if nokta.distance(Point(x, y)) > L:
            return None
    acilar = hedef + np.array([0, -5, 5, -10, 10, -15, 15, -20, 20, -30, 30, -45, 45], dtype=float)
    kaymalar = np.array([0, -5, 5, -10, 10, -15, 15], dtype=float)
    adaylar = []
    for aci in acilar:
        ux, uy = math.cos(math.radians(aci)), math.sin(math.radians(aci))
        for k in kaymalar:
            adaylar.append((nokta.x + ux * k, nokta.y + uy * k, aci))
    adaylar = np.array(adaylar)
    govdeler = shapely.polygons(_dikdortgen_koseleri(adaylar[:, 0], adaylar[:, 1], adaylar[:, 2], L, W))
    olur = shapely.contains(ic, govdeler)
    if engel is not None:
        olur &= ~shapely.intersects(engel, govdeler)
    if not olur.any():
        return None
    j = int(np.argmax(olur))
    return (None, adaylar[j, 2], govdeler[j], adaylar[j, 0], adaylar[j, 1])


# ---------------------------------------------------------------- dış arayüz
def aydinlanmayan_alan(parca: Polygon, moduller: list, kod_tanim: dict, derinlik_mm: float):
    """Harfte hiçbir modülün ışığının ulaşmadığı alan (1 cm'den ince şeritler hariç).

    Bir nokta, bir modül gövdesine "ışık yarıçapı" kadar yakınsa aydınlık sayılır.
    """
    if not moduller:
        return parca
    govdeler = shapely.polygons(np.array([m.kose_noktalari() for m in moduller]))
    yaricap = np.array([isik_yaricapi(kod_tanim[m.kod], derinlik_mm) for m in moduller])
    karanlik = parca.difference(shapely.union_all(shapely.buffer(govdeler, yaricap)))
    return karanlik.buffer(-5.0).buffer(5.0)


def aydinlik_orani(parca: Polygon, moduller: list, kod_tanim: dict, derinlik_mm: float) -> float:
    return 1.0 - aydinlanmayan_alan(parca, moduller, kod_tanim, derinlik_mm).area / parca.area


def _ayar_degerleri(ayarlar):
    kenar = float(ayarlar["kenar_payi_mm"])
    dar_kenar = min(kenar, float(ayarlar.get("dar_kenar_payi_mm", kenar)))
    return kenar, dar_kenar, float(ayarlar["kasa_derinligi_mm"])


def _tipli_dose(parca, parca_no, moduller, sira_no, ayarlar):
    """Parçayı yalnızca moduller[sira_no] tipiyle döşer."""
    kenar, dar_kenar, derinlik_mm = _ayar_degerleri(ayarlar)
    kenar_mm = kenar if sira_no == 0 else dar_kenar
    return _esit_dagit(parca, parca_no, moduller[sira_no], kenar_mm, derinlik_mm)


def _tek_tip_sec(parca, parca_no, moduller, ayarlar):
    """Harf için en uygun tek modül tipini seçer: (tip sırası, modüller).

    Önce büyük LED denenir. Büyük LED harfin yeterli kısmını aydınlatamıyorsa
    (ince kol, tırnak, serifli harf) küçük modül denenir ve ancak belirgin şekilde
    daha iyi aydınlatıyorsa seçilir.
    """
    derinlik_mm = float(ayarlar["kasa_derinligi_mm"])
    esik = float(ayarlar.get("buyuk_led_en_az_aydinlik", 0.92))
    kod_tanim = {m["kod"]: m for m in moduller}
    en_iyi, en_iyi_sira, en_iyi_oran = [], 0, -1.0
    for sira_no in range(len(moduller)):
        deneme = _tipli_dose(parca, parca_no, moduller, sira_no, ayarlar)
        if not deneme:
            continue
        oran = aydinlik_orani(parca, deneme, kod_tanim, derinlik_mm)
        if not en_iyi or oran > en_iyi_oran + 0.03:
            en_iyi, en_iyi_sira, en_iyi_oran = deneme, sira_no, oran
        if en_iyi_oran >= esik:
            break
    return en_iyi_sira, en_iyi


def parcaya_yerlestir(parca: Polygon, parca_no: int, moduller: list, ayarlar: dict) -> list:
    """Tek bir harfe/parçaya modülleri öncelik sırasıyla yerleştirir.

    Karışık kullanım kapalıyken harfte tek tip modül kullanılır (bkz. _tek_tip_sec).
    Açıkken büyük LED'in aydınlatmadığı yerlere küçük modül eklenir.
    """
    if not ayarlar.get("karisik_harf", False):
        return _tek_tip_sec(parca, parca_no, moduller, ayarlar)[1]

    kenar, dar_kenar, derinlik_mm = _ayar_degerleri(ayarlar)
    kod_tanim = {m["kod"]: m for m in moduller}
    yerlesen = []
    for sira_no, modul in enumerate(moduller):
        # Büyük modül normal kenar payıyla; küçükler dar yerlere sığmak için
        # gerekirse "dar kenar payı"na kadar duvara yaklaşabilir.
        kenar_mm = kenar if sira_no == 0 else dar_kenar
        if not yerlesen:
            yerlesen = _esit_dagit(parca, parca_no, modul, kenar_mm, derinlik_mm)
            continue
        # Karışık kullanım: önceki modüllerin aydınlatmadığı yerlere
        karanlik = aydinlanmayan_alan(parca, yerlesen, kod_tanim, derinlik_mm)
        if karanlik.area < modul["uzunluk_mm"] * modul["genislik_mm"]:
            continue
        ekler = _esit_dagit(parca, parca_no, modul, kenar_mm, derinlik_mm, maske=karanlik)
        govdeler = shapely.polygons(np.array([m.kose_noktalari() for m in yerlesen]))
        engel = shapely.union_all(govdeler).buffer(MODUL_BOSLUK_MM)
        yerlesen.extend(m for m in ekler if not engel.intersects(Polygon(m.kose_noktalari())))
    return yerlesen


def kelime_gruplari(parcalar: list) -> list:
    """Yan yana duran, aynı satırda ve benzer boydaki harfleri kelime olarak gruplar.

    Dönüş: her parça için grup numarası. Boyu çok farklı parçalar (İ'nin noktası,
    harflerin yanındaki ince çubuk) ayrı grupta kalır.
    """
    n = len(parcalar)
    kutu = np.array([p.bounds for p in parcalar], dtype=float).reshape(-1, 4)
    ata = list(range(n))

    def bul(i):
        while ata[i] != i:
            ata[i] = ata[ata[i]]
            i = ata[i]
        return i

    for i in range(n):
        x0, y0, x1, y1 = kutu[i]
        hi = y1 - y0
        for j in range(i + 1, n):
            a0, b0, a1, b1 = kutu[j]
            hj = b1 - b0
            kisa, uzun = min(hi, hj), max(hi, hj)
            if uzun <= 0 or kisa / uzun < 0.5:
                continue
            ortak_y = min(y1, b1) - max(y0, b0)
            if ortak_y < 0.6 * kisa:
                continue
            bosluk = max(a0 - x1, x0 - a1)
            if bosluk > 0.35 * uzun:
                continue
            ata[bul(i)] = bul(j)
    kokler = {}
    return [kokler.setdefault(bul(i), len(kokler)) for i in range(n)]


def yerlestir(parcalar: list, ayarlar: dict, kodlar: list) -> list:
    """Tüm parçalara seçili modülleri (kodlar öncelik sırasında) yerleştirir.

    Tek tip kullanımda karar kelime bazında verilir: bir kelimedeki harflerden biri
    büyük LED ile iyi aydınlanmıyorsa kelimenin bütün harfleri küçük modülle
    döşenir, böylece yan yana harfler gece aynı görünür.
    """
    moduller = [m for k in kodlar for m in ayarlar["moduller"] if m["kod"] == k]
    if ayarlar.get("karisik_harf", False):
        hepsi = []
        for i, p in enumerate(parcalar):
            hepsi.extend(parcaya_yerlestir(p, i, moduller, ayarlar))
        return hepsi

    secim = [_tek_tip_sec(p, i, moduller, ayarlar) for i, p in enumerate(parcalar)]
    gruplar = kelime_gruplari(parcalar)
    grup_tipi = {}
    for i, (sira_no, mods) in enumerate(secim):
        if mods:
            grup_tipi[gruplar[i]] = max(grup_tipi.get(gruplar[i], 0), sira_no)
    hepsi = []
    for i, p in enumerate(parcalar):
        sira_no, mods = secim[i]
        hedef = grup_tipi.get(gruplar[i], sira_no)
        if mods and hedef != sira_no:
            yeni = _tipli_dose(p, i, moduller, hedef, ayarlar)
            if yeni:
                mods = yeni
        hepsi.extend(mods)
    return hepsi


def karanlik_parcalar(parcalar: list, moduller: list) -> list:
    """Hiç LED sığmayan parçaların numaraları."""
    dolu = {m.parca for m in moduller}
    return [i for i in range(len(parcalar)) if i not in dolu]
