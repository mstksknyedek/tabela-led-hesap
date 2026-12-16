"""Yerleşimden malzeme listesi: adet, güç, akım, hat sayısı, kablo, trafo ve maliyet."""
from __future__ import annotations

import math

from .config import modul_bul


def _hat_sirasi(moduller: list) -> list:
    """Bir parçadaki modülleri en yakın komşu sırasıyla dizer (kablo yolu)."""
    if not moduller:
        return []
    kalan = sorted(moduller, key=lambda m: (m.x, m.y))
    sira = [kalan.pop(0)]
    while kalan:
        son = sira[-1]
        j = min(range(len(kalan)), key=lambda k: (kalan[k].x - son.x) ** 2 + (kalan[k].y - son.y) ** 2)
        sira.append(kalan.pop(j))
    return sira


def hatlari_kur(moduller: list, ayarlar: dict) -> list:
    """Modülleri tipe göre hatlara (zincir) böler ve ek kablo ihtiyacını hesaplar.

    Dönüş: [{"kod", "adet", "guc_w", "ek_kablo_mm"}]
    """
    hatlar = []
    for kod in [m["kod"] for m in ayarlar["moduller"]]:
        tanim = modul_bul(ayarlar, kod)
        tip = [m for m in moduller if m.kod == kod]
        if not tip:
            continue
        # Fabrika kablosunun yettiği en uzun merkezden merkeze mesafe
        erisim = tanim["uzunluk_mm"] + tanim["kablo_mm"]
        en_fazla = max(1, int(tanim["hat_basina_max"]))
        hat = None
        onceki = None
        parcalar = sorted({m.parca for m in tip})
        for p in parcalar:
            for m in _hat_sirasi([x for x in tip if x.parca == p]):
                if hat is None or hat["adet"] >= en_fazla:
                    hat = {"kod": kod, "adet": 0, "guc_w": 0.0, "ek_kablo_mm": 0.0}
                    hatlar.append(hat)
                    onceki = None
                if onceki is not None:
                    d = math.hypot(m.x - onceki.x, m.y - onceki.y)
                    if d > erisim:
                        # Fazlası için ek kablo, %10 pay ile
                        hat["ek_kablo_mm"] += (d - erisim + tanim["uzunluk_mm"]) * 1.1
                hat["adet"] += 1
                hat["guc_w"] += tanim["guc_w"]
                onceki = m
    return hatlar


def trafo_sec(hatlar: list, ayarlar: dict) -> list:
    """Hatları trafolara dağıtır (her trafo en fazla yük oranında).

    Bir hat bölünmez. Dönüş: [{"guc_w": trafo etiketi, "yuk_w": bağlanan yük, "hat": n}]
    """
    oran = float(ayarlar["trafo_yuk_orani"])
    boylar = sorted(int(w) for w in ayarlar["trafolar_w"])
    if not boylar or not hatlar:
        return []
    kapasite = boylar[-1] * oran
    kutular = []
    for h in sorted(hatlar, key=lambda h: -h["guc_w"]):
        for k in kutular:
            if k["yuk_w"] + h["guc_w"] <= kapasite + 1e-9:
                k["yuk_w"] += h["guc_w"]
                k["hat"] += 1
                break
        else:
            kutular.append({"yuk_w": h["guc_w"], "hat": 1})
    sonuc = []
    for k in kutular:
        uygun = [b for b in boylar if b * oran >= k["yuk_w"] - 1e-9]
        sonuc.append({"guc_w": uygun[0] if uygun else boylar[-1], "yuk_w": k["yuk_w"], "hat": k["hat"]})
    sonuc.sort(key=lambda t: -t["guc_w"])
    return sonuc


def rapor_olustur(moduller: list, ayarlar: dict) -> dict:
    hatlar = hatlari_kur(moduller, ayarlar)
    trafolar = trafo_sec(hatlar, ayarlar)
    fiyat = ayarlar.get("fiyatlar", {})
    birim = fiyat.get("para_birimi", "TL")

    kalemler = []
    toplam_w = 0.0
    toplam_a = 0.0
    maliyet = 0.0
    fiyat_eksik = False
    for tanim in ayarlar["moduller"]:
        adet = sum(1 for m in moduller if m.kod == tanim["kod"])
        if adet == 0:
            continue
        w = adet * tanim["guc_w"]
        a = w / tanim["gerilim_v"]
        bf = float(fiyat.get("modul", {}).get(tanim["kod"], 0) or 0)
        fiyat_eksik |= bf <= 0
        kalemler.append({"ad": tanim["ad"], "adet": adet, "birim": "adet", "guc_w": w,
                         "akim_a": a, "birim_fiyat": bf, "tutar": adet * bf,
                         "hat": sum(1 for h in hatlar if h["kod"] == tanim["kod"])})
        toplam_w += w
        toplam_a += a
        maliyet += adet * bf

    trafo_adet = {}
    for t in trafolar:
        trafo_adet[t["guc_w"]] = trafo_adet.get(t["guc_w"], 0) + 1
    for g in sorted(trafo_adet, reverse=True):
        bf = float(fiyat.get("trafo", {}).get(str(g), 0) or 0)
        fiyat_eksik |= bf <= 0
        kalemler.append({"ad": "Trafo 12V %dW" % g, "adet": trafo_adet[g], "birim": "adet",
                         "guc_w": None, "akim_a": None, "birim_fiyat": bf,
                         "tutar": trafo_adet[g] * bf, "hat": None})
        maliyet += trafo_adet[g] * bf

    ek_kablo_m = sum(h["ek_kablo_mm"] for h in hatlar) / 1000.0
    if ek_kablo_m > 0.05:
        bf = float(fiyat.get("kablo_metre", 0) or 0)
        fiyat_eksik |= bf <= 0
        m = math.ceil(ek_kablo_m * 10) / 10
        kalemler.append({"ad": "Ek kablo", "adet": m, "birim": "m",
                         "guc_w": None, "akim_a": None, "birim_fiyat": bf, "tutar": m * bf,
                         "hat": None})
        maliyet += m * bf

    kurulu = sum(t["guc_w"] for t in trafolar)
    return {
        "kalemler": kalemler,
        "toplam_w": toplam_w,
        "toplam_a": toplam_a,
        "hat_sayisi": len(hatlar),
        "trafolar": trafolar,
        "trafo_toplam_w": kurulu,
        "trafo_doluluk": (toplam_w / kurulu) if kurulu else 0.0,
        "maliyet": maliyet,
        "para_birimi": birim,
        "fiyat_eksik": fiyat_eksik,
    }


def rapor_metni(rapor: dict, proje_adi: str, olcu: tuple) -> str:
    """WhatsApp/e-postaya yapıştırılabilir düz metin rapor."""
    s = ["%s  (%.0f x %.0f cm)" % (proje_adi, olcu[0] / 10, olcu[1] / 10), ""]
    for k in rapor["kalemler"]:
        adet = sayi(k["adet"], 1).replace(",0", "") + (" m" if k["birim"] == "m" else " adet")
        satir = "- %s: %s" % (k["ad"], adet)
        if k["guc_w"]:
            satir += "  (%s W)" % sayi(k["guc_w"], 1)
        s.append(satir)
    s.append("")
    s.append("Toplam güç: %s W  |  Toplam akım: %s A (12V)" % (sayi(rapor["toplam_w"], 1), sayi(rapor["toplam_a"], 2)))
    s.append("LED hattı: %d  |  Trafo doluluğu: %%%.0f" % (rapor["hat_sayisi"], rapor["trafo_doluluk"] * 100))
    if not rapor["fiyat_eksik"]:
        s.append("Malzeme maliyeti: %s %s" % (para(rapor["maliyet"]), rapor["para_birimi"]))
    return "\n".join(s)


def para(x: float) -> str:
    return "{:,.2f}".format(x).replace(",", "X").replace(".", ",").replace("X", ".")


def sayi(x: float, basamak: int) -> str:
    return ("%%.%df" % basamak % x).replace(".", ",")
