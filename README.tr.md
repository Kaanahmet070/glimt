# Glimt

[English](README.md) · **Türkçe**

Işıkların, [Claude Code](https://claude.com/claude-code)'un ne yaptığını gösterir: iş bitince yeşil dalgalanır, cevabını beklerken turuncu yanar, sonra eski haline döner.

![Glimt penceresi ve odadaki ışıkların canlı çizimi](docs/glimt.jpg)

| Ne oldu | Ne görürsün |
|---|---|
| Mesaj alındı | 🔵 ortadan dışa iki dalga |
| İş bitti | 🟢 ortadan açılan halkalar |
| Cevabını ya da iznini bekliyor | 🟠 cevap verene kadar sakin dalgalar |
| 2 dakikadır cevap yok | 🟠 dalgalar hızlanır |
| 30 dakika daha cevap yok | 🔴 yavaş kırmızı dalgalar |
| Hata yüzünden durdu | 🔴 kenarlardan ortaya kapanan iki halka |

Bütün renkler, hızlar ve süreler uygulamadan değişir ve gerçek ışıklarda denenir.

## Kurulum

64 bit Windows 10 ya da 11 gerekir.

1. [Releases](https://github.com/Kaanahmet070/glimt/releases/latest) sayfasından zip dosyasını indir ve kalıcı bir klasöre çıkar.
2. `Glimt.exe` dosyasını aç. Program imzalı olmadığı için Windows ilk seferde "Windows kişisel bilgisayarınızı korudu" diyebilir; **Ek bilgi → Yine de çalıştır** ile açılır.
3. **Bağla** düğmesiyle Claude Code'u bağla, sonra **Işıklar** sayfasından ışıklarını ekle.

Güncellemek için saatin yanındaki halkadan Glimt'ten çık ve yeni zip dosyasını eski klasörün üzerine çıkar. Ayarların `data` klasöründe durur ve korunur.

Kaldırmak için Ayarlar'da **Bağlantıyı kes** düğmesine bas, saatin yanındaki halkadan çık, klasörü ve kısayolları sil.

## Işıklar

| Işık | Gereken | Gerçek cihazda denendi mi |
|---|---|---|
| Govee RGBIC şeritler | Govee Home'da LAN Control açık | H618C |
| Razer klavyeler | Razer Synapse çalışıyor | Evet |
| iStrip+ Bluetooth şeritler | Şeridin Bluetooth adresi | Evet |
| Clevo laptop klavyeleri (Monster gibi) | Control Center kurulu | Bir model, tek bölgeli |
| Diğer markaların klavye, fare, fan gibi cihazları | [OpenRGB](https://openrgb.org), SDK sunucusu açık | Henüz değil, yalnızca benzetilmiş sunucuyla |
| [WLED](https://kno.wled.ge) şeritler | Ağındaki adresi | Henüz değil, yalnızca benzetilmiş sunucuyla |
| Home Assistant'taki her şey | Webhook otomasyonu | Henüz değil, yalnızca benzetilmiş sunucuyla |

Başka bir ışığın mı var? [Küçük bir Python dosyası](docs/ADD-A-LIGHT.md) ile eklenir (İngilizce). "Henüz değil" yazanlardan birini denersen [sonucu yaz](https://github.com/Kaanahmet070/glimt/issues).

Sinyaller, ışıklarında ya da onların kendi programlarında kayıtlı ayarları değiştirmez. Sinyal üstte görünür, sonra ışık geri verilir.

## Gizlilik

Her şey bilgisayarında ve kendi ağında kalır. Hesap ya da takip yoktur. Glimt internete yalnızca **Güncelleme ara** düğmesine basınca ya da kendin bir web adresi eklersen çıkar.

## Lisans

[MIT](LICENSE). Hobi projesidir; Anthropic, Govee, Razer ve burada adı geçen diğer üreticilerle bağlantısı yoktur. Geliştirme bilgileri [İngilizce sayfada](README.md#build-it-yourself).
