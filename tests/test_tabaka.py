import os
import sys

from shapely.geometry import Polygon, box

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from tabela_led.config import VARSAYILAN_AYARLAR  # noqa: E402
from tabela_led.svg_okuyucu import svg_oku  # noqa: E402
from tabela_led.tabaka import (en_ekonomik, ebatlari_karsilastir, malzeme_ebatlari, tabaka_metni,  # noqa: E402
                               tabakaya_diz, yanak_hesapla, yanak_metni)

ORNEK = os.path.join(os.path.dirname(__file__), "..", "ornekler", "riva-market.svg")


def _kontrol(s, kesim, kenar):
    W, H = s.ebat
    for tabaka in s.tabakalar:
        for i, (_n, p) in enumerate(tabaka):
            minx, miny, maxx, maxy = p.bounds
            assert minx >= kenar - 0.5 and miny >= kenar - 0.5
            assert maxx <= W - kenar + 0.5 and maxy <= H - kenar + 0.5
            for _m, q in tabaka[i + 1:]:
                assert p.distance(q) >= kesim - 0.05


def test_ornek_tabakaya_cakismadan_dizilir():
    c = svg_oku(ORNEK)
    s = tabakaya_diz(c.parcalar, (1500, 3000), 6, 10)
    assert not s.sigmayan and not s.bolunen
    assert s.adet == 2
    _kontrol(s, 6, 10)
    yerlesen = sorted(n for t in s.tabakalar for n, _p in t)
    assert yerlesen == list(range(len(c.parcalar)))
    alan = sum(p.area for t in s.tabakalar for _n, p in t)
    assert abs(alan - sum(p.area for p in c.parcalar)) < 1.0      # parçalar bozulmadan taşındı


def test_kucuk_parca_buyugun_boslugune_girer():
    halka = box(0, 0, 900, 900).difference(box(100, 100, 800, 800))
    kucuk = [box(0, 0, 300, 300) for _ in range(4)]
    s = tabakaya_diz([halka] + kucuk, (1000, 1000), 6, 10)
    assert s.adet == 1
    _kontrol(s, 6, 10)


def test_uzun_parca_bolunur_sigmayan_bildirilir():
    cubuk = box(0, 0, 7000, 100)
    kare = box(0, 0, 1600, 1600)
    s = tabakaya_diz([cubuk, kare], (1000, 2000), 6, 10)
    assert s.bolunen == {0: 4}
    assert s.sigmayan == [1]
    _kontrol(s, 6, 10)


def test_capraz_parca_kendi_ekseninde_dondurulur():
    from shapely import affinity
    cubuk = affinity.rotate(box(0, 0, 2800, 120), 30)
    s = tabakaya_diz([cubuk], (1500, 3000), 6, 10)
    assert s.adet == 1 and not s.bolunen


def test_en_ekonomik_ebat_ve_rapor():
    c = svg_oku(ORNEK)
    a = VARSAYILAN_AYARLAR
    ebatlar = malzeme_ebatlari(a, "plexi")
    assert [e[:2] for e in ebatlar] == [(1350, 2000), (1500, 3000), (2000, 3000)]
    onbellek = {}
    sonuclar = ebatlari_karsilastir(c.parcalar, ebatlar, 6, 10, onbellek)
    assert len(onbellek) == 3
    k = en_ekonomik(sonuclar)
    alanlar = [s.adet * s.ebat[0] * s.ebat[1] for s in sonuclar]
    assert alanlar[k] == min(alanlar)
    metin = tabaka_metni([("Ön Yüz", "Plexi", sonuclar[k])])
    assert "Ön Yüz (Plexi)" in metin and "tabaka" in metin


def test_malzeme_ebatlari_varsayilan():
    a = VARSAYILAN_AYARLAR["tabakalar"]
    assert a["paslanmaz"]["ebatlar"] == [[1000, 2000], [1250, 2000], [1500, 3000]]
    assert a["dekota"]["ebatlar"] == [[1500, 3000], [2000, 3000]]
    assert a["aluminyum"]["ebatlar"] == [[1350, 2000], [1500, 3000], [2000, 3000]]


def test_yanak_uzunlugu_serit_ve_tabaka():
    kare = box(0, 0, 1000, 1000)                                   # 4 m dış
    halka = box(0, 0, 500, 500).difference(box(100, 100, 400, 400))  # 2 m dış + 1,2 m iç
    y = yanak_hesapla([kare, halka], 90, (1000, 2000), fire_orani=0.0)
    assert abs(y["toplam_mm"] - 7200) < 1
    assert y["satirlar"][1]["ic_mm"] == 1200
    assert y["tabakadan_serit"] == 11          # 1000 / 90
    # 4 m'lik kontur 2 m şeritle 2 parça (1 ek); 2 m ve 1,2 m kendi şeridinde -> 4 şerit
    assert y["serit_sayisi"] == 4 and y["ek_yeri"] == 1 and y["tabaka"] == 1
    assert "Sac yanak (Paslanmaz)" in yanak_metni(y, "Paslanmaz")


def test_ornek_yanak():
    c = svg_oku(ORNEK)
    y = yanak_hesapla(c.parcalar, 90, (1000, 2000), 0.05)
    assert 70000 < y["toplam_mm"] < 78000
    assert y["serit_sayisi"] * 2000 >= y["fireli_mm"]
