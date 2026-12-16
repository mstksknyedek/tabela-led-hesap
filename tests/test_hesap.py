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


def test_buyuk_led_olan_harfe_mini_konmaz():
    from shapely.ops import unary_union
    a = ayar()
    # Kalın gövde + büyük LED sığmayan ince uç (tırnak) tek parça
    harf = unary_union([box(0, 0, 120, 600), box(120, 560, 420, 590)])
    ms = yerlestir([harf], a, ["buyuk", "mini"])
    assert ms and {m.kod for m in ms} == {"buyuk"}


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


def _sira_sayisi(ms, eksen):
    """Dikey bir bantta modül merkezlerinin kaç ayrı sırada olduğunu sayar."""
    degerler = sorted(round(getattr(m, eksen) / 10) for m in ms)
    return len(set(degerler))


def test_kalinliga_gore_sira_sayisi():
    a = ayar()  # 80 mm kasa: sıra aralığı 70 mm
    for kalinlik, beklenen in ((90, 1), (130, 2), (200, 3)):
        ms = yerlestir([box(0, 0, kalinlik, 1500)], a, ["buyuk"])
        orta = [m for m in ms if 300 < m.y < 1200]
        assert _sira_sayisi(orta, "x") == beklenen, (kalinlik, sorted({round(m.x) for m in orta}))


def test_capraz_harfte_moduller_harf_yonunde():
    from shapely import affinity
    a = ayar()
    bant = affinity.rotate(box(0, 0, 1500, 90), 35, origin=(0, 0))
    ms = yerlestir([bant], a, ["buyuk"])
    orta = [m for m in ms if 300 < m.x < 900]
    assert orta and all(abs(m.aci - 35) < 1 for m in orta)
