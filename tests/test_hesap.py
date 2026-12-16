import os
import sys

from shapely.geometry import Polygon, box

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from tabela_led.config import VARSAYILAN_AYARLAR, ayarlari_yukle  # noqa: E402
from tabela_led.hesap import rapor_olustur, trafo_sec  # noqa: E402
from tabela_led.svg_okuyucu import svg_oku  # noqa: E402
from tabela_led.yerlesim import yerlestir  # noqa: E402

ORNEK = os.path.join(os.path.dirname(__file__), "..", "ornekler", "riva-market.svg")


def ayar():
    return ayarlari_yukle("/olmayan/dosya.json")


def test_svg_olcusu_mm():
    c = svg_oku(ORNEK)
    assert abs(c.genislik_mm - 8341.8) < 2
    assert abs(c.yukseklik_mm - 1614.4) < 2
    assert len(c.parcalar) == 31


def test_moduller_harfin_icinde_ve_kenar_payinda():
    c = svg_oku(ORNEK)
    a = ayar()
    ms = yerlestir(c.parcalar, a, ["buyuk", "mini"])
    assert ms
    for m in ms:
        govde = Polygon(m.kose_noktalari())
        pay = a["kenar_payi_mm"] if m.kod == "buyuk" else a["dar_kenar_payi_mm"]
        ic = c.parcalar[m.parca].buffer(-pay + 0.01, join_style=2)
        assert ic.contains(govde)


def test_genis_seritte_yalnizca_buyuk_led():
    a = ayar()
    ms = yerlestir([box(0, 0, 2000, 100)], a, ["buyuk", "mini"])
    assert {m.kod for m in ms} == {"buyuk"}
    assert 15 <= len(ms) <= 25


def test_dar_seritte_mini_led():
    a = ayar()
    # 30 mm genişlikte büyük modül (20 mm + 2x10 kenar payı = 40 mm) sığmaz,
    # mini (15 mm + 2x4 dar kenar payı = 23 mm) sığar
    ms = yerlestir([box(0, 0, 600, 30)], a, ["buyuk", "mini"])
    assert ms and {m.kod for m in ms} == {"mini"}


def test_trafo_yuk_orani_asilmaz():
    a = ayar()
    hatlar = [{"kod": "buyuk", "adet": 20, "guc_w": 24.0, "ek_kablo_mm": 0}] * 17  # 408 W
    trafolar = trafo_sec(hatlar, a)
    for t in trafolar:
        assert t["yuk_w"] <= t["guc_w"] * a["trafo_yuk_orani"] + 1e-9
    assert sum(t["yuk_w"] for t in trafolar) == 408.0


def test_rapor_adet_ve_guc():
    c = svg_oku(ORNEK)
    a = ayar()
    ms = yerlestir(c.parcalar, a, ["buyuk", "mini"])
    r = rapor_olustur(ms, a)
    beklenen = sum(1.2 if m.kod == "buyuk" else 0.8 for m in ms)
    assert abs(r["toplam_w"] - beklenen) < 1e-6
    assert abs(r["toplam_a"] - beklenen / 12) < 1e-6
    assert r["fiyat_eksik"]  # varsayılan fiyatlar 0


def test_varsayilanlar_degismez():
    a = ayar()
    a["moduller"][0]["guc_w"] = 99
    assert VARSAYILAN_AYARLAR["moduller"][0]["guc_w"] == 1.2


def test_harf_tek_tip_ve_iyi_aydinlanir():
    from shapely.ops import unary_union
    from tabela_led.yerlesim import aydinlik_orani
    a = ayar()
    tanim = {m["kod"]: m for m in a["moduller"]}
    # Kalın gövde tek başına: büyük LED yeterli
    govde = box(0, 0, 160, 600)
    ms = yerlestir([govde], a, ["buyuk", "mini"])
    assert {m.kod for m in ms} == {"buyuk"}
    # Kalın gövde + büyük LED sığmayan uzun ince kol (tırnak): büyük LED kolu
    # aydınlatamaz, harf baştan mini LED ile döşenir (karışık değil)
    harf = unary_union([box(0, 0, 120, 600), box(120, 560, 620, 590)])
    ms = yerlestir([harf], a, ["buyuk", "mini"])
    assert len({m.kod for m in ms}) == 1
    assert aydinlik_orani(harf, ms, tanim, a["kasa_derinligi_mm"]) >= 0.9


def test_i_noktasina_mini_govdeye_buyuk():
    a = ayar()
    govde = box(0, 0, 90, 500)
    nokta = box(5, 540, 55, 590)  # 50x50: büyük (80 mm) sığmaz
    ms = yerlestir([govde, nokta], a, ["buyuk", "mini"])
    assert {m.kod for m in ms if m.parca == 0} == {"buyuk"}
    assert {m.kod for m in ms if m.parca == 1} == {"mini"}


def test_karisik_harf_ayari():
    from shapely.ops import unary_union
    a = ayar()
    a["karisik_harf"] = True
    harf = unary_union([box(0, 0, 120, 600), box(120, 560, 420, 590)])
    ms = yerlestir([harf], a, ["buyuk", "mini"])
    assert {m.kod for m in ms} == {"buyuk", "mini"}


def test_kalinliga_gore_yogunluk():
    """80 mm kasa: 9 cm şeritte 1 sıra, 13 cm'de 2, 20 cm'de 3 sıra kadar modül (metre başına)."""
    a = ayar()
    for kalinlik, (alt, ust) in ((90, (8, 12)), (130, (17, 23)), (200, (25, 33))):
        ms = yerlestir([box(0, 0, kalinlik, 1500)], a, ["buyuk"])
        metre_basina = len(ms) / 1.5
        assert alt <= metre_basina <= ust, (kalinlik, metre_basina)


def test_moduller_arasi_bosluk_ve_esit_dagilim():
    import math as m_
    c = svg_oku(ORNEK)
    a = ayar()
    ms = yerlestir(c.parcalar, a, ["buyuk", "mini"])
    govdeler = [Polygon(m.kose_noktalari()) for m in ms]
    from shapely.strtree import STRtree
    agac = STRtree(govdeler)
    for i, g in enumerate(govdeler):
        for j in agac.query(g.buffer(9.9)):
            if j != i:
                assert g.distance(govdeler[j]) >= 9.9
    # Aynı harfteki en yakın komşu mesafeleri: yığılma yok (çok yakın komşu çok az)
    yakin = []
    for i, m in enumerate(ms):
        komsu = [m_.hypot(m.x - k.x, m.y - k.y) for k in ms if k is not m and k.parca == m.parca]
        if komsu:
            yakin.append(min(komsu))
    cok_yakin = sum(1 for d in yakin if d < 40)
    assert cok_yakin / len(yakin) < 0.05


def test_capraz_harfte_moduller_harf_yonunde():
    from shapely import affinity
    a = ayar()
    bant = affinity.rotate(box(0, 0, 1500, 90), 35, origin=(0, 0))
    ms = yerlestir([bant], a, ["buyuk"])
    orta = [m for m in ms if 300 < m.x < 900]
    assert orta and all(abs(m.aci - 35) < 1 for m in orta)


def test_uzun_cizgide_esit_aralik_ve_simetrik_uclar():
    import numpy as np
    a = ayar()
    ms = yerlestir([box(0, 0, 2382, 100)], a, ["buyuk"])
    xs = sorted(m.x for m in ms)
    araliklar = np.diff(xs)
    assert araliklar.max() - araliklar.min() <= 20          # aralıklar eşit (±1 cm)
    assert abs(xs[0] - (2382 - xs[-1])) <= 12               # iki uç simetrik
    assert len({round(m.y) for m in ms}) == 1                # tek düz sıra
    assert all(abs(m.aci % 180) < 1 or abs(m.aci % 180 - 180) < 1 for m in ms)


def test_serifli_kisikli_mini_ile_aydinlanir():
    from tabela_led.yerlesim import aydinlik_orani, parcaya_yerlestir
    c = svg_oku(ORNEK)
    a = ayar()
    tanim = {m["kod"]: m for m in a["moduller"]}
    # 10: serifli K, 12: serifli I  (alt satır)
    for i in (10, 12):
        ms = parcaya_yerlestir(c.parcalar[i], i, a["moduller"], a)
        assert {m.kod for m in ms} == {"mini"}
        assert aydinlik_orani(c.parcalar[i], ms, tanim, a["kasa_derinligi_mm"]) >= 0.93


def test_kelimedeki_harfler_ayni_tip_led_alir():
    """Kelimede tek bir harf büyük LED'e uygun değilse bütün kelime mini LED olur."""
    a = ayar()
    harfler = [box(0, 0, 60, 300), box(100, 0, 160, 300), box(200, 0, 222, 300)]  # sonuncusu dar
    ms = yerlestir(harfler, a, ["buyuk", "mini"])
    for i in range(3):
        assert {m.kod for m in ms if m.parca == i} == {"mini"}
    # Aynı harfler birbirinden uzakta (ayrı kelimeler) ise geniş olanlar büyük LED alır.
    uzak = [box(0, 0, 60, 300), box(2000, 0, 2060, 300), box(4000, 0, 4022, 300)]
    ms = yerlestir(uzak, a, ["buyuk", "mini"])
    assert {m.kod for m in ms if m.parca == 0} == {"buyuk"}
    assert {m.kod for m in ms if m.parca == 2} == {"mini"}


def test_ornekte_kelime_gruplari():
    from tabela_led.yerlesim import kelime_gruplari
    g = kelime_gruplari(svg_oku(ORNEK).parcalar)
    ust_kisikli = [11, 14, 16, 18, 19, 21, 23]
    alt_kisikli = [10, 12, 15, 17, 20, 24, 26]
    assert len({g[i] for i in ust_kisikli}) == 1
    assert len({g[i] for i in alt_kisikli}) == 1
    assert g[11] != g[10]
    assert g[5] != g[11] and g[25] != g[11]  # yandaki çubuklar ayrı
    assert g[6] != g[7]                      # i noktası ayrı


def test_genis_alanda_ortak_yon_kenarda_kenara_paralel():
    """Yıldız gibi geniş yüzeyin ortası tek yönde düzenli sıralarla dolar."""
    import math
    from shapely.geometry import Polygon as P
    R, r = 780, 330
    yildiz = P([(800 + (R if i % 2 == 0 else r) * math.sin(math.pi * i / 5),
                 800 - (R if i % 2 == 0 else r) * math.cos(math.pi * i / 5)) for i in range(10)])
    ms = yerlestir([yildiz], ayar(), ["buyuk", "mini"])
    assert {m.kod for m in ms} == {"buyuk"}
    ic = yildiz.buffer(-150)
    orta = [m for m in ms if ic.contains(P(m.kose_noktalari()))]
    assert len(orta) >= 12
    yatay = [m for m in orta if min(m.aci % 180, 180 - m.aci % 180) <= 10]
    assert len(yatay) >= 0.8 * len(orta)


def test_kelime_arasi_bosluk_ayri_kelime():
    from tabela_led.yerlesim import kelime_gruplari
    h = 300
    harfler = [box(0, 0, 150, h), box(180, 0, 330, h),            # 30 mm: aynı kelime
               box(330 + 0.5 * h, 0, 480 + 0.5 * h, h)]          # 150 mm: yeni kelime
    g = kelime_gruplari(harfler)
    assert g[0] == g[1] and g[2] != g[1]
