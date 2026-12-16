"""Tabela LED Hesap - masaüstü arayüzü (Tkinter; Windows 7 ve 10 ile uyumlu).

Sol/orta: SVG çizimi ve LED yerleşimi (tekerlek: yakınlaştır, sürükle: kaydır).
Sağ: modül seçimi, kurallar, HESAPLA ve rapor.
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
from .yerlesim import aydinlanmayan_alan, karanlik_parcalar, modul_araligi, sira_araligi, yerlestir

try:  # Sürükle-bırak desteği (yoksa program yine çalışır)
    from tkinterdnd2 import DND_FILES, TkinterDnD
except Exception:  # pragma: no cover
    DND_FILES = None
    TkinterDnD = None

SURUM = "1.0"
ARKA = "#f4f5f7"
KART = "#ffffff"
YAZI = "#1d2330"
SOLUK = "#6b7280"
VURGU = "#1f6feb"
HARF_DOLGU = "#e6e8ec"
HARF_CIZGI = "#9aa1ad"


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


class Uygulama:
    def __init__(self, root, ilk_dosya=None):
        self.root = root
        self.ayarlar = ayarlari_yukle()
        self.cizim = None
        self.moduller = []
        self.karanlik_alanlar = {}
        self.rapor = None
        self.dosya = None
        self.olcek = 1.0
        self.ofset = [0.0, 0.0]
        self._surukle = None

        root.title("Tabela LED Hesap")
        root.geometry("1280x760")
        root.minsize(980, 600)
        root.configure(bg=ARKA)
        self.F = _font_ailesi(root)
        self._stil()
        self._ust_cubuk()
        govde = tk.Frame(root, bg=ARKA)
        govde.pack(fill="both", expand=True, padx=12, pady=(0, 8))
        self._sag_panel(govde)
        self._tuval(govde)
        self._durum_cubugu()
        if ilk_dosya:
            root.after(100, lambda: self.dosya_ac(ilk_dosya))

    # ---------- görünüm ----------
    def _stil(self):
        s = ttk.Style(self.root)
        try:
            s.theme_use("clam")
        except tk.TclError:
            pass
        F = self.F
        s.configure(".", font=(F, 10), background=KART, foreground=YAZI)
        s.configure("Kart.TFrame", background=KART)
        s.configure("Arka.TFrame", background=ARKA)
        s.configure("Baslik.TLabel", font=(F, 9, "bold"), foreground=SOLUK, background=KART)
        s.configure("Soluk.TLabel", foreground=SOLUK, background=KART, font=(F, 9))
        s.configure("Deger.TLabel", font=(F, 10, "bold"), background=KART)
        s.configure("Buyuk.TLabel", font=(F, 15, "bold"), background=KART)
        s.configure("TCheckbutton", background=KART, font=(F, 10))
        s.map("TCheckbutton", background=[("active", KART)])
        s.configure("Ust.TButton", font=(F, 10), padding=(12, 6))
        s.configure("Hesapla.TButton", font=(F, 12, "bold"), padding=(10, 10),
                    background=VURGU, foreground="white", borderwidth=0)
        s.map("Hesapla.TButton", background=[("disabled", "#9db8e8"), ("active", "#1a5fd0")],
              foreground=[("disabled", "white")])
        s.configure("Treeview", rowheight=23, font=(F, 10), borderwidth=0)
        s.configure("Treeview.Heading", font=(F, 9, "bold"), foreground=SOLUK)

    def _ust_cubuk(self):
        ust = tk.Frame(self.root, bg=ARKA)
        ust.pack(fill="x", padx=12, pady=10)
        ttk.Button(ust, text="SVG Aç...", style="Ust.TButton", command=self.dosya_sec).pack(side="left")
        ttk.Button(ust, text="Ayarlar", style="Ust.TButton", command=self.ayarlar_penceresi).pack(side="left", padx=6)
        self.dosya_etiketi = tk.Label(ust, text="Dosya seçilmedi", bg=ARKA, fg=SOLUK, font=(self.F, 10))
        self.dosya_etiketi.pack(side="left", padx=12)
        ttk.Button(ust, text="Ekrana sığdır", style="Ust.TButton", command=self.sigdir).pack(side="right")

    def _tuval(self, ebeveyn):
        cerceve = tk.Frame(ebeveyn, bg="#d9dce1", bd=0)
        cerceve.pack(side="left", fill="both", expand=True)
        self.tuval = tk.Canvas(cerceve, bg="white", highlightthickness=0)
        self.tuval.pack(fill="both", expand=True, padx=1, pady=1)
        self.tuval.bind("<Configure>", lambda e: self.ciz(sigdir=self.cizim is not None and self._ilk_cizim))
        self.tuval.bind("<ButtonPress-1>", self._surukle_basla)
        self.tuval.bind("<B1-Motion>", self._surukle_devam)
        self.tuval.bind("<MouseWheel>", self._tekerlek)          # Windows
        self.tuval.bind("<Button-4>", lambda e: self._yakinlas(e, 1.2))   # Linux
        self.tuval.bind("<Button-5>", lambda e: self._yakinlas(e, 1 / 1.2))
        self._ilk_cizim = True
        if DND_FILES:
            for w in (self.tuval, self.root):
                w.drop_target_register(DND_FILES)
                w.dnd_bind("<<Drop>>", self._birakildi)

    def _kart(self, ebeveyn, baslik):
        k = ttk.Frame(ebeveyn, style="Kart.TFrame", padding=(14, 5))
        k.pack(fill="x", pady=(0, 5))
        ttk.Label(k, text=baslik, style="Baslik.TLabel").pack(anchor="w", pady=(0, 4))
        return k

    def _sag_panel(self, ebeveyn):
        sag = ttk.Frame(ebeveyn, style="Arka.TFrame", width=350)
        sag.pack(side="right", fill="y", padx=(10, 0))
        sag.pack_propagate(False)
        # Alt buton önce yerleşir ki panel dolsa da her zaman görünsün.
        self._kopyala_dugme = ttk.Button(sag, text="Raporu kopyala (WhatsApp / e-posta)",
                                         style="Ust.TButton", command=self.kopyala)
        self._kopyala_dugme.pack(side="bottom", fill="x")
        self.uyari = tk.Label(sag, text="", bg=ARKA, fg="#b45309", justify="left", anchor="w",
                              wraplength=330, font=(self.F, 9))
        self.uyari.pack(side="bottom", fill="x", pady=(0, 4))

        k = self._kart(sag, "LED MODÜLLERİ")
        self.secili = {}
        for m in self.ayarlar["moduller"]:
            satir = tk.Frame(k, bg=KART)
            satir.pack(fill="x", pady=1)
            tk.Frame(satir, bg=m["renk"], width=12, height=12).pack(side="left", padx=(0, 6))
            v = tk.BooleanVar(value=True)
            self.secili[m["kod"]] = v
            ttk.Checkbutton(satir, text=m["ad"], variable=v).pack(side="left")
            ttk.Label(satir, text=tr("%g×%g mm · %g W" % (m["uzunluk_mm"], m["genislik_mm"], m["guc_w"])),
                      style="Soluk.TLabel").pack(side="right")
        self.karisik = tk.BooleanVar(value=bool(self.ayarlar.get("karisik_harf", False)))
        ttk.Checkbutton(k, text="Büyük LED'li harfe de mini LED ekle", variable=self.karisik).pack(
            anchor="w", pady=(6, 0))
        ttk.Label(k, text="Kapalı: mini LED yalnızca büyük sığmayan parçaya.",
                  style="Soluk.TLabel").pack(anchor="w", pady=(0, 0))

        k = self._kart(sag, "KURALLAR (mm)")
        self.derinlik = tk.StringVar(value="%g" % self.ayarlar["kasa_derinligi_mm"])
        self.kenar = tk.StringVar(value="%g" % self.ayarlar["kenar_payi_mm"])
        self.aralik = tk.StringVar()
        self.sira = tk.StringVar()
        self._araliklari_doldur()
        izgara = tk.Frame(k, bg=KART)
        izgara.pack(fill="x")
        for i, (etiket, var) in enumerate((("Kasa derinliği", self.derinlik), ("Kenar payı", self.kenar),
                                          ("LED aralığı", self.aralik), ("Sıra aralığı", self.sira))):
            r, c = divmod(i, 2)
            ttk.Label(izgara, text=etiket, background=KART).grid(row=r, column=c * 2, sticky="w",
                                                                  padx=(0 if c == 0 else 12, 4), pady=2)
            ttk.Spinbox(izgara, from_=0, to=500, increment=5, width=5, textvariable=var,
                        justify="right").grid(row=r, column=c * 2 + 1, sticky="e", pady=2)
        izgara.columnconfigure(1, weight=1)
        izgara.columnconfigure(3, weight=1)
        # Derinlik değişince büyük LED aralıkları önerilen değere döner.
        self.derinlik.trace_add("write", lambda *_: self._araliklari_doldur(derinlikten=True))

        self.hesapla_btn = ttk.Button(sag, text="HESAPLA", style="Hesapla.TButton", command=self.hesapla)
        self.hesapla_btn.pack(fill="x", pady=(2, 8))

        k = self._kart(sag, "MALZEME LİSTESİ")
        self.tablo = ttk.Treeview(k, columns=("adet", "guc"), height=5, selectmode="none")
        self.tablo.heading("#0", text="Kalem", anchor="w")
        self.tablo.heading("adet", text="Adet", anchor="e")
        self.tablo.heading("guc", text="Güç", anchor="e")
        self.tablo.column("#0", width=150, anchor="w")
        self.tablo.column("adet", width=70, anchor="e")
        self.tablo.column("guc", width=75, anchor="e")
        self.tablo.pack(fill="x")

        ozet = tk.Frame(k, bg=KART)
        ozet.pack(fill="x", pady=(8, 0))
        self.ozet = {}
        for i, (anahtar, etiket) in enumerate((("w", "Toplam güç"), ("a", "Toplam akım (12V)"),
                                               ("hat", "LED hattı"), ("trafo", "Trafo doluluğu"))):
            ttk.Label(ozet, text=etiket, style="Soluk.TLabel").grid(row=i, column=0, sticky="w", pady=1)
            self.ozet[anahtar] = ttk.Label(ozet, text="—", style="Deger.TLabel")
            self.ozet[anahtar].grid(row=i, column=1, sticky="e", pady=1)
        ozet.columnconfigure(1, weight=1)
        tk.Frame(k, bg="#e5e7eb", height=1).pack(fill="x", pady=6)
        satir = tk.Frame(k, bg=KART)
        satir.pack(fill="x")
        ttk.Label(satir, text="Malzeme maliyeti", style="Soluk.TLabel").pack(side="left")
        self.maliyet = ttk.Label(satir, text="—", style="Buyuk.TLabel")
        self.maliyet.pack(side="right")


    def _durum_cubugu(self):
        self.durum = tk.Label(self.root, text="SVG dosyasını pencereye sürükleyin ya da 'SVG Aç...' ile seçin.",
                              bg=ARKA, fg=SOLUK, anchor="w", font=(self.F, 9))
        self.durum.pack(fill="x", padx=12, pady=(0, 8))

    # ---------- dosya ----------
    def _birakildi(self, olay):
        yollar = self.root.tk.splitlist(olay.data)
        if yollar:
            self.dosya_ac(yollar[0])

    def dosya_sec(self):
        yol = filedialog.askopenfilename(title="Tabela SVG dosyası", filetypes=[("SVG", "*.svg"), ("Tümü", "*.*")])
        if yol:
            self.dosya_ac(yol)

    def dosya_ac(self, yol):
        try:
            self.cizim = svg_oku(yol)
        except Exception as hata:
            messagebox.showerror("Dosya açılamadı", "%s\n\n%s" % (os.path.basename(yol), hata))
            return
        self.dosya = yol
        self.moduller, self.rapor, self.karanlik_alanlar = [], None, {}
        self.dosya_etiketi.config(text=os.path.basename(yol), fg=YAZI)
        self._raporu_temizle()
        self.uyari.config(text="\n".join(self.cizim.uyarilar))
        self._durum_yaz()
        self._ilk_cizim = True
        self.ciz(sigdir=True)

    # ---------- hesap ----------
    def _sayi(self, var, ad):
        try:
            return float(var.get().replace(",", "."))
        except ValueError:
            raise ValueError("%s bir sayı olmalı." % ad)

    def hesapla(self):
        if not self.cizim:
            messagebox.showinfo("Tabela LED Hesap", "Önce bir SVG dosyası açın.")
            return
        kodlar = [m["kod"] for m in self.ayarlar["moduller"] if self.secili[m["kod"]].get()]
        if not kodlar:
            messagebox.showinfo("Tabela LED Hesap", "En az bir LED modülü seçin.")
            return
        try:
            self.ayarlar["kasa_derinligi_mm"] = self._sayi(self.derinlik, "Kasa derinliği")
            self.ayarlar["kenar_payi_mm"] = self._sayi(self.kenar, "Kenar payı")
            self.ayarlar["karisik_harf"] = bool(self.karisik.get())
            buyuk = self.ayarlar["moduller"][0]
            buyuk["aralik_mm"] = self._sayi(self.aralik, "LED aralığı")
            buyuk["sira_aralik_mm"] = self._sayi(self.sira, "Sıra aralığı")
        except ValueError as h:
            messagebox.showerror("Tabela LED Hesap", str(h))
            return
        ayarlari_kaydet(self.ayarlar)
        self.hesapla_btn.state(["disabled"])
        self.hesapla_btn.config(text="Hesaplanıyor...")
        ayar = dict(self.ayarlar)

        def is_parcacigi():
            try:
                moduller = yerlestir(self.cizim.parcalar, ayar, kodlar)
                tanim = {m["kod"]: m for m in ayar["moduller"]}
                karanlik = {}
                for i, parca in enumerate(self.cizim.parcalar):
                    pm = [m for m in moduller if m.parca == i]
                    if pm:
                        karanlik[i] = aydinlanmayan_alan(parca, pm, tanim, ayar["kasa_derinligi_mm"])
                sonuc = (moduller, rapor_olustur(moduller, ayar), karanlik, None)
            except Exception as h:  # pragma: no cover
                sonuc = ([], None, {}, h)
            self.root.after(0, lambda: self._hesap_bitti(*sonuc))

        threading.Thread(target=is_parcacigi, daemon=True).start()

    def _hesap_bitti(self, moduller, rapor, karanlik, hata):
        self.hesapla_btn.state(["!disabled"])
        self.hesapla_btn.config(text="HESAPLA")
        if hata:
            messagebox.showerror("Hesap hatası", str(hata))
            return
        self.moduller, self.rapor, self.karanlik_alanlar = moduller, rapor, karanlik
        self._raporu_goster()
        self.ciz()

    def _raporu_temizle(self):
        self.tablo.delete(*self.tablo.get_children())
        for v in self.ozet.values():
            v.config(text="—")
        self.maliyet.config(text="—")

    def _raporu_goster(self):
        r = self.rapor
        self._raporu_temizle()
        for k in r["kalemler"]:
            adet = tr("%g m" % k["adet"]) if k["birim"] == "m" else "%d" % k["adet"]
            guc = tr("%.1f W" % k["guc_w"]) if k["guc_w"] else ""
            self.tablo.insert("", "end", text=k["ad"], values=(adet, guc))
        self.tablo.configure(height=max(3, len(r["kalemler"])))
        self.ozet["w"].config(text=tr("%.1f W" % r["toplam_w"]))
        self.ozet["a"].config(text=tr("%.2f A" % r["toplam_a"]))
        self.ozet["hat"].config(text="%d hat" % r["hat_sayisi"])
        self.ozet["trafo"].config(text="%%%.0f  (sınır %%%.0f)" % (r["trafo_doluluk"] * 100,
                                                                   self.ayarlar["trafo_yuk_orani"] * 100))
        if r["fiyat_eksik"]:
            self.maliyet.config(text="Fiyat girilmedi", style="Soluk.TLabel")
        else:
            self.maliyet.config(text="%s %s" % (para(r["maliyet"]), r["para_birimi"]), style="Buyuk.TLabel")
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
        if r["fiyat_eksik"]:
            uyarilar.append("Maliyet için Ayarlar > Fiyatlar'dan birim fiyatları girin.")
        self.uyari.config(text="\n".join(uyarilar))
        self._durum_yaz()

    def kopyala(self):
        if not self.rapor:
            return
        metin = rapor_metni(self.rapor, os.path.splitext(os.path.basename(self.dosya))[0],
                            (self.cizim.genislik_mm, self.cizim.yukseklik_mm))
        self.root.clipboard_clear()
        self.root.clipboard_append(metin)
        self.durum.config(text="Rapor panoya kopyalandı. WhatsApp ya da e-postaya yapıştırabilirsiniz.")

    def _durum_yaz(self):
        c = self.cizim
        metin = "Tabela ölçüsü: %.0f × %.0f cm   ·   %d parça" % (c.genislik_mm / 10, c.yukseklik_mm / 10,
                                                                 len(c.parcalar))
        if self.moduller:
            metin += "   ·   Mavi: büyük LED, turuncu: mini LED, açık kırmızı: ışık almayan alan"
        self.durum.config(text=metin)

    # ---------- çizim ----------
    def sigdir(self):
        self.ciz(sigdir=True)

    def ciz(self, sigdir=False):
        t = self.tuval
        t.delete("all")
        w, h = max(t.winfo_width(), 10), max(t.winfo_height(), 10)
        if not self.cizim:
            t.create_rectangle(40, 40, w - 40, h - 40, outline="#c5cad3", dash=(6, 4), width=2)
            t.create_text(w / 2, h / 2 - 14, text="SVG dosyasını buraya sürükleyip bırakın",
                          font=(self.F, 16, "bold"), fill="#4b5563")
            t.create_text(w / 2, h / 2 + 16, text="Corel'den 1:1 ölçüde, yazılar eğriye dönüştürülmüş olarak",
                          font=(self.F, 10), fill=SOLUK)
            return
        c = self.cizim
        if sigdir:
            minx = min(p.bounds[0] for p in c.parcalar)
            miny = min(p.bounds[1] for p in c.parcalar)
            self.olcek = min((w - 60) / c.genislik_mm, (h - 60) / c.yukseklik_mm)
            self.ofset = [(w - c.genislik_mm * self.olcek) / 2 - minx * self.olcek,
                          (h - c.yukseklik_mm * self.olcek) / 2 - miny * self.olcek]
            self._ilk_cizim = False
        s, ox, oy = self.olcek, self.ofset[0], self.ofset[1]

        def nokta(coords):
            sonuc = []
            for x, y in coords:
                sonuc.extend((x * s + ox, y * s + oy))
            return sonuc

        karanlik = set(karanlik_parcalar(c.parcalar, self.moduller)) if self.moduller else set()
        for i, p in enumerate(sorted(range(len(c.parcalar)), key=lambda k: -c.parcalar[k].area)):
            parca = c.parcalar[p]
            renk = "#fde2e2" if p in karanlik else HARF_DOLGU
            cizgi = "#dc2626" if p in karanlik else HARF_CIZGI
            t.create_polygon(nokta(parca.exterior.coords), fill=renk, outline=cizgi)
            for delik in parca.interiors:
                t.create_polygon(nokta(delik.coords), fill="white", outline=cizgi)
        for i, alan in self.karanlik_alanlar.items():
            for g in getattr(alan, "geoms", [alan]):
                if g.is_empty or g.geom_type != "Polygon":
                    continue
                t.create_polygon(nokta(g.exterior.coords), fill="#f9c9c9", outline="")
                for delik in g.interiors:
                    t.create_polygon(nokta(delik.coords), fill=HARF_DOLGU, outline="")
        renkler = {m["kod"]: m["renk"] for m in self.ayarlar["moduller"]}
        for m in self.moduller:
            t.create_polygon(nokta(m.kose_noktalari()), fill=renkler.get(m.kod, "#333"), outline="")
        # ölçek çubuğu (1 m)
        x0, y0 = 20, h - 20
        t.create_line(x0, y0, x0 + 1000 * s, y0, fill=SOLUK, width=2)
        t.create_text(x0 + 1000 * s + 8, y0, text="1 m", anchor="w", fill=SOLUK, font=(self.F, 9))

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

    # ---------- ayarlar ----------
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
    ("ad", "Ad", str), ("aciklama", "Açıklama / marka", str), ("uzunluk_mm", "Uzunluk (mm)", float), ("genislik_mm", "Genişlik (mm)", float),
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
        self.w = tk.Toplevel(uyg.root)
        self.w.title("Ayarlar")
        self.w.transient(uyg.root)
        self.w.configure(bg=KART)
        self.w.resizable(False, False)
        nb = ttk.Notebook(self.w)
        nb.pack(fill="both", expand=True, padx=10, pady=10)

        self.modul_vars = {}
        for m in a["moduller"]:
            f = ttk.Frame(nb, style="Kart.TFrame", padding=12)
            nb.add(f, text=m["ad"])
            vs = {}
            for i, (anahtar, etiket, _tip) in enumerate(MODUL_ALANLARI):
                ttk.Label(f, text=etiket, background=KART).grid(row=i, column=0, sticky="w", pady=2)
                v = tk.StringVar(value=("%g" % m[anahtar]) if not isinstance(m[anahtar], str) else m[anahtar])
                ttk.Entry(f, textvariable=v, width=28 if anahtar in ("ad", "aciklama") else 10).grid(
                    row=i, column=1, sticky="e", padx=(12, 0), pady=2)
                vs[anahtar] = v
            self.modul_vars[m["kod"]] = vs

        f = ttk.Frame(nb, style="Kart.TFrame", padding=12)
        nb.add(f, text="Trafolar")
        ttk.Label(f, text="Kullanılan trafo güçleri (W, virgülle)", background=KART).grid(row=0, column=0, sticky="w")
        self.trafolar = tk.StringVar(value=", ".join(str(x) for x in a["trafolar_w"]))
        ttk.Entry(f, textvariable=self.trafolar, width=28).grid(row=0, column=1, padx=(12, 0), pady=2)
        ttk.Label(f, text="En fazla yük oranı (%)", background=KART).grid(row=1, column=0, sticky="w")
        self.oran = tk.StringVar(value="%g" % (a["trafo_yuk_orani"] * 100))
        ttk.Entry(f, textvariable=self.oran, width=8).grid(row=1, column=1, sticky="e", padx=(12, 0), pady=2)
        ttk.Label(f, text="Piyasa malı trafolarda %70 önerilir.", style="Soluk.TLabel").grid(
            row=2, column=0, columnspan=2, sticky="w", pady=(6, 0))

        f = ttk.Frame(nb, style="Kart.TFrame", padding=12)
        nb.add(f, text="Fiyatlar")
        fy = a["fiyatlar"]
        self.fiyat_vars = {}
        satir = 0
        ttk.Label(f, text="Para birimi", background=KART).grid(row=satir, column=0, sticky="w")
        self.para_birimi = tk.StringVar(value=fy.get("para_birimi", "TL"))
        ttk.Entry(f, textvariable=self.para_birimi, width=10).grid(row=satir, column=1, sticky="e", padx=(12, 0), pady=2)
        for m in a["moduller"]:
            satir += 1
            ttk.Label(f, text="%s (adet)" % m["ad"], background=KART).grid(row=satir, column=0, sticky="w")
            v = tk.StringVar(value="%g" % float(fy["modul"].get(m["kod"], 0)))
            ttk.Entry(f, textvariable=v, width=10).grid(row=satir, column=1, sticky="e", padx=(12, 0), pady=2)
            self.fiyat_vars[("modul", m["kod"])] = v
        for g in a["trafolar_w"]:
            satir += 1
            ttk.Label(f, text="Trafo %sW (adet)" % g, background=KART).grid(row=satir, column=0, sticky="w")
            v = tk.StringVar(value="%g" % float(fy["trafo"].get(str(g), 0)))
            ttk.Entry(f, textvariable=v, width=10).grid(row=satir, column=1, sticky="e", padx=(12, 0), pady=2)
            self.fiyat_vars[("trafo", str(g))] = v
        satir += 1
        ttk.Label(f, text="Ek kablo (metre)", background=KART).grid(row=satir, column=0, sticky="w")
        self.kablo = tk.StringVar(value="%g" % float(fy.get("kablo_metre", 0)))
        ttk.Entry(f, textvariable=self.kablo, width=10).grid(row=satir, column=1, sticky="e", padx=(12, 0), pady=2)

        alt = tk.Frame(self.w, bg=KART)
        alt.pack(fill="x", padx=10, pady=(0, 10))
        ttk.Button(alt, text="Kaydet", style="Ust.TButton", command=self.kaydet).pack(side="right")
        ttk.Button(alt, text="Vazgeç", style="Ust.TButton", command=self.w.destroy).pack(side="right", padx=6)

    def kaydet(self):
        a = self.uyg.ayarlar
        try:
            def sayi(v):
                return float(v.get().replace(",", "."))
            for kod, vs in self.modul_vars.items():
                m = modul_bul(a, kod)
                for anahtar, _e, tip in MODUL_ALANLARI:
                    m[anahtar] = vs[anahtar].get().strip() if tip is str else tip(sayi(vs[anahtar]))
            a["trafolar_w"] = sorted(int(float(x)) for x in self.trafolar.get().replace(";", ",").split(",") if x.strip())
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
