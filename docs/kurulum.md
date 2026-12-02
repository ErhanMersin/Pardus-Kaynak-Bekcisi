# Kurulum ve çalıştırma yönergesi

Pardus Kaynak Bekçisi (PKB) bir systemd **kullanıcı servisi** olarak çalışır. Bu yüzden `systemctl --user` ve `journalctl --user` komutlarında `sudo` **kullanılmaz**. Paket kurmak ve `/etc` altındaki dosyaları değiştirmek için `sudo` gerekir.

Denenen ortam: Pardus 25.2 XFCE (amd64), VirtualBox sanal makinesi.

## 1. Paketi derleme

Elinizde `pkb_0.1.2_all.deb` varsa 2. bölüme geçin.

```bash
sudo apt update
sudo apt install git build-essential debhelper dh-python
git clone https://github.com/ErhanMersin/Pardus-Kaynak-Bekcisi.git
cd Pardus-Kaynak-Bekcisi
dpkg-buildpackage -us -uc -b
```

- `-us -uc`: paketi imzalamaz.
- `-b`: yalnızca kurulabilir (ikili) paketi üretir.

Paket, proje klasörünün bir üst klasöründe oluşur: `../pkb_0.1.2_all.deb`

## 2. Kurulum

Paketin bulunduğu klasörde:

```bash
sudo apt install ./pkb_0.1.2_all.deb
```

Baştaki `./` gereklidir; apt böylece paketi depoda aramak yerine bu dosyayı kurar. Eksik bağımlılıkları (`python3-yaml`, `libnotify-bin` vb.) apt kurar.

Sonda `_apt` kullanıcısının dosyaya erişemediğini söyleyen bir not çıkabilir. Paket ev klasöründe olduğu için görünür, kurulum hatası değildir.

| Dosya | Yer |
|---|---|
| Program | `/usr/share/pkb/pkb/` |
| Ayar dosyası | `/etc/pkb/pkb.yaml` |
| Servis | `/usr/lib/systemd/user/pkb.service` |

## 3. Servisi başlatma

Paket, servisi tüm kullanıcılar için etkinleştirir; sonraki girişlerde kendiliğinden başlar. Root ve giriş ekranı gibi sistem hesaplarında çalışmaz. Açık olan oturumda bir kez elle başlatın:

```bash
systemctl --user daemon-reload
systemctl --user start pkb
```

Kontrol edin:

```bash
systemctl --user is-enabled pkb
systemctl --user is-active pkb
```

Beklenen çıktı: `enabled` ve `active`.

## 4. Uyarıyı deneme

```bash
sudo apt install stress-ng
stress-ng --cpu 1 --timeout 60s
```

Varsayılan ayarlarla, CPU kullanımı 15 saniye boyunca %90'ın üzerinde kalınca "PKB: Yüksek CPU" bildirimi görünür. PKB saniyede bir ölçüm yapar ve süreyi eşiğin aşıldığı ölçüm aralığının başından başlatır. Pardus sanal makinesindeki 10 betikli denemede (0.1.2) uyarıdaki süre 15–16 saniye, yükün başından geçen süre ortanca 15,9 saniye oldu. 10 denemenin 3'ünde sanal makinenin yavaşlaması yüzünden bu süre 17–21 saniyeye çıktı.

## 5. Günlüğü görüntüleme

```bash
journalctl --user -u pkb -n 20 --no-pager   # son 20 kayıt
journalctl --user -u pkb -f                 # canlı izleme (çıkış: Ctrl+C)
journalctl --user -u pkb -p warning         # yalnızca uyarılar ve hatalar
```

## 6. Ayarlar

```bash
sudo nano /etc/pkb/pkb.yaml
systemctl --user restart pkb
systemctl --user is-active pkb
```

Değişiklikler servis yeniden başlatılınca geçerli olur. Çıktı `active` değilse 9. bölüme bakın. Ayar dosyası ortaktır; oturumu açık olan diğer kullanıcılar da kendi servislerini yeniden başlatmalıdır.

| Ayar | Varsayılan | Anlamı |
|---|---|---|
| `interval_s` | 1 | Kaç saniyede bir ölçüm yapılacağı |
| `cpu.threshold_percent` | 90 | Süreç başına CPU eşiği (%100 = bir çekirdeğin tamamı) |
| `cpu.duration_s` | 15 | CPU eşiğinin kaç saniye boyunca aşılması gerektiği |
| `memory.min_available_mb` | 400 | Sistemdeki kullanılabilir bellek eşiği (MB) |
| `memory.duration_s` | 15 | Belleğin kaç saniye boyunca eşiğin altında kalması gerektiği |
| `cooldown_s` | 60 | Aynı süreç için iki CPU uyarısı veya iki bellek uyarısı arasındaki en kısa süre (saniye) |
| `whitelist` | Masaüstü ve sistem süreçleri | CPU uyarısı vermeyecek, bellek uyarısında gösterilmeyecek süreçlerin adları |
| `actions.enabled` | false | Öncelik düşürmeyi açar |
| `actions.dry_run` | true | Deneme modu: yalnızca günlüğe yazar, önceliği değiştirmez |
| `actions.nice_value` | 10 | Uygulanacak nice değeri (0–19, büyük değer = düşük öncelik) |

**Beyaz liste:** Adlar en fazla 15 karakter olabilir. Süreç adlarını görmek için: `ps -eo pid,comm`. Listedeki süreçler CPU uyarısı vermez ve bellek uyarısında "en çok kullanan" olarak gösterilmez. Bellek uyarısı sistem geneline baktığı için bellek azalınca yine de gelir.

**Öncelik düşürme:** Yalnızca CPU uyarısı veren süreçlere uygulanır. Önce `enabled: true` ve `dry_run: true` ile deneyip günlüğü inceleyin. Gerçekten uygulamak için `dry_run: false` yapın. Servis yalnızca kendi kullanıcısının süreçlerini değiştirebilir. Öncelik kendiliğinden eski değerine dönmez; normal kullanıcı da genelde geri yükseltemez, süreci yeniden başlatmak gerekir.

## 7. Durdurma ve otomatik başlatma

Yalnızca bu oturumda durdurmak için (sonraki girişte yeniden başlar):

```bash
systemctl --user stop pkb
```

Kendi kullanıcınız için tamamen kapatmak ve yeniden açmak için:

```bash
systemctl --user mask --now pkb
systemctl --user unmask pkb && systemctl --user start pkb
```

Paket servisi tüm kullanıcılar için etkinleştirdiğinden `systemctl --user disable pkb` tek başına yeterli değildir.

Otomatik başlatmayı tüm kullanıcılar için kapatmak ve yeniden açmak için:

```bash
sudo systemctl --global disable pkb
sudo systemctl --global enable pkb
```

Bu iki komut o anda çalışan servisleri durdurmaz veya başlatmaz, yalnızca sonraki oturumları etkiler.

## 8. Güncelleme ve kaldırma

**Güncelleme:** Yeni paketi 2. bölümdeki gibi kurun (dosya adındaki sürüm değişir), sonra servisi yeniden başlatın. Yeniden başlatmazsanız paket sürümü yeni görünse de servis **eski kodla çalışmaya devam eder**:

```bash
systemctl --user daemon-reload
systemctl --user restart pkb
```

Ayar dosyasını değiştirdiyseniz değişiklikleriniz sorulmadan silinmez. Yeni pakette de bu dosya değiştiyse apt hangisinin kullanılacağını sorar.

**Kaldırma:** Önce servisi durdurun. Oturumu açık olan diğer kullanıcılar da kendi servislerini durdurmalıdır.

```bash
systemctl --user stop pkb
sudo apt remove pkb     # programı kaldırır, ayar dosyasını bırakır
sudo apt purge pkb      # programı ayar dosyasıyla birlikte kaldırır
systemctl --user daemon-reload
```

`remove` ve `purge` komutlarından yalnızca birini seçmeniz yeterlidir. Daha önce `remove` yaptıysanız kalan ayar dosyasını silmek için sonradan `purge` kullanabilirsiniz. Onaylamadan önce `REMOVING` listesinde yalnızca `pkb` olduğunu kontrol edin.

## 9. Sorun giderme

Önce servisin durumuna ve günlüğüne bakın:

```bash
systemctl --user status pkb --no-pager
journalctl --user -u pkb -n 30 --no-pager
```

| Belirti | Olası neden ve çözüm |
|---|---|
| Durum `failed`, günlükte "yapılandırma hatası" | `/etc/pkb/pkb.yaml` içinde hatalı değer var. Günlükteki mesaja göre düzeltip servisi yeniden başlatın. Servis bu hatada kendini yeniden başlatmaz. |
| `Unit pkb.service not found` | `systemctl --user daemon-reload` çalıştırın. Komutta `sudo` kullanmadığınızdan ve paketin kurulu olduğundan emin olun: `dpkg -s pkb` |
| `Unit pkb.service is masked` | `systemctl --user unmask pkb` çalıştırın. |
| Değişiklikler veya yeni sürüm etkili olmuyor | Servisi yeniden başlatın. Sonra `systemctl --user show pkb -p FragmentPath` ile servis dosyasının yolunu kontrol edin. Yol `/usr/lib/systemd/user/pkb.service` olmalıdır; `~/.config/systemd/user/` altındaysa eski bir kopya kullanılıyordur. |
| Günlükte uyarı var, ekranda bildirim yok | `notify-send "Deneme" "PKB"` komutunu deneyin. Bu da görünmüyorsa masaüstünün bildirim ayarlarını (ör. Rahatsız Etme) kontrol edin. |
| Aynı uyarı iki kez geliyor | PKB ayrıca elle çalıştırılıyor olabilir. `pgrep -u "$USER" -af pkb.main` tek satır göstermelidir. |

Servis beklenmedik şekilde sonlanırsa (ör. `SIGKILL`) systemd onu 5 saniye sonra yeniden başlatır.

## 10. Geliştirme: paketi kurmadan çalıştırma

Proje klasöründe:

```bash
sudo apt install python3-yaml libnotify-bin python3-pytest
python3 -m pytest -q tests
python3 -m pkb.main --config config/pkb.yaml --verbose
```

Paket kuruluysa çift uyarı almamak için son komuttan önce servisi durdurun: `systemctl --user stop pkb`. Elle çalıştırılan programı `Ctrl+C` ile kapatın ve servisi `systemctl --user start pkb` ile yeniden başlatın.
