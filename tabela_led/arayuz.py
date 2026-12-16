"""Tabela Hesap - masaüstü arayüzü (Tkinter; Windows 7 ve 10 ile uyumlu).

Üç bölüm aynı pencerede, sekmelerle:
  LED Döşeme    : modül yerleşimi, güç, akım, trafo, hat ve maliyet
  Tabaka Dizimi : ön yüz ve arka taban parçalarının tabakaya dizilmesi
  Sac Yanak     : harf ve logoların yanak (kenar) uzunluğu, şerit ve tabaka ihtiyacı
Çizim alanında tekerlek yakınlaştırır, sürükleme kaydırır.
"""
from __future__ import annotations

import os
import sys
import threading
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from .config import ayarlari_kaydet, ayarlari_yukle, modul_bul
from .hesap import para, rapor_metni, rapor_olustur
from .svg_okuyucu import svg_oku
from .tabaka import (MALZEMELER, ebat_adi, ebatlari_karsilastir, en_ekonomik, malzeme_ebatlari,
                     tabaka_metni, yanak_hesapla, yanak_metni)
from .yerlesim import aydinlanmayan_alan, karanlik_parcalar, modul_araligi, sira_araligi, yerlestir

try:  # Sürükle-bırak desteği (yoksa program yine çalışır)
    from tkinterdnd2 import DND_FILES, TkinterDnD
except Exception:  # pragma: no cover
    DND_FILES = None
    TkinterDnD = None

SURUM = "1.1"

# ---------------------------------------------------------------- renkler
ARKA = "#eef1f6"
KART = "#ffffff"
KENAR = "#e2e8f0"
YAZI = "#0f172a"
SOLUK = "#64748b"
ACIK = "#94a3b8"
VURGU = "#2563eb"
VURGU_KOYU = "#1d4ed8"
VURGU_ACIK = "#eaf1ff"
BASLIK = "#0f172a"
BASLIK_IKINCI = "#1e293b"
BASLIK_HOVER = "#334155"
UYARI_ARKA = "#fff7ed"
UYARI_YAZI = "#9a3412"
YESIL = "#15803d"
TUVAL = "#f8fafc"
HARF_DOLGU = "#e2e8f0"
HARF_CIZGI = "#94a3b8"
YANAK_RENK = "#ea580c"
MALZEME_RENK = {  # dolgu, çizgi
    "paslanmaz": ("#cbd5e1", "#475569"),
    "dekota": ("#fde68a", "#b45309"),
    "plexi": ("#bfdbfe", "#2563eb"),
    "aluminyum": ("#e5e7eb", "#6b7280"),
}
BOLUM_ADI = {"on": "Ön Yüz", "arka": "Arka Taban"}


def tr(metin: str) -> str:
    """Ondalık noktayı Türkçe virgüle çevirir."""
    return metin.replace(".", ",")


def _font_ailesi(root) -> str:
    from tkinter import font
    aileler = set(font.families(root))
    for f in ("Segoe UI", "Tahoma", "DejaVu Sans", "Arial"):
        if f in aileler:
            return f
    return "TkDefaultFont"


def _sayi(metin, ad):
    try:
        return float(str(metin).strip().replace(",", "."))
    except ValueError:
        raise ValueError("%s bir sayı olmalı." % ad)


# ---------------------------------------------------------------- küçük bileşenler
class Dugme(tk.Label):
    """Düz, modern görünümlü düğme (Windows 7'de de aynı görünür)."""
    TURLER = {
        "birincil": (VURGU, "#ffffff", VURGU_KOYU),
        "ikincil": (KART, YAZI, "#f1f5f9"),
        "baslik": (BASLIK_IKINCI, "#e2e8f0", BASLIK_HOVER),
        "baslik_vurgu": (VURGU, "#ffffff", VURGU_KOYU),
        "link": (KART, VURGU, KART),
    }

    def __init__(self, ebeveyn, metin, komut=None, tur="ikincil", font=None, padx=14, pady=7, **kw):
        arka, yazi, hover = self.TURLER[tur]
        super().__init__(ebeveyn, text=metin, bg=arka, fg=yazi, font=font, padx=padx, pady=pady,
                         cursor="hand2", **kw)
        if tur == "ikincil":
            self.config(highlightthickness=1, highlightbackground=KENAR, highlightcolor=KENAR)
        self._renk = (arka, yazi, hover)
        self._komut = komut
        self._etkin = True
        self.bind("<Enter>", lambda e: self._etkin and self.config(bg=self._renk[2]))
        self.bind("<Leave>", lambda e: self.config(bg=self._renk[0]))
        self.bind("<ButtonRelease-1>", self._tik)

    def _tik(self, _e):
        if self._etkin and self._komut:
            self._komut()

    def etkin(self, evet, metin=None):
        self._etkin = evet
        self.config(fg=self._renk[1] if evet else "#c7d2fe" if self._renk[0] == VURGU else ACIK,
                    cursor="hand2" if evet else "arrow")
        if metin is not None:
            self.config(text=metin)


class KaydirmaliPanel(tk.Frame):
    """İçeriği uzun olunca dikey kayan panel (fare tekerleği ile)."""

    def __init__(self, ebeveyn, genislik, **kw):
        super().__init__(ebeveyn, bg=ARKA, width=genislik, **kw)
        self.pack_propagate(False)
        self.tuval = tk.Canvas(self, bg=ARKA, highlightthickness=0, width=genislik)
        self.cubuk = ttk.Scrollbar(self, orient="vertical", command=self.tuval.yview,
                                   style="Ince.Vertical.TScrollbar")
        self.ic = tk.Frame(self.tuval, bg=ARKA)
        self._pencere = self.tuval.create_window(0, 0, window=self.ic, anchor="nw")
        self.tuval.configure(yscrollcommand=self.cubuk.set)
        self.tuval.pack(side="left", fill="both", expand=True)
        self.cubuk.pack(side="right", fill="y", padx=(4, 0))
        self.ic.bind("<Configure>", lambda e: self.tuval.configure(scrollregion=self.tuval.bbox("all")))
        self.tuval.bind("<Configure>", lambda e: self.tuval.itemconfigure(self._pencere, width=e.width))
        self.bind("<Enter>", self._tekerlek_bagla)
        self.bind("<Leave>", self._tekerlek_coz)

    def _tekerlek_bagla(self, _e):
        self.bind_all("<MouseWheel>", self._tekerlek)
        self.bind_all("<Button-4>", lambda e: self._kay(-1))
        self.bind_all("<Button-5>", lambda e: self._kay(1))

    def _tekerlek_coz(self, _e):
        self.unbind_all("<MouseWheel>")
        self.unbind_all("<Button-4>")
        self.unbind_all("<Button-5>")

    def _tekerlek(self, e):
        self._kay(-1 if e.delta > 0 else 1)

    def _kay(self, yon):
        if self.tuval.yview() != (0.0, 1.0):
            self.tuval.yview_scroll(yon * 3, "units")

    def basa_don(self):
        self.tuval.yview_moveto(0)


# ---------------------------------------------------------------- uygulama
class Uygulama:
    def __init__(self, root, ilk_dosya=None):
        self.root = root
        self.ayarlar = ayarlari_yukle()
        self.cizim = None
        self.dosya = None
        # LED
        self.moduller, self.karanlik_alanlar, self.rapor = [], {}, None
        # Tabaka
        self.tbk_bolum = "on"
        self.tbk_secili = {"on": None, "arka": None}
        self.tbk_onbellek = {}
        # Yanak
        self.yanak = None
        self.yanak_secili = None
        self.yanak_parca = None
        self._yanak_zaman = None
        # görünüm
        self.mod = "led"
        self.olcek, self.ofset, self._surukle = 1.0, [0.0, 0.0], None
        self._sigdir_bekliyor = True
        self._is = None

        root.title("Tabela Hesap")
        root.geometry("1320x800")
        root.minsize(1100, 640)
        root.configure(bg=ARKA)
        if sys.platform.startswith("win"):
            try:
                root.state("zoomed")
            except tk.TclError:  # pragma: no cover
                pass
        self.F = _font_ailesi(root)
        self._stil()
        self._baslik()
        self._sekmeler()
        self._durum_cubugu()
        govde = tk.Frame(root, bg=ARKA)
        govde.pack(fill="both", expand=True, padx=14, pady=(12, 0))
        self.panel = KaydirmaliPanel(govde, 384)
        self.panel.pack(side="right", fill="y", padx=(12, 0))
        self._tuval(govde)
        self.sayfalar = {"led": self._led_sayfasi(), "tabaka": self._tabaka_sayfasi(),
                         "yanak": self._yanak_sayfasi()}
        self._yanak_yenile()
        self.mod_sec("led")
        if ilk_dosya:
            root.after(100, lambda: self.dosya_ac(ilk_dosya))

    # ================================================================ stil ve iskelet
    def _stil(self):
        s = ttk.Style(self.root)
        try:
            s.theme_use("clam")
        except tk.TclError:
            pass
        F = self.F
        s.configure(".", font=(F, 10), background=KART, foreground=YAZI)
        s.configure("TCheckbutton", background=KART, font=(F, 10), focuscolor=KART,
                    indicatorbackground="#ffffff", indicatorforeground="#ffffff", indicatormargin=(0, 0, 6, 0))
        s.map("TCheckbutton", background=[("active", KART)],
              indicatorbackground=[("selected", VURGU), ("!selected", "#ffffff")],
              indicatorforeground=[("selected", "#ffffff")])
        for tip in ("TEntry", "TCombobox"):
            s.configure(tip, fieldbackground="#ffffff", bordercolor="#cbd5e1", lightcolor="#ffffff",
                        darkcolor="#ffffff", padding=(6, 4), arrowcolor=SOLUK, background="#ffffff")
            s.map(tip, bordercolor=[("focus", VURGU)], lightcolor=[("focus", VURGU)])
        s.map("TCombobox", fieldbackground=[("readonly", "#ffffff")], selectbackground=[("readonly", "#ffffff")],
              selectforeground=[("readonly", YAZI)])
        s.configure("Treeview", rowheight=26, font=(F, 10), borderwidth=0, background="#ffffff",
                    fieldbackground="#ffffff")
        s.map("Treeview", background=[("selected", VURGU_ACIK)], foreground=[("selected", YAZI)])
        s.configure("Treeview.Heading", font=(F, 9, "bold"), foreground=SOLUK, background="#f8fafc",
                    borderwidth=0, relief="flat", padding=(6, 5))
        s.map("Treeview.Heading", background=[("active", "#f1f5f9")])
        s.layout("Treeview", [("Treeview.treearea", {"sticky": "nswe"})])
        s.configure("Ince.Vertical.TScrollbar", gripcount=0, background="#cbd5e1", troughcolor=ARKA,
                    bordercolor=ARKA, lightcolor="#cbd5e1", darkcolor="#cbd5e1", arrowsize=10, width=10)
        s.configure("Ilerleme.Horizontal.TProgressbar", background=VURGU, troughcolor="#e2e8f0",
                    bordercolor="#e2e8f0", lightcolor=VURGU, darkcolor=VURGU, thickness=6)
        s.configure("TNotebook", background=KART, borderwidth=0)
        s.configure("TNotebook.Tab", padding=(10, 5), font=(F, 9, "bold"))

    def _baslik(self):
        ust = tk.Frame(self.root, bg=BASLIK, height=60)
        ust.pack(fill="x")
        ust.pack_propagate(False)
        tk.Label(ust, text="TH", bg=VURGU, fg="#ffffff", font=(self.F, 12, "bold"), width=3, pady=4).pack(
            side="left", padx=(18, 10), pady=14)
        baslik = tk.Frame(ust, bg=BASLIK)
        baslik.pack(side="left")
        tk.Label(baslik, text="Tabela Hesap", bg=BASLIK, fg="#f8fafc", font=(self.F, 13, "bold")).pack(anchor="w")
        tk.Label(baslik, text="LED  ·  Tabaka  ·  Sac yanak", bg=BASLIK, fg=ACIK,
                 font=(self.F, 9)).pack(anchor="w")
        tk.Frame(ust, bg=BASLIK_HOVER, width=1).pack(side="left", fill="y", padx=18, pady=14)
        dosya = tk.Frame(ust, bg=BASLIK)
        dosya.pack(side="left")
        self.dosya_etiketi = tk.Label(dosya, text="Dosya açılmadı", bg=BASLIK, fg="#e2e8f0",
                                      font=(self.F, 10, "bold"))
        self.dosya_etiketi.pack(anchor="w")
        self.dosya_bilgi = tk.Label(dosya, text="SVG dosyasını pencereye sürükleyin", bg=BASLIK, fg=ACIK,
                                    font=(self.F, 9))
        self.dosya_bilgi.pack(anchor="w")
        Dugme(ust, "Raporu kopyala", self.kopyala, tur="baslik", font=(self.F, 10)).pack(
            side="right", padx=(6, 18), pady=14)
        Dugme(ust, "Ayarlar", self.ayarlar_penceresi, tur="baslik", font=(self.F, 10)).pack(
            side="right", padx=6, pady=14)
        Dugme(ust, "SVG Aç", self.dosya_sec, tur="baslik_vurgu", font=(self.F, 10, "bold")).pack(
            side="right", padx=6, pady=14)

    def _sekmeler(self):
        cubuk = tk.Frame(self.root, bg=KART)
        cubuk.pack(fill="x")
        tk.Frame(self.root, bg=KENAR, height=1).pack(fill="x")
        self._sekme = {}
        for kod, ad in (("led", "LED Döşeme"), ("tabaka", "Tabaka Dizimi"), ("yanak", "Sac Yanak")):
            kutu = tk.Frame(cubuk, bg=KART)
            kutu.pack(side="left", padx=(14 if kod == "led" else 0, 0))
            et = tk.Label(kutu, text=ad, bg=KART, fg=SOLUK, font=(self.F, 10, "bold"), padx=16, pady=10,
                          cursor="hand2")
            et.pack()
            cizgi = tk.Frame(kutu, bg=KART, height=3)
            cizgi.pack(fill="x")
            et.bind("<ButtonRelease-1>", lambda e, k=kod: self.mod_sec(k))
            self._sekme[kod] = (et, cizgi)
        Dugme(cubuk, "Ekrana sığdır", self.sigdir, tur="link", font=(self.F, 9, "bold")).pack(
            side="right", padx=14)

    def _tuval(self, ebeveyn):
        cerceve = tk.Frame(ebeveyn, bg=KENAR)
        cerceve.pack(side="left", fill="both", expand=True)
        self.tuval = tk.Canvas(cerceve, bg=TUVAL, highlightthickness=0)
        self.tuval.pack(fill="both", expand=True, padx=1, pady=1)
        self.tuval.bind("<Configure>", lambda e: self.ciz(sigdir=self._sigdir_bekliyor))
        self.tuval.bind("<ButtonPress-1>", self._surukle_basla)
        self.tuval.bind("<B1-Motion>", self._surukle_devam)
        self.tuval.bind("<MouseWheel>", self._tekerlek)
        self.tuval.bind("<Button-4>", lambda e: self._yakinlas(e, 1.2))
        self.tuval.bind("<Button-5>", lambda e: self._yakinlas(e, 1 / 1.2))
        if DND_FILES:
            for w in (self.tuval, self.root):
                w.drop_target_register(DND_FILES)
                w.dnd_bind("<<Drop>>", self._birakildi)

    def _durum_cubugu(self):
        alt = tk.Frame(self.root, bg=ARKA)
        alt.pack(side="bottom", fill="x", padx=14, pady=(6, 8))
        tk.Label(alt, text="v" + SURUM, bg=ARKA, fg=ACIK, font=(self.F, 9)).pack(side="right")
        self.ilerleme = ttk.Progressbar(alt, style="Ilerleme.Horizontal.TProgressbar", length=180,
                                        mode="determinate")
        self.durum = tk.Label(alt, text="Hazır", bg=ARKA, fg=SOLUK, anchor="w", font=(self.F, 9))
        self.durum.pack(side="left")

    # ---------- panel yardımcıları
    def _onay_resimleri(self):
        """İşaret kutusu resimleri (bos, dolu), 16 px."""
        if getattr(self, "_onay_img", None):
            return self._onay_img
        bos = tk.PhotoImage(width=16, height=16)
        dolu = tk.PhotoImage(width=16, height=16)
        bos.put("#ffffff", to=(0, 0, 16, 16))
        for x0, y0, x1, y1 in ((0, 0, 16, 1), (0, 15, 16, 16), (0, 0, 1, 16), (15, 0, 16, 16)):
            bos.put("#94a3b8", to=(x0, y0, x1, y1))
        dolu.put(VURGU, to=(0, 0, 16, 16))
        for x, y in ((4, 8), (5, 9), (6, 10), (7, 9), (8, 8), (9, 7), (10, 6), (11, 5)):
            dolu.put("#ffffff", to=(x, y, x + 2, y + 2))
        self._onay_img = (bos, dolu)
        return self._onay_img

    def _onay(self, ebeveyn, metin, var=None, komut=None):
        bos, dolu = self._onay_resimleri()
        kw = {"variable": var} if var is not None else {}
        return tk.Checkbutton(ebeveyn, text="  " + metin, image=bos, selectimage=dolu, compound="left",
                              indicatoron=False, bd=0, relief="flat", offrelief="flat", overrelief="flat",
                              bg=KART, activebackground=KART, selectcolor=KART, fg=YAZI, activeforeground=YAZI,
                              highlightthickness=0, font=(self.F, 10), cursor="hand2", command=komut, **kw)

    def _kart(self, ebeveyn, baslik):
        dis = tk.Frame(ebeveyn, bg=KENAR)
        dis.pack(fill="x", pady=(0, 10))
        ic = tk.Frame(dis, bg=KART, padx=16, pady=12)
        ic.pack(fill="both", padx=1, pady=1)
        tk.Label(ic, text=baslik.upper(), bg=KART, fg=SOLUK, font=(self.F, 8, "bold")).pack(anchor="w", pady=(0, 8))
        return ic

    def _giris(self, ebeveyn, etiket, var, birim, satir, sutun, genislik=7):
        kutu = tk.Frame(ebeveyn, bg=KART)
        kutu.grid(row=satir, column=sutun, sticky="ew", padx=(0 if sutun == 0 else 10, 0), pady=(0, 8))
        tk.Label(kutu, text=etiket, bg=KART, fg=SOLUK, font=(self.F, 9)).pack(anchor="w")
        alt = tk.Frame(kutu, bg=KART)
        alt.pack(fill="x")
        ttk.Entry(alt, textvariable=var, width=genislik, justify="right").pack(side="left", fill="x", expand=True)
        tk.Label(alt, text=birim, bg=KART, fg=ACIK, font=(self.F, 9), width=3, anchor="w").pack(
            side="left", padx=(4, 0))
        return kutu

    def _kpi(self, ebeveyn, etiket, satir, sutun):
        kutu = tk.Frame(ebeveyn, bg="#f8fafc", padx=10, pady=7, highlightthickness=1,
                        highlightbackground="#eef2f7")
        kutu.grid(row=satir, column=sutun, sticky="nsew", padx=(0 if sutun == 0 else 6, 0), pady=(0, 6))
        tk.Label(kutu, text=etiket, bg="#f8fafc", fg=SOLUK, font=(self.F, 8)).pack(anchor="w")
        deger = tk.Label(kutu, text="—", bg="#f8fafc", fg=YAZI, font=(self.F, 14, "bold"))
        deger.pack(anchor="w")
        return deger

    def _uyari_kutusu(self, ebeveyn):
        return tk.Label(ebeveyn, text="", bg=UYARI_ARKA, fg=UYARI_YAZI, justify="left", anchor="w",
                        wraplength=330, font=(self.F, 9), padx=12, pady=8)

    def _uyari_goster(self, et, satirlar):
        if satirlar:
            et.config(text="\n".join("•  " + s for s in satirlar))
            if not et.winfo_ismapped():
                et.pack(fill="x", pady=(0, 10))
        else:
            et.pack_forget()

    def _tablo(self, ebeveyn, sutunlar, yukseklik):
        """sutunlar: [(kod, başlık, genişlik, hizalama)]; ilk sütun ağaç sütunudur."""
        cerceve = tk.Frame(ebeveyn, bg=KENAR)
        cerceve.pack(fill="x")
        t = ttk.Treeview(cerceve, columns=[s[0] for s in sutunlar[1:]], height=yukseklik, selectmode="browse")
        for i, (kod, baslik, gen, hiza) in enumerate(sutunlar):
            sid = "#0" if i == 0 else kod
            t.heading(sid, text=baslik, anchor=hiza)
            t.column(sid, width=gen, minwidth=40, anchor=hiza, stretch=(i == 0))
        t.tag_configure("oneri", foreground=YESIL, font=(self.F, 10, "bold"))
        t.tag_configure("cift", background="#fafbfd")
        t.pack(fill="x", padx=1, pady=1)
        return t

    def _ayrac(self, ebeveyn):
        tk.Frame(ebeveyn, bg=KENAR, height=1).pack(fill="x", pady=10)

    # ================================================================ sekmeler
    def mod_sec(self, mod):
        self.mod = mod
        for kod, (et, cizgi) in self._sekme.items():
            et.config(fg=VURGU if kod == mod else SOLUK)
            cizgi.config(bg=VURGU if kod == mod else KART)
        for kod, sayfa in self.sayfalar.items():
            if kod == mod:
                sayfa.pack(fill="x")
            else:
                sayfa.pack_forget()
        self.panel.basa_don()
        self._durum_yaz()
        self.ciz(sigdir=True)

    # ================================================================ LED sayfası
    def _led_sayfasi(self):
        sayfa = tk.Frame(self.panel.ic, bg=ARKA)
        k = self._kart(sayfa, "LED modülleri")
        self.secili = {}
        for m in self.ayarlar["moduller"]:
            satir = tk.Frame(k, bg=KART)
            satir.pack(fill="x", pady=2)
            tk.Frame(satir, bg=m["renk"], width=10, height=10).pack(side="left", padx=(0, 8))
            v = tk.BooleanVar(value=True)
            self.secili[m["kod"]] = v
            self._onay(satir, m["ad"], v).pack(side="left")
            tk.Label(satir, text=tr("%g×%g mm  ·  %g W" % (m["uzunluk_mm"], m["genislik_mm"], m["guc_w"])),
                     bg=KART, fg=SOLUK, font=(self.F, 9)).pack(side="right")
        self._ayrac(k)
        self.karisik = tk.BooleanVar(value=bool(self.ayarlar.get("karisik_harf", False)))
        self._onay(k, "Büyük LED'li harfe de mini LED ekle", self.karisik).pack(anchor="w")
        tk.Label(k, text="Kapalıyken bir kelimedeki harfler tek tip LED alır.", bg=KART, fg=ACIK,
                 font=(self.F, 9)).pack(anchor="w", pady=(2, 0))

        k = self._kart(sayfa, "Kurallar")
        self.derinlik = tk.StringVar(value="%g" % self.ayarlar["kasa_derinligi_mm"])
        self.kenar = tk.StringVar(value="%g" % self.ayarlar["kenar_payi_mm"])
        self.aralik, self.sira = tk.StringVar(), tk.StringVar()
        self._araliklari_doldur()
        izgara = tk.Frame(k, bg=KART)
        izgara.pack(fill="x")
        self._giris(izgara, "Kasa derinliği", self.derinlik, "mm", 0, 0)
        self._giris(izgara, "Kenar payı", self.kenar, "mm", 0, 1)
        self._giris(izgara, "LED aralığı", self.aralik, "mm", 1, 0)
        self._giris(izgara, "Sıra aralığı", self.sira, "mm", 1, 1)
        izgara.columnconfigure(0, weight=1, uniform="g")
        izgara.columnconfigure(1, weight=1, uniform="g")
        self.derinlik.trace_add("write", lambda *_: self._derinlik_degisti())

        self.hesapla_btn = Dugme(sayfa, "LED HESAPLA", self.hesapla, tur="birincil",
                                 font=(self.F, 11, "bold"), pady=11)
        self.hesapla_btn.pack(fill="x", pady=(0, 10))

        k = self._kart(sayfa, "Sonuç")
        kpi = tk.Frame(k, bg=KART)
        kpi.pack(fill="x", pady=(0, 6))
        self.ozet = {"w": self._kpi(kpi, "Toplam güç", 0, 0), "a": self._kpi(kpi, "Toplam akım (12 V)", 0, 1),
                     "hat": self._kpi(kpi, "LED hattı", 1, 0), "trafo": self._kpi(kpi, "Trafo doluluğu", 1, 1)}
        kpi.columnconfigure(0, weight=1, uniform="k")
        kpi.columnconfigure(1, weight=1, uniform="k")
        self.tablo = self._tablo(k, [("kalem", "Kalem", 150, "w"), ("adet", "Adet", 70, "e"),
                                     ("guc", "Güç", 80, "e")], 4)
        satir = tk.Frame(k, bg=KART)
        satir.pack(fill="x", pady=(10, 0))
        tk.Label(satir, text="Malzeme maliyeti", bg=KART, fg=SOLUK, font=(self.F, 9)).pack(side="left")
        self.maliyet = tk.Label(satir, text="—", bg=KART, fg=YAZI, font=(self.F, 13, "bold"))
        self.maliyet.pack(side="right")
        self.led_uyari = self._uyari_kutusu(sayfa)
        return sayfa

    # ================================================================ Tabaka sayfası
    def _tabaka_sayfasi(self):
        sayfa = tk.Frame(self.panel.ic, bg=ARKA)
        tb = self.ayarlar["tabaka"]
        adlar = [self.ayarlar["tabakalar"][m]["ad"] for m in MALZEMELER]
        self._malzeme_kodu = {self.ayarlar["tabakalar"][m]["ad"]: m for m in MALZEMELER}
        self.tbk_kullan = {"on": tk.BooleanVar(value=tb["on_kullan"]), "arka": tk.BooleanVar(value=tb["arka_kullan"])}
        self.tbk_malzeme = {b: tk.StringVar(value=self.ayarlar["tabakalar"][tb[b + "_malzeme"]]["ad"])
                            for b in ("on", "arka")}

        # İki bölüm: Ön Yüz / Arka Taban
        secici = tk.Frame(sayfa, bg=KENAR)
        secici.pack(fill="x", pady=(0, 10))
        ic = tk.Frame(secici, bg="#f1f5f9")
        ic.pack(fill="x", padx=1, pady=1)
        self._bolum_dugme = {}
        for b in ("on", "arka"):
            d = tk.Label(ic, text=BOLUM_ADI[b], bg="#f1f5f9", fg=SOLUK, font=(self.F, 10, "bold"), pady=8,
                         cursor="hand2")
            d.pack(side="left", fill="x", expand=True, padx=3, pady=3)
            d.bind("<ButtonRelease-1>", lambda e, bb=b: self.bolum_sec(bb))
            self._bolum_dugme[b] = d

        k = self._kart(sayfa, "Malzeme ve tabaka ebadı")
        ust = tk.Frame(k, bg=KART)
        ust.pack(fill="x", pady=(0, 8))
        self.tbk_kullan_kutu = self._onay(ust, "Bu yüzü hesapla", komut=self._tbk_kullan_degisti)
        self.tbk_kullan_kutu.pack(side="left")
        self.tbk_malzeme_kutu = ttk.Combobox(ust, values=adlar, state="readonly", width=12)
        self.tbk_malzeme_kutu.pack(side="right")
        self.tbk_malzeme_kutu.bind("<<ComboboxSelected>>", lambda e: self._tbk_malzeme_degisti())
        self.tbk_tablo = self._tablo(k, [("ebat", "Ebat", 190, "w"), ("adet", "Tabaka", 60, "e"),
                                         ("fire", "Fire", 60, "e")], 3)
        self.tbk_tablo.bind("<<TreeviewSelect>>", lambda e: self._tbk_ebat_secildi())
        tk.Label(k, text="Öneri: en az malzeme kullanan ebat. Satıra tıklayınca o ebadın dizimi görünür.", bg=KART,
                 fg=ACIK, font=(self.F, 8), wraplength=330, justify="left").pack(anchor="w", pady=(4, 0))
        self._ozel_olcu_satiri(k, lambda: self._malzeme_kodu[self.tbk_malzeme[self.tbk_bolum].get()],
                               self._tbk_tablo_doldur, lambda: self._tbk_secili_ebat())

        k = self._kart(sayfa, "Kesim")
        self.kesim_payi = tk.StringVar(value="%g" % tb["kesim_payi_mm"])
        self.tbk_kenar = tk.StringVar(value="%g" % tb["kenar_payi_mm"])
        izgara = tk.Frame(k, bg=KART)
        izgara.pack(fill="x")
        self._giris(izgara, "Parça arası kesim payı", self.kesim_payi, "mm", 0, 0)
        self._giris(izgara, "Tabaka kenar payı", self.tbk_kenar, "mm", 0, 1)
        izgara.columnconfigure(0, weight=1, uniform="g")
        izgara.columnconfigure(1, weight=1, uniform="g")
        for v in (self.kesim_payi, self.tbk_kenar):
            v.trace_add("write", lambda *_: self._tbk_tablo_doldur())

        self.tbk_btn = Dugme(sayfa, "TABAKAYA DİZ", self.tabaka_hesapla, tur="birincil",
                             font=(self.F, 11, "bold"), pady=11)
        self.tbk_btn.pack(fill="x", pady=(0, 10))

        k = self._kart(sayfa, "Özet")
        self.tbk_ozet = {}
        for b in ("on", "arka"):
            satir = tk.Frame(k, bg=KART)
            satir.pack(fill="x", pady=(0, 10))
            renk = tk.Frame(satir, bg=KART, width=4)
            renk.pack(side="left", fill="y", padx=(0, 10))
            yazi = tk.Frame(satir, bg=KART)
            yazi.pack(side="left", fill="x", expand=True)
            baslik = tk.Label(yazi, text=BOLUM_ADI[b], bg=KART, fg=SOLUK, font=(self.F, 9))
            baslik.pack(anchor="w")
            deger = tk.Label(yazi, text="—", bg=KART, fg=YAZI, font=(self.F, 12, "bold"))
            deger.pack(anchor="w")
            detay = tk.Label(yazi, text="", bg=KART, fg=SOLUK, font=(self.F, 9), justify="left")
            detay.pack(anchor="w")
            self.tbk_ozet[b] = (renk, baslik, deger, detay)
        self.tbk_alan = tk.Label(k, text="", bg=KART, fg=SOLUK, font=(self.F, 9))
        self.tbk_alan.pack(anchor="w")
        self.tbk_uyari = self._uyari_kutusu(sayfa)
        self.bolum_sec("on", ciz=False)
        return sayfa

    def _ozel_olcu_satiri(self, ebeveyn, malzeme_fn, yenile_fn, secili_fn):
        self._ayrac(ebeveyn)
        tk.Label(ebeveyn, text="Özel ölçü (en × boy)", bg=KART, fg=SOLUK, font=(self.F, 9)).pack(anchor="w")
        satir = tk.Frame(ebeveyn, bg=KART)
        satir.pack(fill="x", pady=(3, 0))
        en, boy = tk.StringVar(), tk.StringVar()
        ttk.Entry(satir, textvariable=en, width=6, justify="right").pack(side="left")
        tk.Label(satir, text="×", bg=KART, fg=SOLUK).pack(side="left", padx=4)
        ttk.Entry(satir, textvariable=boy, width=6, justify="right").pack(side="left")
        tk.Label(satir, text="cm", bg=KART, fg=ACIK, font=(self.F, 9)).pack(side="left", padx=(4, 0))

        def ekle():
            try:
                w, h = _sayi(en.get(), "En") * 10, _sayi(boy.get(), "Boy") * 10
                if w <= 0 or h <= 0:
                    raise ValueError("Ölçü sıfırdan büyük olmalı.")
            except ValueError as hata:
                messagebox.showerror("Özel ölçü", str(hata))
                return
            t = self.ayarlar["tabakalar"][malzeme_fn()]
            yeni = [min(w, h), max(w, h)]
            if yeni not in [[float(x[0]), float(x[1])] for x in t["ebatlar"] + t.get("ozel", [])]:
                t.setdefault("ozel", []).append(yeni)
                ayarlari_kaydet(self.ayarlar)
            en.set("")
            boy.set("")
            yenile_fn()

        def sil():
            e = secili_fn()
            if not e or not e[2]:
                messagebox.showinfo("Özel ölçü", "Silmek için listeden bir özel ölçü seçin.")
                return
            t = self.ayarlar["tabakalar"][malzeme_fn()]
            t["ozel"] = [x for x in t.get("ozel", []) if [float(x[0]), float(x[1])] != [e[0], e[1]]]
            ayarlari_kaydet(self.ayarlar)
            yenile_fn()

        Dugme(satir, "Sil", sil, tur="ikincil", font=(self.F, 9), padx=10, pady=3).pack(side="right")
        Dugme(satir, "+ Ekle", ekle, tur="ikincil", font=(self.F, 9, "bold"), padx=10, pady=3).pack(
            side="right", padx=(0, 6))

    def bolum_sec(self, b, ciz=True):
        self.tbk_bolum = b
        for k, d in self._bolum_dugme.items():
            d.config(bg=KART if k == b else "#f1f5f9", fg=VURGU if k == b else SOLUK)
        self.tbk_kullan_kutu.config(variable=self.tbk_kullan[b])
        self.tbk_malzeme_kutu.config(textvariable=self.tbk_malzeme[b])
        self._tbk_tablo_doldur()
        if ciz:
            self._durum_yaz()
            self.ciz(sigdir=True)

    def _tbk_kullan_degisti(self):
        self._tbk_ozet_yaz()
        self.ciz(sigdir=True)

    def _tbk_ayar(self):
        return _sayi(self.kesim_payi.get(), "Kesim payı"), _sayi(self.tbk_kenar.get(), "Tabaka kenar payı")

    def _tbk_ebatlar(self, b):
        return malzeme_ebatlari(self.ayarlar, self._malzeme_kodu[self.tbk_malzeme[b].get()])

    def _tbk_sonuc(self, ebat):
        if ebat is None:
            return None
        try:
            kesim, kenar = self._tbk_ayar()
        except ValueError:
            return None
        return self.tbk_onbellek.get((max(ebat[0], ebat[1]), min(ebat[0], ebat[1]), kesim, kenar))

    def _tbk_sonuclar(self, b):
        return [self._tbk_sonuc(e) for e in self._tbk_ebatlar(b)]

    def _tbk_secili_ebat(self, b=None):
        b = b or self.tbk_bolum
        ebatlar = self._tbk_ebatlar(b)
        i = self.tbk_secili.get(b)
        return ebatlar[i] if i is not None and i < len(ebatlar) else None

    def _tbk_oneri(self, b):
        sonuclar = self._tbk_sonuclar(b)
        if not self.cizim or not sonuclar or any(s is None for s in sonuclar):
            return None
        return en_ekonomik(sonuclar)

    def _tbk_tablo_doldur(self):
        b = self.tbk_bolum
        t = self.tbk_tablo
        t.delete(*t.get_children())
        ebatlar = self._tbk_ebatlar(b)
        oneri = self._tbk_oneri(b)
        for i, (e, s) in enumerate(zip(ebatlar, self._tbk_sonuclar(b))):
            ad = ebat_adi(e[:2]) + ("  özel" if e[2] else "")
            if s is None or not self.cizim:
                degerler = ("—", "—")
            elif s.adet == 0:
                degerler = ("sığmıyor", "")
            else:
                degerler = ("%d%s" % (s.adet, " *" if s.sigmayan else ""), "%%%.0f" % (s.fire_orani * 100))
            etiket = ["oneri"] if i == oneri else (["cift"] if i % 2 else [])
            t.insert("", "end", iid=str(i), text=ad + ("  · öneri" if i == oneri else ""), values=degerler,
                     tags=etiket)
        t.configure(height=max(3, len(ebatlar)))
        i = self.tbk_secili.get(b)
        if i is not None and i < len(ebatlar):
            t.selection_set(str(i))
        self._tbk_ozet_yaz()

    def _tbk_malzeme_degisti(self):
        b = self.tbk_bolum
        self.ayarlar["tabaka"][b + "_malzeme"] = self._malzeme_kodu[self.tbk_malzeme[b].get()]
        ayarlari_kaydet(self.ayarlar)
        self.tbk_secili[b] = self._tbk_oneri(b)
        self._tbk_tablo_doldur()
        self.ciz(sigdir=True)

    def _tbk_ebat_secildi(self):
        sec = self.tbk_tablo.selection()
        if not sec:
            return
        i = int(sec[0])
        if self.tbk_secili.get(self.tbk_bolum) != i:
            self.tbk_secili[self.tbk_bolum] = i
            self._tbk_ozet_yaz()
            self.ciz(sigdir=True)

    def _tbk_ozet_yaz(self):
        uyarilar, alan = [], None
        for b in ("on", "arka"):
            renk, baslik, deger, detay = self.tbk_ozet[b]
            kod = self._malzeme_kodu[self.tbk_malzeme[b].get()]
            renk.config(bg=MALZEME_RENK[kod][1])
            baslik.config(text="%s  ·  %s" % (BOLUM_ADI[b], self.tbk_malzeme[b].get()))
            e = self._tbk_secili_ebat(b)
            s = self._tbk_sonuc(e)
            if not self.tbk_kullan[b].get():
                deger.config(text="Hesaplanmayacak", fg=ACIK)
                detay.config(text="")
                continue
            if s is None:
                deger.config(text="—", fg=YAZI)
                detay.config(text="")
                continue
            alan = s.parca_alani
            deger.config(text="%d tabaka  ·  %s" % (s.adet, ebat_adi(e[:2])), fg=YAZI)
            detay.config(text=tr("Fire %%%.0f  ·  son tabakada %.2f m boy kullanıldı"
                                 % (s.fire_orani * 100, s.son_tabaka_boy / 1000.0)))
            if s.sigmayan:
                uyarilar.append("%s: %d parça %s tabakaya sığmıyor; daha büyük ebat seçin."
                                % (BOLUM_ADI[b], len(s.sigmayan), ebat_adi(e[:2])))
            if s.bolunen:
                uyarilar.append("%s: %d parça tabakadan uzun; %s parçaya bölünüp eklemeli kesilecek."
                                % (BOLUM_ADI[b], len(s.bolunen), " + ".join(str(v) for v in s.bolunen.values())))
        self.tbk_alan.config(text=tr("Parçaların toplam alanı: %.2f m²" % (alan / 1e6)) if alan else "")
        self._uyari_goster(self.tbk_uyari, uyarilar)

    def tabaka_hesapla(self):
        if self._is or not self._dosya_var():
            return
        try:
            kesim, kenar = self._tbk_ayar()
        except ValueError as h:
            messagebox.showerror("Tabaka", str(h))
            return
        tb = self.ayarlar["tabaka"]
        tb.update({"kesim_payi_mm": kesim, "kenar_payi_mm": kenar,
                   "on_kullan": bool(self.tbk_kullan["on"].get()), "arka_kullan": bool(self.tbk_kullan["arka"].get())})
        ayarlari_kaydet(self.ayarlar)
        ebatlar, gorulen = [], set()
        for b in ("on", "arka"):
            if self.tbk_kullan[b].get():
                for e in self._tbk_ebatlar(b):
                    k = (max(e[0], e[1]), min(e[0], e[1]))
                    if k not in gorulen:
                        gorulen.add(k)
                        ebatlar.append(e)
        if not ebatlar:
            messagebox.showinfo("Tabaka", "Ön yüz ya da arka taban için 'Bu yüzü hesapla' seçin.")
            return
        parcalar = list(self.cizim.parcalar)
        onbellek = self.tbk_onbellek
        durum = {"n": 0, "top": len(ebatlar)}

        def is_():
            ebatlari_karsilastir(parcalar, ebatlar, kesim, kenar, onbellek,
                                 ilerleme=lambda n, top: durum.update(n=n))

        def bitti(_sonuc):
            for b in ("on", "arka"):
                self.tbk_secili[b] = self._tbk_oneri(b)
            self._tbk_tablo_doldur()
            self.ciz(sigdir=True)
            self._durum_yaz()

        self._is_baslat(is_, bitti, self.tbk_btn, "TABAKAYA DİZ",
                        lambda: "Diziliyor...  %d / %d ebat" % (durum["n"], durum["top"]),
                        lambda: (durum["n"], durum["top"]))

    # ================================================================ Yanak sayfası
    def _yanak_sayfasi(self):
        sayfa = tk.Frame(self.panel.ic, bg=ARKA)
        yk = self.ayarlar["yanak"]
        adlar = [self.ayarlar["tabakalar"][m]["ad"] for m in MALZEMELER]
        k = self._kart(sayfa, "Yanak malzemesi")
        ust = tk.Frame(k, bg=KART)
        ust.pack(fill="x", pady=(0, 8))
        tk.Label(ust, text="Malzeme", bg=KART, fg=YAZI, font=(self.F, 10)).pack(side="left")
        self.yanak_malzeme = tk.StringVar(value=self.ayarlar["tabakalar"][yk["malzeme"]]["ad"])
        kutu = ttk.Combobox(ust, values=adlar, state="readonly", width=12, textvariable=self.yanak_malzeme)
        kutu.pack(side="right")
        kutu.bind("<<ComboboxSelected>>", lambda e: self._yanak_malzeme_degisti())
        self.yanak_tablo = self._tablo(k, [("ebat", "Ebat", 170, "w"), ("serit", "Şerit/tbk", 75, "e"),
                                           ("tabaka", "Tabaka", 60, "e")], 3)
        self.yanak_tablo.bind("<<TreeviewSelect>>", lambda e: self._yanak_ebat_secildi())
        self._ozel_olcu_satiri(k, lambda: self._malzeme_kodu[self.yanak_malzeme.get()],
                               self._yanak_yenile, self._yanak_secili_ebat)

        k = self._kart(sayfa, "Şerit")
        self.kivrim = tk.StringVar(value="%g" % yk["kivrim_payi_mm"])
        self.yanak_fire = tk.StringVar(value="%g" % (yk["fire_orani"] * 100))
        izgara = tk.Frame(k, bg=KART)
        izgara.pack(fill="x")
        self._giris(izgara, "Kasa derinliği", self.derinlik, "mm", 0, 0)
        self._giris(izgara, "Kıvrım payı", self.kivrim, "mm", 0, 1)
        self._giris(izgara, "Fire payı", self.yanak_fire, "%", 1, 0)
        izgara.columnconfigure(0, weight=1, uniform="g")
        izgara.columnconfigure(1, weight=1, uniform="g")
        self.serit_etiket = tk.Label(k, text="", bg=KART, fg=SOLUK, font=(self.F, 9))
        self.serit_etiket.pack(anchor="w")
        for v in (self.kivrim, self.yanak_fire):
            v.trace_add("write", lambda *_: self._yanak_yenile_gecikmeli())

        k = self._kart(sayfa, "Sonuç")
        kpi = tk.Frame(k, bg=KART)
        kpi.pack(fill="x", pady=(0, 6))
        self.yanak_kpi = {"toplam": self._kpi(kpi, "Toplam yanak", 0, 0), "serit": self._kpi(kpi, "Şerit", 0, 1),
                          "ek": self._kpi(kpi, "Ek yeri", 1, 0), "tabaka": self._kpi(kpi, "Tabaka", 1, 1)}
        kpi.columnconfigure(0, weight=1, uniform="k")
        kpi.columnconfigure(1, weight=1, uniform="k")
        self.yanak_detay = tk.Label(k, text="", bg=KART, fg=SOLUK, font=(self.F, 9), justify="left")
        self.yanak_detay.pack(anchor="w", pady=(0, 8))
        self.yanak_parca_tablo = self._tablo(k, [("parca", "Parça", 70, "w"), ("dis", "Dış", 80, "e"),
                                                 ("ic", "İç", 70, "e"), ("top", "Toplam", 80, "e")], 6)
        self.yanak_parca_tablo.bind("<<TreeviewSelect>>", lambda e: self._yanak_parca_secildi())
        tk.Label(k, text="Satıra tıklayınca parça çizimde işaretlenir.", bg=KART, fg=ACIK,
                 font=(self.F, 8)).pack(anchor="w", pady=(4, 0))
        return sayfa

    def _yanak_ebatlar(self):
        return malzeme_ebatlari(self.ayarlar, self._malzeme_kodu[self.yanak_malzeme.get()])

    def _yanak_secili_ebat(self):
        e = self._yanak_ebatlar()
        return e[self.yanak_secili] if self.yanak_secili is not None and self.yanak_secili < len(e) else None

    def _yanak_malzeme_degisti(self):
        self.ayarlar["yanak"]["malzeme"] = self._malzeme_kodu[self.yanak_malzeme.get()]
        ayarlari_kaydet(self.ayarlar)
        self.yanak_secili = None
        self._yanak_yenile()

    def _yanak_ebat_secildi(self):
        sec = self.yanak_tablo.selection()
        if sec and int(sec[0]) != self.yanak_secili:
            self.yanak_secili = int(sec[0])
            self._yanak_yenile()

    def _yanak_parca_secildi(self):
        sec = self.yanak_parca_tablo.selection()
        self.yanak_parca = int(sec[0]) if sec else None
        if self.mod == "yanak":
            self.ciz()

    def _yanak_yenile_gecikmeli(self):
        if self._yanak_zaman:
            self.root.after_cancel(self._yanak_zaman)
        self._yanak_zaman = self.root.after(300, self._yanak_yenile)

    def _yanak_yenile(self):
        self._yanak_zaman = None
        t = self.yanak_tablo
        t.delete(*t.get_children())
        ebatlar = self._yanak_ebatlar()
        try:
            derinlik = _sayi(self.derinlik.get(), "Kasa derinliği")
            kivrim = _sayi(self.kivrim.get(), "Kıvrım payı")
            fire = _sayi(self.yanak_fire.get(), "Fire payı") / 100.0
        except ValueError:
            return
        genislik = derinlik + kivrim
        self.serit_etiket.config(text=tr("Şerit genişliği: %g mm  (kasa derinliği + kıvrım payı)" % genislik))
        yk = self.ayarlar["yanak"]
        if (yk["kivrim_payi_mm"], yk["fire_orani"]) != (kivrim, fire):
            yk["kivrim_payi_mm"], yk["fire_orani"] = kivrim, fire
            ayarlari_kaydet(self.ayarlar)
        t.configure(height=max(3, len(ebatlar)))
        if not self.cizim:
            for i, e in enumerate(ebatlar):
                t.insert("", "end", iid=str(i), text=ebat_adi(e[:2]) + ("  özel" if e[2] else ""),
                         values=("—", "—"), tags=["cift"] if i % 2 else [])
            self.yanak = None
            self._yanak_sonuc_yaz()
            return
        sonuclar = [yanak_hesapla(self.cizim.parcalar, genislik, e[:2], fire) for e in ebatlar]
        gecerli = [(s["tabaka"] * s["ebat"][0] * s["ebat"][1], i) for i, s in enumerate(sonuclar) if s["tabaka"]]
        oneri = min(gecerli)[1] if gecerli else None
        if self.yanak_secili is None or self.yanak_secili >= len(ebatlar):
            self.yanak_secili = oneri if oneri is not None else 0
        for i, (e, s) in enumerate(zip(ebatlar, sonuclar)):
            etiket = ["oneri"] if i == oneri else (["cift"] if i % 2 else [])
            t.insert("", "end", iid=str(i), text=ebat_adi(e[:2]) + ("  özel" if e[2] else "")
                     + ("  · öneri" if i == oneri else ""),
                     values=(s["tabakadan_serit"] or "—", s["tabaka"] or "sığmıyor"), tags=etiket)
        if ebatlar:
            t.selection_set(str(self.yanak_secili))
            self.yanak = sonuclar[self.yanak_secili]
        self._yanak_sonuc_yaz()
        if self.mod == "yanak":
            self.ciz()

    def _yanak_sonuc_yaz(self):
        y = self.yanak
        pt = self.yanak_parca_tablo
        pt.delete(*pt.get_children())
        if not y:
            for v in self.yanak_kpi.values():
                v.config(text="—")
            self.yanak_detay.config(text="Yanak, SVG açılınca otomatik hesaplanır.")
            return
        self.yanak_kpi["toplam"].config(text=tr("%.2f m" % (y["toplam_mm"] / 1000)))
        self.yanak_kpi["serit"].config(text="%d" % y["serit_sayisi"])
        self.yanak_kpi["ek"].config(text="%d" % y["ek_yeri"])
        self.yanak_kpi["tabaka"].config(text="%d" % y["tabaka"] if y["tabaka"] else "—")
        self.yanak_detay.config(text=tr(
            "Fire dahil %.2f m  ·  sac alanı %.2f m²\nŞerit %g × %.0f cm; bir tabakadan %d şerit çıkar."
            % (y["fireli_mm"] / 1000, y["alan_m2"], y["serit_genisligi_mm"] / 10.0, y["serit_boy_mm"] / 10.0,
               y["tabakadan_serit"])))
        for i, s in enumerate(y["satirlar"]):
            pt.insert("", "end", iid=str(s["parca"]), text="#%d" % (s["parca"] + 1),
                      values=(tr("%.2f m" % (s["dis_mm"] / 1000)),
                              tr("%.2f m" % (s["ic_mm"] / 1000)) if s["ic_mm"] else "—",
                              tr("%.2f m" % (s["toplam_mm"] / 1000))),
                      tags=["cift"] if i % 2 else [])
        pt.configure(height=min(10, max(3, len(y["satirlar"]))))

    # ================================================================ dosya
    def _birakildi(self, olay):
        yollar = self.root.tk.splitlist(olay.data)
        if yollar:
            self.dosya_ac(yollar[0])

    def dosya_sec(self):
        yol = filedialog.askopenfilename(title="Tabela SVG dosyası", filetypes=[("SVG", "*.svg"), ("Tümü", "*.*")])
        if yol:
            self.dosya_ac(yol)

    def dosya_ac(self, yol):
        if self._is:
            return
        try:
            self.cizim = svg_oku(yol)
        except Exception as hata:
            messagebox.showerror("Dosya açılamadı", "%s\n\n%s" % (os.path.basename(yol), hata))
            return
        self.dosya = yol
        self.moduller, self.rapor, self.karanlik_alanlar = [], None, {}
        self.tbk_onbellek = {}
        self.tbk_secili = {"on": None, "arka": None}
        self.yanak_secili, self.yanak_parca = None, None
        c = self.cizim
        self.dosya_etiketi.config(text=os.path.basename(yol))
        self.dosya_bilgi.config(text="%.0f × %.0f cm  ·  %d parça" % (c.genislik_mm / 10, c.yukseklik_mm / 10,
                                                                     len(c.parcalar)))
        self._raporu_temizle()
        self._uyari_goster(self.led_uyari, list(c.uyarilar))
        self._tbk_tablo_doldur()
        self._yanak_yenile()
        self._durum_yaz()
        self.ciz(sigdir=True)

    def _dosya_var(self):
        if not self.cizim:
            messagebox.showinfo("Tabela Hesap", "Önce bir SVG dosyası açın.")
            return False
        return True

    # ================================================================ arka plan işleri
    def _is_baslat(self, is_, bitti, dugme, dugme_metni, durum_metni, ilerleme=None):
        """Uzun hesabı arka planda çalıştırır; sonuç ana iş parçacığında işlenir."""
        kutu = {}

        def calis():
            try:
                kutu["sonuc"] = is_()
            except Exception as h:  # pragma: no cover
                kutu["hata"] = h

        self._is = threading.Thread(target=calis, daemon=True)
        dugme.etkin(False, durum_metni())
        if ilerleme:
            self.ilerleme.pack(side="right", padx=(0, 12))
        self._is.start()

        def yokla():
            if self._is.is_alive():
                dugme.config(text=durum_metni())
                if ilerleme:
                    n, top = ilerleme()
                    self.ilerleme.config(maximum=max(top, 1), value=n)
                self.root.after(150, yokla)
                return
            self._is = None
            dugme.etkin(True, dugme_metni)
            self.ilerleme.pack_forget()
            if "hata" in kutu:
                messagebox.showerror("Hesap hatası", str(kutu["hata"]))
                return
            bitti(kutu.get("sonuc"))

        self.root.after(150, yokla)

    # ================================================================ LED hesap
    def hesapla(self):
        if self._is or not self._dosya_var():
            return
        kodlar = [m["kod"] for m in self.ayarlar["moduller"] if self.secili[m["kod"]].get()]
        if not kodlar:
            messagebox.showinfo("Tabela Hesap", "En az bir LED modülü seçin.")
            return
        try:
            self.ayarlar["kasa_derinligi_mm"] = _sayi(self.derinlik.get(), "Kasa derinliği")
            self.ayarlar["kenar_payi_mm"] = _sayi(self.kenar.get(), "Kenar payı")
            self.ayarlar["karisik_harf"] = bool(self.karisik.get())
            buyuk = self.ayarlar["moduller"][0]
            buyuk["aralik_mm"] = _sayi(self.aralik.get(), "LED aralığı")
            buyuk["sira_aralik_mm"] = _sayi(self.sira.get(), "Sıra aralığı")
        except ValueError as h:
            messagebox.showerror("Tabela Hesap", str(h))
            return
        ayarlari_kaydet(self.ayarlar)
        ayar = dict(self.ayarlar)
        parcalar = list(self.cizim.parcalar)

        def is_():
            moduller = yerlestir(parcalar, ayar, kodlar)
            tanim = {m["kod"]: m for m in ayar["moduller"]}
            karanlik = {}
            for i, parca in enumerate(parcalar):
                pm = [m for m in moduller if m.parca == i]
                if pm:
                    karanlik[i] = aydinlanmayan_alan(parca, pm, tanim, ayar["kasa_derinligi_mm"])
            return moduller, rapor_olustur(moduller, ayar), karanlik

        def bitti(sonuc):
            self.moduller, self.rapor, self.karanlik_alanlar = sonuc
            self._raporu_goster()
            self.ciz()

        self._is_baslat(is_, bitti, self.hesapla_btn, "LED HESAPLA", lambda: "Hesaplanıyor...")

    def _raporu_temizle(self):
        self.tablo.delete(*self.tablo.get_children())
        for v in self.ozet.values():
            v.config(text="—")
        self.maliyet.config(text="—", fg=YAZI)

    def _raporu_goster(self):
        r = self.rapor
        self._raporu_temizle()
        for i, k in enumerate(r["kalemler"]):
            adet = tr("%g m" % k["adet"]) if k["birim"] == "m" else "%d" % k["adet"]
            guc = tr("%.1f W" % k["guc_w"]) if k["guc_w"] else ""
            self.tablo.insert("", "end", text=k["ad"], values=(adet, guc), tags=["cift"] if i % 2 else [])
        self.tablo.configure(height=max(3, len(r["kalemler"])))
        self.ozet["w"].config(text=tr("%.1f W" % r["toplam_w"]))
        self.ozet["a"].config(text=tr("%.2f A" % r["toplam_a"]))
        self.ozet["hat"].config(text="%d" % r["hat_sayisi"])
        self.ozet["trafo"].config(text="%%%.0f" % (r["trafo_doluluk"] * 100))
        if r["fiyat_eksik"]:
            self.maliyet.config(text="Fiyat girilmedi", fg=ACIK, font=(self.F, 10))
        else:
            self.maliyet.config(text="%s %s" % (para(r["maliyet"]), r["para_birimi"]), fg=YAZI,
                                font=(self.F, 13, "bold"))
        uyarilar = list(self.cizim.uyarilar)
        karanlik = karanlik_parcalar(self.cizim.parcalar, self.moduller)
        if karanlik:
            secili = [m for m in self.ayarlar["moduller"] if self.secili[m["kod"]].get()]
            kenar = min(float(self.ayarlar["kenar_payi_mm"]),
                        float(self.ayarlar.get("dar_kenar_payi_mm", self.ayarlar["kenar_payi_mm"])))
            en_az = min((m["genislik_mm"] for m in secili), default=0) + 2 * kenar
            uyarilar.append("%d parça çok ince, LED sığmadı (kırmızı; en az %s mm gerekir)."
                            % (len(karanlik), tr("%g" % en_az)))
        golgeli = sum(1 for i, g in self.karanlik_alanlar.items()
                      if g.area > 0.02 * self.cizim.parcalar[i].area)
        if golgeli:
            uyarilar.append("%d harfte ışık almayan alan var (çizimde açık kırmızı)." % golgeli)
        uyarilar.append("Trafolar en fazla %%%.0f yükle seçildi." % (self.ayarlar["trafo_yuk_orani"] * 100))
        if r["fiyat_eksik"]:
            uyarilar.append("Maliyet için Ayarlar > Fiyatlar'dan birim fiyatları girin.")
        self._uyari_goster(self.led_uyari, uyarilar)
        self._durum_yaz()

    # ================================================================ rapor
    def kopyala(self):
        if not self.cizim:
            return
        ad = os.path.splitext(os.path.basename(self.dosya))[0]
        olcu = (self.cizim.genislik_mm, self.cizim.yukseklik_mm)
        parcalar = []
        if self.rapor:
            parcalar.append(rapor_metni(self.rapor, ad, olcu))
        else:
            parcalar.append("*%s*  (%.0f x %.0f cm)" % (ad, olcu[0] / 10, olcu[1] / 10))
        bolumler = []
        for b in ("on", "arka"):
            e = self._tbk_secili_ebat(b)
            s = self._tbk_sonuc(e) if self.tbk_kullan[b].get() else None
            if s:
                bolumler.append((BOLUM_ADI[b], self.tbk_malzeme[b].get(), s))
        if bolumler:
            parcalar.append(tabaka_metni(bolumler))
        if self.yanak:
            parcalar.append(yanak_metni(self.yanak, self.yanak_malzeme.get()))
        self.root.clipboard_clear()
        self.root.clipboard_append("\n\n".join(parcalar))
        self.durum.config(text="Rapor panoya kopyalandı. WhatsApp ya da e-postaya yapıştırabilirsiniz.")

    def _durum_yaz(self):
        if not self.cizim:
            self.durum.config(text="SVG dosyasını pencereye sürükleyin ya da 'SVG Aç' ile seçin. "
                                   "Corel'den 1:1, yazılar eğriye çevrilmiş olmalı.")
            return
        ipucu = {
            "led": "Mavi: büyük LED   ·   turuncu: mini LED   ·   açık kırmızı: ışık almayan alan",
            "tabaka": "%s dizimi   ·   tekerlek: yakınlaştır   ·   sürükle: kaydır" % BOLUM_ADI[self.tbk_bolum],
            "yanak": "Turuncu çizgi: yanak (dış ve iç kontur)   ·   tabloda satır seçince parça işaretlenir",
        }[self.mod]
        self.durum.config(text=ipucu)

    # ================================================================ çizim
    def sigdir(self):
        self.ciz(sigdir=True)

    def _tabaka_cizimi(self):
        b = self.tbk_bolum
        s = self._tbk_sonuc(self._tbk_secili_ebat(b))
        return s, self._malzeme_kodu[self.tbk_malzeme[b].get()]

    def _tabaka_yerleri(self, s):
        """Tabakaları ekrana en iyi sığacak ızgarada dizer: [(x, y), ...] (mm)."""
        W, H = s.ebat
        bosluk, ust = 0.12 * H, 0.16 * H
        w, h = max(self.tuval.winfo_width(), 100), max(self.tuval.winfo_height(), 100)
        en_iyi = None
        for sutun in range(1, s.adet + 1):
            satir = -(-s.adet // sutun)
            gw = sutun * W + (sutun - 1) * bosluk
            gh = satir * (H + ust) + (satir - 1) * bosluk
            olcek = min((w - 80) / gw, (h - 80) / gh)
            if en_iyi is None or olcek > en_iyi[0] + 1e-9:
                en_iyi = (olcek, sutun)
        sutun = en_iyi[1]
        return [((n % sutun) * (W + bosluk), (n // sutun) * (H + ust + bosluk) + ust) for n in range(s.adet)]

    def _dunya_siniri(self):
        if self.mod == "tabaka":
            s, _m = self._tabaka_cizimi()
            if s and s.adet and self.tbk_kullan[self.tbk_bolum].get():
                W, H = s.ebat
                yerler = self._tabaka_yerleri(s)
                return (0, 0, max(x for x, _y in yerler) + W, max(y for _x, y in yerler) + H)
        c = self.cizim
        minx = min(p.bounds[0] for p in c.parcalar)
        miny = min(p.bounds[1] for p in c.parcalar)
        return (minx, miny, minx + c.genislik_mm, miny + c.yukseklik_mm)

    def ciz(self, sigdir=False):
        t = self.tuval
        t.delete("all")
        w, h = max(t.winfo_width(), 10), max(t.winfo_height(), 10)
        if not self.cizim:
            self._bos_ekran(w, h)
            self._sigdir_bekliyor = True
            return
        if sigdir:
            x0, y0, x1, y1 = self._dunya_siniri()
            bw, bh = max(x1 - x0, 1), max(y1 - y0, 1)
            self.olcek = min((w - 80) / bw, (h - 80) / bh)
            self.ofset = [(w - bw * self.olcek) / 2 - x0 * self.olcek, (h - bh * self.olcek) / 2 - y0 * self.olcek]
            self._sigdir_bekliyor = w < 50
        if self.mod == "tabaka":
            self._ciz_tabaka(w, h)
        else:
            self._ciz_tabela()
        self._olcek_cubugu(h)

    def _bos_ekran(self, w, h):
        t = self.tuval
        kx, ky = w / 2, h / 2
        t.create_rectangle(kx - 270, ky - 120, kx + 270, ky + 120, outline="#cbd5e1", dash=(6, 4), width=2,
                           fill="#ffffff")
        t.create_oval(kx - 24, ky - 86, kx + 24, ky - 38, fill=VURGU_ACIK, outline="")
        t.create_text(kx, ky - 62, text="SVG", font=(self.F, 10, "bold"), fill=VURGU)
        t.create_text(kx, ky - 6, text="SVG dosyasını buraya sürükleyip bırakın", font=(self.F, 15, "bold"),
                      fill=YAZI)
        t.create_text(kx, ky + 24, text="Corel'den 1:1 ölçüde, yazılar eğriye çevrilmiş olarak (Ctrl+Q)",
                      font=(self.F, 10), fill=SOLUK)
        t.create_text(kx, ky + 60, text="ya da üstteki  SVG Aç  düğmesini kullanın", font=(self.F, 9), fill=ACIK)

    def _donustur(self, coords, dy=0.0, dx=0.0):
        s, ox, oy = self.olcek, self.ofset[0] + dx * self.olcek, self.ofset[1] + dy * self.olcek
        sonuc = []
        for x, y in coords:
            sonuc.extend((x * s + ox, y * s + oy))
        return sonuc

    def _poligon(self, p, dolgu, cizgi, delik_dolgu, kalinlik=1, dy=0.0, dx=0.0):
        t = self.tuval
        t.create_polygon(self._donustur(p.exterior.coords, dy, dx), fill=dolgu, outline=cizgi, width=kalinlik)
        for d in p.interiors:
            t.create_polygon(self._donustur(d.coords, dy, dx), fill=delik_dolgu, outline=cizgi, width=kalinlik)

    def _ciz_tabela(self):
        t = self.tuval
        c = self.cizim
        yanak = self.mod == "yanak"
        karanlik = set(karanlik_parcalar(c.parcalar, self.moduller)) if (self.moduller and not yanak) else set()
        for p in sorted(range(len(c.parcalar)), key=lambda k: -c.parcalar[k].area):
            parca = c.parcalar[p]
            if yanak:
                secili = p == self.yanak_parca
                self._poligon(parca, "#ffedd5" if secili else "#f1f5f9", YANAK_RENK, TUVAL, 3 if secili else 2)
            elif p in karanlik:
                self._poligon(parca, "#fde2e2", "#dc2626", TUVAL)
            else:
                self._poligon(parca, HARF_DOLGU, HARF_CIZGI, TUVAL)
        if yanak:
            self._yanak_etiketleri()
            return
        for alan in self.karanlik_alanlar.values():
            for g in getattr(alan, "geoms", [alan]):
                if g.is_empty or g.geom_type != "Polygon":
                    continue
                self._poligon(g, "#f9c9c9", "", HARF_DOLGU)
        renkler = {m["kod"]: m["renk"] for m in self.ayarlar["moduller"]}
        for m in self.moduller:
            t.create_polygon(self._donustur(m.kose_noktalari()), fill=renkler.get(m.kod, "#333"), outline="")

    def _yanak_etiketleri(self):
        if not self.yanak:
            return
        t = self.tuval
        uzunluk = {s["parca"]: s["toplam_mm"] for s in self.yanak["satirlar"]}
        kutular = []
        sira = sorted(range(len(self.cizim.parcalar)), key=lambda k: (k != self.yanak_parca, -uzunluk.get(k, 0)))
        for p in sira:
            parca = self.cizim.parcalar[p]
            minx, miny, maxx, maxy = parca.bounds
            if max(maxx - minx, maxy - miny) * self.olcek < 40 and p != self.yanak_parca:
                continue
            nk = parca.representative_point()
            x, y = nk.x * self.olcek + self.ofset[0], nk.y * self.olcek + self.ofset[1]
            yazi = t.create_text(x, y, text=tr("#%d  %.2f m" % (p + 1, uzunluk.get(p, 0) / 1000)),
                                 font=(self.F, 8, "bold"), fill="#7c2d12")
            x0, y0, x1, y1 = t.bbox(yazi)
            x0, y0, x1, y1 = x0 - 4, y0 - 1, x1 + 4, y1 + 1
            if any(x0 < b[2] and b[0] < x1 and y0 < b[3] and b[1] < y1 for b in kutular):
                t.delete(yazi)           # başka etiketle çakışıyor: yakınlaştırınca görünür
                continue
            kutular.append((x0, y0, x1, y1))
            secili = p == self.yanak_parca
            arka = t.create_rectangle(x0, y0, x1, y1, fill=YANAK_RENK if secili else "#ffffff", outline="#fdba74")
            if secili:
                t.itemconfigure(yazi, fill="#ffffff")
            t.tag_lower(arka, yazi)

    def _ciz_tabaka(self, w, h):
        t = self.tuval
        if not self.tbk_kullan[self.tbk_bolum].get():
            t.create_text(w / 2, h / 2, text="%s hesaplanmayacak ('Bu yüzü hesapla' kapalı)."
                          % BOLUM_ADI[self.tbk_bolum], font=(self.F, 12), fill=SOLUK)
            return
        s, malzeme = self._tabaka_cizimi()
        if not s or not s.adet:
            t.create_text(w / 2, h / 2 - 12, text="Tabaka dizimi henüz yapılmadı" if not s else
                          "Parçalar bu tabakaya sığmıyor", font=(self.F, 14, "bold"), fill=YAZI)
            t.create_text(w / 2, h / 2 + 16, text="Sağdaki  TABAKAYA DİZ  düğmesine basın" if not s else
                          "Daha büyük bir ebat seçin", font=(self.F, 10), fill=SOLUK)
            return
        dolgu, cizgi = MALZEME_RENK[malzeme]
        W, H = s.ebat
        for n, (tabaka, (ox, oy)) in enumerate(zip(s.tabakalar, self._tabaka_yerleri(s))):
            x0, y0 = ox * self.olcek + self.ofset[0], oy * self.olcek + self.ofset[1]
            x1, y1 = x0 + W * self.olcek, y0 + H * self.olcek
            t.create_rectangle(x0 + 4, y0 + 4, x1 + 4, y1 + 4, fill="#e2e8f0", outline="")
            t.create_rectangle(x0, y0, x1, y1, fill="#ffffff", outline="#94a3b8")
            doluluk = sum(p.area for _k, p in tabaka) / (W * H)
            t.create_text(x0, y0 - 6, anchor="sw", font=(self.F, 9, "bold"), fill=YAZI,
                          text="Tabaka %d / %d" % (n + 1, s.adet))
            t.create_text(x1, y0 - 6, anchor="se", font=(self.F, 9), fill=SOLUK, text="%%%.0f dolu" % (doluluk * 100))
            for _k, p in tabaka:
                self._poligon(p, dolgu, cizgi, "#ffffff", dx=ox, dy=oy)

    def _olcek_cubugu(self, h):
        t = self.tuval
        x0, y0 = 22, h - 22
        boy, etiket = 1000 * self.olcek, "1 m"
        if boy > 260:
            boy, etiket = 100 * self.olcek, "10 cm"
        t.create_rectangle(x0 - 10, y0 - 14, x0 + boy + 46, y0 + 11, fill="#ffffff", outline=KENAR)
        t.create_line(x0, y0, x0 + boy, y0, fill=SOLUK, width=2)
        t.create_line(x0, y0 - 4, x0, y0 + 4, fill=SOLUK, width=2)
        t.create_line(x0 + boy, y0 - 4, x0 + boy, y0 + 4, fill=SOLUK, width=2)
        t.create_text(x0 + boy + 8, y0, text=etiket, anchor="w", fill=SOLUK, font=(self.F, 9))

    def _surukle_basla(self, e):
        self._surukle = (e.x, e.y)

    def _surukle_devam(self, e):
        if self._surukle and self.cizim:
            self.ofset[0] += e.x - self._surukle[0]
            self.ofset[1] += e.y - self._surukle[1]
            self._surukle = (e.x, e.y)
            self.ciz()

    def _tekerlek(self, e):
        self._yakinlas(e, 1.2 if e.delta > 0 else 1 / 1.2)

    def _yakinlas(self, e, kat):
        if not self.cizim:
            return
        self.ofset[0] = e.x - (e.x - self.ofset[0]) * kat
        self.ofset[1] = e.y - (e.y - self.ofset[1]) * kat
        self.olcek *= kat
        self.ciz()

    # ================================================================ ayarlar
    def _derinlik_degisti(self):
        self._araliklari_doldur(derinlikten=True)
        if hasattr(self, "yanak_tablo"):
            self._yanak_yenile_gecikmeli()

    def _araliklari_doldur(self, derinlikten=False):
        """İlk (büyük) modülün LED ve sıra aralığını alanlara yazar."""
        buyuk = dict(self.ayarlar["moduller"][0])
        try:
            derinlik = float(self.derinlik.get().replace(",", "."))
        except ValueError:
            return
        if derinlikten:
            buyuk.pop("aralik_mm", None)
            buyuk.pop("sira_aralik_mm", None)
        self.aralik.set("%g" % round(modul_araligi(buyuk, derinlik)))
        self.sira.set("%g" % round(sira_araligi(buyuk, derinlik)))

    def ayarlar_penceresi(self):
        AyarPenceresi(self)

    def ayarlar_degisti(self):
        ayarlari_kaydet(self.ayarlar)
        self.derinlik.set("%g" % self.ayarlar["kasa_derinligi_mm"])
        self.kenar.set("%g" % self.ayarlar["kenar_payi_mm"])
        self._araliklari_doldur()
        if self.rapor:
            self.rapor = rapor_olustur(self.moduller, self.ayarlar)
            self._raporu_goster()


MODUL_ALANLARI = [
    ("ad", "Ad", str), ("aciklama", "Açıklama / marka", str), ("uzunluk_mm", "Uzunluk (mm)", float),
    ("genislik_mm", "Genişlik (mm)", float),
    ("yukseklik_mm", "Yükseklik (mm)", float), ("kablo_mm", "Modüller arası kablo (mm)", float),
    ("guc_w", "Güç (W)", float), ("gerilim_v", "Gerilim (V)", float),
    ("hat_basina_max", "Bir hatta en fazla modül", int),
    ("aralik_kat", "LED aralığı katsayısı (× kasa derinliği)", float),
    ("sira_kat", "Sıra aralığı katsayısı (× kasa derinliği)", float),
    ("isik_kat", "Işık yarıçapı katsayısı (× sıra aralığı)", float),
]


class AyarPenceresi:
    def __init__(self, uyg: Uygulama):
        self.uyg = uyg
        a = uyg.ayarlar
        F = uyg.F
        self.w = tk.Toplevel(uyg.root)
        self.w.title("Ayarlar")
        self.w.transient(uyg.root)
        self.w.configure(bg=KART)
        self.w.resizable(False, False)
        ust = tk.Frame(self.w, bg=BASLIK)
        ust.pack(fill="x")
        tk.Label(ust, text="Ayarlar", bg=BASLIK, fg="#f8fafc", font=(F, 12, "bold"), padx=16, pady=10).pack(
            side="left")
        nb = ttk.Notebook(self.w)
        nb.pack(fill="both", expand=True, padx=12, pady=12)

        def sayfa(ad):
            f = tk.Frame(nb, bg=KART, padx=14, pady=12)
            nb.add(f, text=ad)
            return f

        def satir(f, i, etiket, var, genislik=10):
            tk.Label(f, text=etiket, bg=KART, fg=YAZI, font=(F, 10)).grid(row=i, column=0, sticky="w", pady=3)
            ttk.Entry(f, textvariable=var, width=genislik).grid(row=i, column=1, sticky="e", padx=(16, 0), pady=3)

        self.modul_vars = {}
        for m in a["moduller"]:
            f = sayfa(m["ad"])
            vs = {}
            for i, (anahtar, etiket, _tip) in enumerate(MODUL_ALANLARI):
                v = tk.StringVar(value=("%g" % m[anahtar]) if not isinstance(m[anahtar], str) else m[anahtar])
                satir(f, i, etiket, v, 28 if anahtar in ("ad", "aciklama") else 10)
                vs[anahtar] = v
            self.modul_vars[m["kod"]] = vs

        f = sayfa("Trafolar")
        self.trafolar = tk.StringVar(value=", ".join(str(x) for x in a["trafolar_w"]))
        satir(f, 0, "Kullanılan trafo güçleri (W, virgülle)", self.trafolar, 28)
        self.oran = tk.StringVar(value="%g" % (a["trafo_yuk_orani"] * 100))
        satir(f, 1, "En fazla yük oranı (%)", self.oran, 8)
        tk.Label(f, text="Piyasa malı trafolarda %70 önerilir.", bg=KART, fg=SOLUK, font=(F, 9)).grid(
            row=2, column=0, columnspan=2, sticky="w", pady=(6, 0))

        f = sayfa("Fiyatlar")
        fy = a["fiyatlar"]
        self.fiyat_vars = {}
        self.para_birimi = tk.StringVar(value=fy.get("para_birimi", "TL"))
        satir(f, 0, "Para birimi", self.para_birimi)
        n = 1
        for m in a["moduller"]:
            v = tk.StringVar(value="%g" % float(fy["modul"].get(m["kod"], 0)))
            satir(f, n, "%s (adet)" % m["ad"], v)
            self.fiyat_vars[("modul", m["kod"])] = v
            n += 1
        for g in a["trafolar_w"]:
            v = tk.StringVar(value="%g" % float(fy["trafo"].get(str(g), 0)))
            satir(f, n, "Trafo %sW (adet)" % g, v)
            self.fiyat_vars[("trafo", str(g))] = v
            n += 1
        self.kablo = tk.StringVar(value="%g" % float(fy.get("kablo_metre", 0)))
        satir(f, n, "Ek kablo (metre)", self.kablo)

        alt = tk.Frame(self.w, bg=KART)
        alt.pack(fill="x", padx=12, pady=(0, 12))
        Dugme(alt, "Kaydet", self.kaydet, tur="birincil", font=(F, 10, "bold")).pack(side="right")
        Dugme(alt, "Vazgeç", self.w.destroy, tur="ikincil", font=(F, 10)).pack(side="right", padx=8)

    def kaydet(self):
        a = self.uyg.ayarlar
        try:
            def sayi(v):
                return float(v.get().replace(",", "."))
            for kod, vs in self.modul_vars.items():
                m = modul_bul(a, kod)
                for anahtar, _e, tip in MODUL_ALANLARI:
                    m[anahtar] = vs[anahtar].get().strip() if tip is str else tip(sayi(vs[anahtar]))
            a["trafolar_w"] = sorted(int(float(x)) for x in self.trafolar.get().replace(";", ",").split(",")
                                     if x.strip())
            a["trafo_yuk_orani"] = sayi(self.oran) / 100.0
            fy = a["fiyatlar"]
            fy["para_birimi"] = self.para_birimi.get().strip() or "TL"
            for (tur, k), v in self.fiyat_vars.items():
                fy[tur][k] = sayi(v)
            fy["kablo_metre"] = sayi(self.kablo)
        except ValueError:
            messagebox.showerror("Ayarlar", "Sayı alanlarına yalnızca sayı yazın.", parent=self.w)
            return
        self.uyg.ayarlar_degisti()
        self.w.destroy()


def calistir():
    ilk = None
    for arg in sys.argv[1:]:
        if arg.lower().endswith(".svg") and os.path.exists(arg):
            ilk = arg
            break
    root = TkinterDnD.Tk() if TkinterDnD else tk.Tk()
    Uygulama(root, ilk)
    root.mainloop()
