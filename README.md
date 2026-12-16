# Tabela LED Hesap

Corel'de çizilen kutu harf tabelanın SVG dosyasını açar, harflerin içine LED modüllerini yerleştirir ve
malzeme listesini çıkarır: LED tipi başına adet, toplam güç, akım, LED hattı sayısı, trafo seçimi, ek
kablo ve maliyet.

![Program ekranı](docs/ekran-sonuc.png)

![Yakın plan yerleşim](docs/yerlesim-yakin.png)

![Tırnaklı harflerde mini LED](docs/yerlesim-kisikli.png)

### Deneme tasarımları

Farklı boyut ve yazı tiplerinde dört deneme tabelası `ornekler/denemeler/` klasöründe (yazılar eğriye
çevrilmiş, 1:1 mm):

| Tabela | Ölçü | Sonuç |
|---|---|---|
| ECZANE (halka + artı logo, çok kalın yazı) | 3,2 × 0,6 m | 125 büyük LED, 2–3 sıra |
| Selin Güzellik Salonu (italik serif + tırnaklı ince yazı) | 2,4 × 0,8 m | 127 mini LED; Ü/İ noktaları sığmaz |
| YILDIZ İNŞAAT (yıldız logo, 1,1 m harf, 11 m çizgi, ince telefon satırı) | 13,2 × 2,3 m | 1265 büyük + 6 mini; telefon satırı çok ince |
| Çiçekçi Lale (küçük tabela, iki farklı yazı tipi) | 2,3 × 0,3 m | 73 mini LED; iki kelime ayrı değerlendirilir |

![ECZANE](docs/denemeler/eczane.png)
![Selin Güzellik](docs/denemeler/selin-guzellik.png)
![YILDIZ İNŞAAT](docs/denemeler/yildiz-insaat.png)
![Yıldız logo yakın](docs/denemeler/yildiz-yakin.png)
![Çiçekçi Lale](docs/denemeler/cicekci-lale.png)

## Kullanım

1. Corel'de yazıları **eğriye dönüştür** (Ctrl+Q) ve **1:1 ölçüde** SVG olarak dışa aktar.
2. SVG'yi programın penceresine ya da masaüstündeki kısayola sürükleyip bırak. Kurulumda seçersen
   SVG dosyasına sağ tıklayıp **Tabela LED ile hesapla** ile de açabilirsin.
3. Kullanılacak modülleri seç, kasa derinliğini ve kenar payını kontrol et, **HESAPLA**'ya bas.
4. **Raporu kopyala** ile sonucu WhatsApp'a ya da e-postaya yapıştır.

Çizimde mavi büyük LED'i, turuncu mini LED'i gösterir. Hiç LED sığmayan parça kırmızı görünür.
Tekerlekle yakınlaştırılır, sürükleyerek kaydırılır.

## Yerleşim kuralları

Amaç, kapalı kutu harfin yüzeyinde **eşit ışık**: hiçbir bölge diğerinden parlak ya da sönük görünmemeli.

- **Önce büyük LED.** Her harf, kenar payı kadar içeriden düşünülür.
- **Modül sayısı yüzeyden hesaplanır.** Program harfin her bölgesindeki kalınlığı (o noktaya sığan en büyük
  dairenin çapı) ölçer. Kalınlığa göre yan yana kaç sıra gideceğini **sıra aralığına** göre bulur ve
  sıra boyunca **LED aralığı** kadar bir modül sayar. 80 mm kasada sıra aralığı 70 mm, LED aralığı
  100 mm olur. Böylece ~10 cm'ye kadar 1 sıra, 11-17 cm 2 sıra, 18-24 cm 3 sıra gider.
- **Modüller yüzeye eşit yayılır.** Her modül, harf boyunca uzanan kendi payının (LED aralığı × sıra
  genişliği) ortasına oturur. Birleşim yerlerinde yığılma, uçlarda karanlık kalmaz; çizgilerde aralıklar
  eşit, iki uç simetrik olur.
- **Modüller harfin akışını takip eder.** Kablolar büküldüğü için modüller dümdüz dizilmez. Harf kenarına
  paralel yatarlar, kıvrımda ve çapraz bacakta döner. Sığmadıkları yerde önce birkaç santim kaydırılır,
  ancak olmazsa çevrilirler.
- **İki modül arasında en az 1 cm boşluk** kalır (kablo payı). Gövde her zaman kenar payının içindedir.
- LED aralığı ve sıra aralığı sağ panelden değiştirilir. Kasa derinliği değişince önerilen değerlere döner.
- **Her harf tek tip modülle döşenir.** Harf önce büyük LED ile döşenir ve yüzeyinin ne kadarının ışık
  aldığı ölçülür (modül gövdesine sıra aralığı × 0,6 mesafedeki yerler aydınlık sayılır). Büyük LED harfin
  %92'sinden azını aydınlatıyorsa (ince kol, tırnaklı/serifli harf) harf baştan **sadece mini LED** ile
  döşenir ve hangisi daha iyi aydınlatıyorsa o seçilir. Büyüğün hiç sığmadığı parçalar (İ'nin noktası, çok
  dar yüzey) zaten mini LED alır. Mini LED ince kollara sığmak için duvara "dar kenar payı" (2 mm) kadar
  yaklaşabilir.
- **Bir kelimenin harfleri aynı tip LED alır.** Program yan yana duran, aynı satırda ve benzer boydaki
  harfleri kelime olarak gruplar (harf boyu, satır hizası ve harf arası boşluk oranlarına bakar; tabelanın
  ölçüsünden bağımsızdır). Kelimedeki bir harf büyük LED'e uygun değilse kelimenin bütün harfleri mini LED
  ile döşenir, böylece gece harfler aynı görünür. Boyu çok farklı parçalar (İ'nin noktası, yazının yanındaki
  ince çubuk) kendi başına değerlendirilir. Harf arası boşluk harf boyunun %35'inden büyükse yeni kelime
  başlar.
- **Geniş yüzeyler** (logo, yıldız, çok kalın blok): kenar sırası kenarı takip eder, ortası tek yönde düzenli
  sıralarla doldurulur; dağınık açılar gece benekli görünmesin diye kullanılmaz.
- **Çok ince parçalar:** En küçük modülün sığması için yazı en az modül eni + 2 × dar kenar payı (mini LED
  için 19 mm) kalın olmalı. Daha ince yazı, nokta ve aksanlar kırmızı gösterilir ve panelde uyarı çıkar.
- **Işık almayan alanlar çizimde açık kırmızı** gösterilir; sağ panel kaç harfte böyle alan olduğunu yazar.
- Sağ paneldeki "Büyük LED'li harfe de mini LED ekle" anahtarı açılırsa harf karışık döşenir: büyük LED'in
  ışığının ulaşmadığı yerlere aynı harfte mini LED de konur.
- **Hatlar:** Her tip kendi hattında, harf harf ve en yakın komşu sırasıyla bağlanır. Bir hatta en fazla
  20 büyük ya da 25 mini modül olur. Fabrika kablosunun yetmediği her boşluk için ek kablo (%10 payla)
  hesaplanır.
- **Trafo:** Hatlar bölünmeden trafolara dağıtılır. Hiçbir trafo etiket gücünün %70'inden fazla
  yüklenmez ve her grup için bu sınırı sağlayan en küçük trafo seçilir.

Ölçüler, güçler, katsayılar, trafo güçleri ve fiyatlar **Ayarlar** penceresinden değiştirilebilir.
Ayarlar `%APPDATA%\TabelaLED\ayarlar.json` dosyasında saklanır.

### Kayıtlı modüller

| | Büyük LED | Mini LED |
|---|---|---|
| Tip | Samsung 3'lü, IP67, 120 lm | 3'lü çip |
| Ölçü (U×G×Y) | 80 × 20 × 12 mm | 40 × 15 × 10 mm |
| Modüller arası kablo | 90 mm | 50 mm |
| Gerilim / güç / akım | 12 V / 1,2 W / 100 mA | 12 V / 0,8 W / ~67 mA |

## Kurulum dosyası

Her `main` gönderiminde GitHub Actions, Windows'ta Python 3.8 ile programı derler ve
`TabelaLED-Kurulum-x.y.z.exe` dosyasını üretir (**Actions → Windows kurulum dosyası → Artifacts**).
`v1.0.0` gibi bir etiket gönderilirse aynı dosya bir **Release** olarak da yayınlanır.

Python 3.8, Windows 7'yi destekleyen son sürüm olduğu için seçildi. Windows 7'de SP1 ve KB2533623
güncellemesinin kurulu olması gerekir. Kurulum yalnızca 64 bit Windows içindir.

## Geliştirme

```bash
pip install -r requirements.txt pytest
python -m pytest -q
python tabela_led_hesap.py ornekler/riva-market.svg
```

- `tabela_led/svg_okuyucu.py`: SVG'den mm cinsinden harf yüzeyleri
- `tabela_led/yerlesim.py`: modül yerleşimi
- `tabela_led/hesap.py`: hatlar, trafo, malzeme listesi ve maliyet
- `tabela_led/arayuz.py`: masaüstü arayüzü (Tkinter)
- `tabela_led/config.py`: varsayılan modül kütüphanesi ve ayarlar
