# Claude Status Lights

[English](README.md) · **Türkçe**

[Claude Code](https://claude.com/claude-code)'un ne yaptığını terminale bakmadan gör. Hook'lar, olayları Govee LED şeritte ve Razer klavyede aynı anda çizilen ışık efektlerine dönüştürür.

![Şerit ve klavyenin canlı önizlemesiyle Efekt Paneli](docs/panel.png)

| Olay | Efekt |
|---|---|
| Mesaj alındı | 🔵 ortadan dışa iki dalga |
| İş bitti | 🟢 ortadan açılan halkalar |
| Cevap veya izin bekleniyor | 🟠 cevap verene kadar süren dalgalar |
| 2 dakikadır cevap yok | 🟠 dalgalar hızlanır |
| 30 dakika daha cevap yok | 🔴 yavaş kırmızı dalgalar |
| Hata ile durdu | 🔴 kenarlardan ortaya iki halka |

Gösterilecek bir şey kalmayınca şerit önceki rengine ve parlaklığına, klavye de Synapse ayarlarına döner.

## Gerekenler

- Windows ve Python 3.10 veya üstü. Ek paket gerekmez.
- Govee Home uygulamasında **LAN Control** ayarı açık bir Govee şerit. H618C ile geliştirildi, diğer modeller denenmedi.
- İsteğe bağlı: Razer Synapse çalışırken bir Razer klavye.

## Kurulum

1. Depoyu indir:
   ```
   git clone https://github.com/Kaanahmet070/claude-status-lights.git
   ```
2. Şeridin bulunduğunu kontrol et. Adresi otomatik bulunur:
   ```
   python govee_signal.py status
   ```
3. [`hooks.example.json`](hooks.example.json) içindekileri `~/.claude/settings.json` dosyana ekle ve dosya yolunu kendine göre değiştir. Zaten hook'ların varsa bunları yanlarına ekle.

İlk çalıştırmada `config.example.json` dosyasından `config.json` oluşturulur. Birden fazla Govee cihazın varsa şeridin modelini `sku` alanına yaz.

## Efekt Paneli

`panel.bat` dosyasını veya `python panel.py` komutunu çalıştır, sonra <http://127.0.0.1:8765> adresini aç. Renkleri, hızları ve süreleri değiştirebilir, canlı önizlemeyi izleyebilir, efektleri gerçek ışıklarda deneyebilirsin. Panele yalnızca kendi bilgisayarından erişilir.

## Elle deneme

```
python govee_signal.py send done
python govee_signal.py preview wait 8
python govee_signal.py send stop
```

## Nasıl çalışıyor

Her hook, arka plandaki sürece küçük bir mesaj gönderir; süreç yoksa başlatır. Bu süreç aynı efekti iki cihaza birden çizer, iş bitince ikisini de eski haline getirip kapanır. Şerit yerel ağdan, klavye Razer Chroma SDK üzerinden sürülür. Bulut hesabı veya API anahtarı gerekmez.

## Lisans

[MIT](LICENSE). Anthropic, Govee veya Razer ile bağlantısı olmayan, resmî olmayan bir hobi projesidir.
