# Söve CAM • Çevrimdışı operatör paneli

**Sove-CAM.cmd** ile başlatın veya komutu bir STL dosya yoluyla çağırın. Python 3.11+, Tk, NumPy, Shapely ve Pillow gerekir. İlk başlatma mevcut Söve sanal ortamını kullanır, eksik CAM paketlerini yerel wheel klasöründen veya PyPI'dan kurar. Tek kule panelindeki **STL / Parçalı kesim** düğmesi çevrimdışıyken kullanılabilir. CAM karta bağlanmaz.

## Hazırlama

1. ASCII veya ikili STL seçin. Birim mm kabul edilir. Boyutları karşılaştırın. Açık, dejenere veya kesişen ağlar iş planını engelleyebilir. Yüz normallerini kontrol edin. Otomatik onarım yoktur. Levhalarda çok küçük kesişim halkaları kesit hesabında elenirse uyarı çıkar. Kaynak STL korunur.
2. **Yatay yatır** en uzun boyu X doğrultusuna taşır. **Orijinal** ilk pozu getirir. Fareyle sürükleme ve tekerlek yalnız kamerayı değiştirir. X±, Y±, Z± derece cinsinden modeli çevirir. Dönüşten sonra tel eksenini kontrol edip planı yeniden hesaplayın.
3. Modeli küpte ortalayın. Küp kenarını, tel gözleri arasındaki mesafeyi ve deneme kesiminden ölçülen tam kanalı girin. 0 mm ideal geometridir. X sola, Z yukarı artar. 500 × 240 mm alan varsayılır. Her bağlamada blok merkezi X250 Z120 ve iki kule arasının ortasıdır. Tüm yerleşimlerin ortak referansını fikstürde işaretleyin.
4. **Küp / sabit tut** ilk yerleşimde bir düz ve en fazla altı eğimli izdüşümü dener. **Gerektiğinde çevir** hedef tutmazsa diğer iki ana yönü de dener. İlk geçişten sonra yalnız tahmini fazlalığı azaltan geçişler eklenir. Bu bir sezgisel aramadır. En iyi çözümü garanti etmez. **Sadece paralel geçiş** tel eğimini kapatır.
5. **Levhalar** önceden ayrılmış parçalar içindir. Yüzler arasında köşeler ve kontur uzunlukları eşlenir. Ara kesitler örneklenir. Program izin verilen kalınlıklar içinde hedef aşılırsa parçayı ikiye böler. Her levhada önce iç profiller işlenir. İç kesim veya birden çok ada için ayrı tel geçirme ve başlangıç gerekir. Farklı levhaları numara sırasıyla A yüzünden B yüzüne dizin. Otomatik malzeme bölme, yapıştırma ve hizalama yapılmaz.

## İş klasörü

Her plan yeni bir klasörde saklanır. **Operatör adımları** ekranında yaklaşımı, park yerini, küp dönüşünü ve iki kule yüzündeki yolu inceleyin. Çevirmeden önce teli çıkarın. Parçanın ilk işaretlerinin kaybolmaması için bağımsız referanslı bir fikstür kullanın. İncelenen satırlar Incelenen.txt dosyasına kaydedilir.

- Operator.html, Plan.json ve Harita klasöründe kurulum, kapalı yol, yaklaşma, dönüş ve PNG çizimleri bulunur.
- 01_XZUW iki kulenin mantıksal koordinatlarıdır. 02_XZ_prova aynı hedeflerin yalnız ilk kuleye izdüşümüdür. Birbirine alternatif iki temsildir. Ham dosyaları bağımsız motorlu GRBL'ye göndermeyin. M5 ile ısıtma kapalıdır. Başlangıç konumuna otomatik güvenli taşıma varsayılmaz.
- Panelde G-code klasörünü sınarken her iki kule ayrı sanal kartlarda denenir. Dönüşümde 160 darbe/mm ve stok eksenlerde 160/400 ölçeği varsayılır. Yazılımdaki en fazla 2 mm'lik jog, park noktasından başlar. Bu deneme tek kule panelindeki ±30 mm göreli sınırı ve kartın dört eksen yazılımını değiştirmez. İki kartın fiziksel senkronizasyonu, ivme, tork ve adım kaybı doğrulanmaz.
- F değeri her iki dosyada da plandaki hızla karşılaştırılır. XZUW için 4 boyutlu yol uzunluğu ve F kullanılarak nominal süre hesaplanır. Karta jog gönderilmez. İlk parka ulaşma, malzemeyi çevirme ve ivmelenme bu süreye girmez.
- V1D küp planında her uçta 10 mm prova payı, köşeler dönerken merkezi çevreleyen kürenin dışında park ve kanalın yarısına ek 0,040 mm geometrik pay vardır. Kanal sıfırsa tel merkezi sınanır. Ø0,40 mm yalnızca soğuk tel çapıdır. Isıl kanalı numuneden ölçün.
- K01 denetimi Ø0,40 mm tel için V1C Ø2 × 7 mm düz boğazı ve V1D Ø2,10 mm radyüslü boğazı ayrı gösterir. Merkezden geçen doğrusal tel varsayılır. Gözde kayma, gerçek yay, fikstür ve makara montajı ayrıca sınanmalıdır.

## Zımpara haritaları

Küp haritasında dış yüzey normali boyunca teorik fazlalık, levha haritasında kesit düzlemi içindeki fark gösterilir. Yuzey.csv tüm örnekleri içerir. Yeşil bölgeleri bırakın. Sarı ve turuncu bölgeleri önce ölçün. Kırmızı hedefi aşan payı gösterir. Mor, küpte örtülü yüzeyi veya kanalı, levhada eksik malzemeyi gösterir. Bu noktalarda zımpara uygulamayın. Örnekleme bütün yüzeyler için tolerans garantisi vermez. Fikstür, kesim sırasında atığın kopması, tel sarkması, ısıl genleşme ve gerçek kerf deneyle doğrulanmalıdır.

Test komutları **Sove-CAM.cmd test** ve **Tek-Kule.cmd test**. Yerel kullanıcı dosyalarını sove/tek_kule/isler altında tutun. Bu klasör Git dışında bırakılır.
