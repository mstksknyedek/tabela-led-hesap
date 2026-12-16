"""Program ayarları: LED modül kütüphanesi, trafolar, fiyatlar ve yerleşim kuralları.

Ayarlar kullanıcının bilgisayarında bir JSON dosyasında saklanır; dosya yoksa
buradaki varsayılanlar kullanılır. Python 3.8 (Windows 7) ile uyumlu tutulmuştur.
"""
from __future__ import annotations

import copy
import json
import os

UYGULAMA_ADI = "TabelaLED"

# Ölçüler mm, güç W, gerilim V, kablo mm.
# "kablo_mm": iki modül arasındaki fabrika kablosunun boyu (bir modülün bittiği
# yerden diğerinin başladığı yere kadar).
VARSAYILAN_AYARLAR = {
    "moduller": [
        {
            "kod": "buyuk",
            "ad": "Büyük LED",
            "aciklama": "Samsung 3'lü, 100 mA, 120 lm, IP67",
            "uzunluk_mm": 80.0,
            "genislik_mm": 20.0,
            "yukseklik_mm": 12.0,
            "kablo_mm": 90.0,
            "gerilim_v": 12.0,
            "guc_w": 1.2,
            "lumen": 120.0,
            "hat_basina_max": 20,
            "aralik_kat": 1.25,
            "sira_kat": 0.875,
            "isik_kat": 0.6,
            "renk": "#1f6feb",
        },
        {
            "kod": "mini",
            "ad": "Mini LED",
            "aciklama": "3'lü çip",
            "uzunluk_mm": 40.0,
            "genislik_mm": 15.0,
            "yukseklik_mm": 10.0,
            "kablo_mm": 50.0,
            "gerilim_v": 12.0,
            "guc_w": 0.8,
            "lumen": 0.0,
            "hat_basina_max": 25,
            "aralik_kat": 0.75,
            "sira_kat": 0.6,
            "isik_kat": 0.6,
            "renk": "#e8590c",
        },
    ],
    # Kutu harf kasa derinliği; LED aralığı (sıra boyunca) = derinlik x aralik_kat,
    # sıra aralığı (yan yana) = derinlik x sira_kat. Modülde "aralik_mm" /
    # "sira_aralik_mm" verilirse onlar kullanılır.
    "kasa_derinligi_mm": 80.0,
    # LED gövdesinin harf duvarına en az uzaklığı.
    "kenar_payi_mm": 10.0,
    # Mini LED gibi küçük modüller ince yerlere sığmak için duvara bu kadar yaklaşabilir.
    "dar_kenar_payi_mm": 2.0,
    # False: büyük LED sığan harfe mini LED konmaz (atölye kuralı).
    # True: büyük LED'in ışığının ulaşmadığı yerlere aynı harfte mini LED de konur.
    "karisik_harf": False,
    # Büyük LED bir harfin bu oranından azını aydınlatıyorsa harf mini LED ile de
    # denenir; mini belirgin şekilde daha iyiyse harf mini LED ile döşenir.
    "buyuk_led_en_az_aydinlik": 0.92,
    # Trafolar etiket gücünün en fazla bu oranında yüklenir.
    "trafo_yuk_orani": 0.70,
    "trafolar_w": [60, 100, 150, 200, 250, 300],
    "fiyatlar": {
        "para_birimi": "TL",
        "modul": {"buyuk": 0.0, "mini": 0.0},
        "trafo": {"60": 0.0, "100": 0.0, "150": 0.0, "200": 0.0, "250": 0.0, "300": 0.0},
        "kablo_metre": 0.0,
    },
    # Tabaka ebatları mm (en, boy). "ozel": kullanıcının eklediği ölçüler.
    "tabakalar": {
        "paslanmaz": {"ad": "Paslanmaz", "ebatlar": [[1000, 2000], [1250, 2000], [1500, 3000]], "ozel": []},
        "dekota": {"ad": "Dekota", "ebatlar": [[1500, 3000], [2000, 3000]], "ozel": []},
        "plexi": {"ad": "Plexi", "ebatlar": [[1350, 2000], [1500, 3000], [2000, 3000]], "ozel": []},
        "aluminyum": {"ad": "Alüminyum", "ebatlar": [[1350, 2000], [1500, 3000], [2000, 3000]], "ozel": []},
    },
    "tabaka": {
        # Kutu harfin iki yüzü ayrı tabakalardan kesilir.
        "on_kullan": True,
        "on_malzeme": "plexi",
        "arka_kullan": True,
        "arka_malzeme": "dekota",
        "kesim_payi_mm": 6.0,          # parçalar arası (freze/lazer payı)
        "kenar_payi_mm": 10.0,         # tabaka kenarından boşluk
    },
    "yanak": {
        "malzeme": "paslanmaz",
        "kivrim_payi_mm": 10.0,        # şerit genişliği = kasa derinliği + kıvrım payı
        "fire_orani": 0.05,
    },
}


def ayar_klasoru() -> str:
    taban = os.environ.get("APPDATA") or os.path.join(os.path.expanduser("~"), ".config")
    return os.path.join(taban, UYGULAMA_ADI)


def ayar_dosyasi() -> str:
    return os.path.join(ayar_klasoru(), "ayarlar.json")


def _birlestir(varsayilan, kayitli):
    """Kayıtlı ayarları varsayılanların üzerine yazar; yeni anahtarlar kaybolmaz."""
    if isinstance(varsayilan, dict) and isinstance(kayitli, dict):
        sonuc = copy.deepcopy(varsayilan)
        for k, v in kayitli.items():
            sonuc[k] = _birlestir(varsayilan.get(k), v) if k in varsayilan else v
        return sonuc
    return copy.deepcopy(kayitli)


def ayarlari_yukle(yol: str | None = None) -> dict:
    yol = yol or ayar_dosyasi()
    if os.path.exists(yol):
        try:
            with open(yol, "r", encoding="utf-8") as f:
                return _birlestir(VARSAYILAN_AYARLAR, json.load(f))
        except (OSError, ValueError):
            pass
    return copy.deepcopy(VARSAYILAN_AYARLAR)


def ayarlari_kaydet(ayarlar: dict, yol: str | None = None) -> None:
    yol = yol or ayar_dosyasi()
    os.makedirs(os.path.dirname(yol), exist_ok=True)
    with open(yol, "w", encoding="utf-8") as f:
        json.dump(ayarlar, f, ensure_ascii=False, indent=2)


def modul_bul(ayarlar: dict, kod: str) -> dict | None:
    for m in ayarlar["moduller"]:
        if m["kod"] == kod:
            return m
    return None
