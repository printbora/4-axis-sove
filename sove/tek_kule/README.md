# V1C Tek kule • Windows saha provası

[STL, çok parçalı CAM ve zımpara haritası](CAM.md) için depo kökündeki **Sove-CAM.cmd** dosyasını başlatın veya çevrimdışı panelde **STL / Parçalı kesim** düğmesini seçin.

Bu dal, 7cbb3d5 sürümündeki dört bağımsız eksenli SÖVE GRBL kartını iki motorlu tek kulede denemek içindir. Orijinal firmware, panel ve ayar dosyaları korunur. Bilgisayar motor dönüşümünü bir kez yapar. Karta yazılım yüklenmez, EEPROM'a ayar veya sıfır yazılmaz. İkinci kuleye hareket komutu üretilmez. Kartın diğer sürücüleri ortak etkinleştirme davranışı gösterebilir. İkinci kulenin mekanik durumunu ayrıca kontrol edin.

## Windows'ta açılış

1. Depo kökündeki **Tek-Kule.cmd** dosyasını çift tıklayın. Panel çevrimdışı provada açılır. Herhangi bir COM portu otomatik açılmaz.
2. Önce 0,25 mm oklarını, kareyi, çaprazı ve küçük söve kesitini kart olmadan deneyin. İz, komutla hesaplanan konumdur. Görsel her harekette ekrana sığar.
3. Depo klasöründe bir terminalden `Tek-Kule.cmd test` birim ve panel testlerini çalıştırır. Python 3.10+ ve Tk gerekir. Başlatıcı üst klasörde .venv-sove ortamını kullanır. pySerial 3.5 eksikse önce aynı üst dizindeki Sove-Windows-Kurulum klasöründeki wheel paketini kullanır. Bu paket yoksa pip internet kullanır.
4. Günlükler %LOCALAPPDATA%\SoveCoreXY dizininde tarih bazında birikir. Aynı anda eski paneli, seri monitörü veya başka bir göndericiyi çalıştırmayın.

## Bağlantı ve ilk hareket

Kart MKS GEN L V1.0 / ATmega2560, 115200 baud, $I çıktısı XZUW olmalı. Eski Marlin ve kartta COREXY açık bir derleme kabul edilmez. USB seri portunu açmak kartı sıfırlayabilir. Isıtıcıyı fiziksel olarak ayırın, düşey yükü destekleyin ve donanımsal durdurmayı hazır tutun. Enerji altında sürücü veya motor bağlantısı değiştirmeyin.

| Görev | Donanım | İşaret |
|---|---|---|
| 1. motor | Y sürücü yuvası, GRBL X | turuncu B, X+Z |
| 2. motor | E0 sürücü yuvası, GRBL Z | mavi A, X−Z |
| Sağ referans | D2 / X-max, NC | Pn:X |
| Alt referans | D15 / Y-max, NO | Pn:Z |

1. İlk yön denemesi için gövdeyi her iki yönde de boşluk olacak şekilde yerleştirin. **Yenile** ile COM listesini alın. Kartın portunu seçip **Karta bağlan** deyin. Bluetooth portunu seçmeyin. Otomatik hareket olmaz.
2. Panel $I, $$, $G ve ? verilerini okur, M5 ile ısıtıcı kapama komutu verir. Mevcut saha profilinde $1=255, $5=0, $13=0 ve $20/$21/$22=0 beklenir. Ayarlar farklıysa inceleyin. Kontrolleri geçmek için güvenlik işlevlerini kapatmayın. $3 değeri ekranda gösterilir. İki motorun fiziksel mikro adım oranları eşit olmalı.
3. Önce yalnız sağ, sonra yalnız alt anahtarı en az birer saniye basıp bırakın. İki etiketin de doğru sırayla değiştiğini kontrol edin. Kol temasını gerçek mekanik sınırdan önce doğrulayın. D2 ve D15 türleri depodaki ölçüme göre kabul edilmiştir.
4. Sürücünün gerçek **darbe/mm** değerini seçin. Hesap tam adım/devir × mikro adım / (kasnak diş sayısı × diş adımı). 200 tam adım, 20 diş GT2 ile 1/16 için 80, 1/32 için 160. Bunlar örnektir. $100 ve $101 karttaki eski ölçeklerdir. Panel bunları ayrı ayrı okur. Örneğin 160 ve 400 ayarlı kartta 160 fiziksel darbe/mm ile +1 mm yatay için GRBL'ye X1 Z0.4 göreli iletilir. Böylece iki motorda da 160 darbe hedeflenir.
5. Kontrol kutusunu doğrulayın. 0,25 mm ileri ve geri deneyin. +X sola, +Z yukarı. Eşit çaprazda bir motor durur. Hareket ters veya karışıksa durun. Y/E0 tersleme ve değişim ayarlarını yalnız boşta değiştirin. Her değişiklik konum güvenini sıfırlar. Daha sonra 1 mm ve 10 mm mesafeyi cetvelle kontrol edin.
6. Göreli çalışma alanı ilk noktadan ±30 mm'dir. Küçük denemeler için yeterlidir. Bu, fiziksel makine sınırlarını algılamaz. Sağ ve alt anahtarlar aynı anda basılıyken ve kafa gerçekten o köşedeyken **Sağ altı kaydet** ile yerel X0 Z0 seçebilirsiniz. Referans sonrasında +X ve +Z ile uzaklaşın. Model alanı 500 × 240 mm. Gerçek uç paylarını ölçmeden sınırlara gitmeyin. Otomatik $H yoktur.
7. Hareketler 60 mm/dk nominal hızla, her parça en çok 2 mm olacak şekilde sırayla iletilir. Ara duruşlar vardır. Her parçada Idle ve GRBL eksen sayaçları beklenir. **DUR / Esc** jog iptali isteyip bağlantıyı kapatır. Yeni limit teması, hata veya haberleşme kaybında devam edilmez. Bağlantıyı yenileyin ve mekanik konumu tekrar doğrulayın. Yazılımın seri sorgusu kaçırılan adımları ölçemez. Bağlantı kaybında son komut tamamlanabilir. Yazılım iptali fiziksel acil durdurmanın yerini tutmaz.

## Söve ve CAM

Sabit kesitte önce gerçek ölçülü bir profil DXF'i hazırlayın. Değişken kesitte iki uç konturu, karşılıklı başlangıç ve eşleme noktaları, kule aralığı ve malzeme konumu gerekir. Düz tel yalnız iki uç arasında doğruların taradığı yüzeylere ulaşır. Giriş, çıkış, telin kestiği genişlik ve hız daha sonra malzeme provasında belirlenir.

**X–Z G-code kaydet** seçili örnek profilin mantıksal koordinatlarını G21 G90 G94 ve G1 ile dışarı verir. Dosya varsayılan olarak .nc.txt uzantılıdır. Bu dosyayı mevcut karta doğrudan göndermeyin. Stok GRBL X ve Z'yi ayrı motor konumu olarak yorumlar. Panelde **Dene** düğmesi şekli dönüştürerek çalıştırır. Bu sürümde harici dosya akışı, U/W, otomatik homing ve sıcak kesim yoktur. Tam dört eksene dönmek için paneli kapatın, mekanik kurulumu ve koordinatları baştan doğrulayın. Eski paneli tek kulede doğrudan çalıştırmayın.
