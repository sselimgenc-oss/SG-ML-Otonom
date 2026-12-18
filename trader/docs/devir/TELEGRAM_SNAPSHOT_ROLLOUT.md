# Telegram snapshot yayını

Yayıncı kodunu ve ilgili systemd birimlerini birlikte dağıtın. `trader` kullanıcısının `/var/lib/trader-panel/learner` dizinine yazabildiğini, `trader-panel` kullanıcısının okuyabildiğini doğrulayın. Yayıncı tamamlanmış, değişmez bir sürüm hazırlar ve `current` işaretçisini en son değiştirir.

Birimleri değiştirirken çalışan paper yazıcı işlerinin tamamlanmasını bekleyin; etkinleştirme durumlarını koruyun. Dağıtımdan sonra doğrulama için:

```sh
sudo systemctl daemon-reload
sudo systemctl start sg-telegram-snapshot.service
readlink -f /var/lib/trader-panel/learner/current
```

Çıktının beklenen sürüm dizinine işaret ettiğini ve gerekli dosyaların bulunduğunu doğrulayın. Yeni Python kodunu dağıttıktan sonra Telegram servisini yeniden başlatın; ardından yayın zamanlayıcısını etkinleştirin:

```sh
sudo systemctl enable --now sg-telegram-snapshot.timer
sudo systemctl restart sg-telegram-control.service
```

Mevcut piyasa zamanlayıcılarını değiştirmeyin. Yayıncı her 60 saniyede bir yeniden dener ve tarama başlatmaz. `current` ile işaretlenen etkin sürümü elle silmeyin; okuyucular işaretçi değişse bile o sürümü kullanıyor olabilir.

Geri alma için çalışan paper yazıcı işlerinin tamamlanmasını bekleyin ve etkinleştirme durumlarını koruyun. Zamanlayıcıyı devre dışı bırakın, yayıncı kodunu ve ilgili birim dosyalarını geri alın, Telegram servisini yeniden başlatın ve eski düz kopyalama yolunu sürdürün:

```sh
sudo systemctl disable --now sg-telegram-snapshot.timer
sudo systemctl daemon-reload
sudo systemctl restart sg-telegram-control.service
```
