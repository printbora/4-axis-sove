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
- G-code klasörünü sına ile bu panelin ürettiği klasörü seçin. Sanal GRBL panelin gerçek dönüşüm ve hareket işlevlerini kullanır. Her iki kulenin kopyası için 160 gerçek darbe/mm ve stok 160/400 ölçeği varsayılır. Geometrik hedefler 2 mm'yi geçmeyen adımlara ayrılır. İkinci kule ayrı bir simülasyondur. Kartın dört eksen firmware'i değiştirilmez. Zamanlama, gerçek F, ivme, tork ve adım kaybı modellenmez. Park noktası baştan biliniyor varsayılır. Gerçek tek kule panelinin ±30 mm göreli sınırı bu uzun yol simülasyonuna uygulanmaz.
- Göz sınaması, V1C K01'in 7 mm uzunluğundaki Ø2 mm dar geçidini temel alır. Başlangıç konumundan bağımsız olarak, yanal değişim 2 mm'yi geçerse sıfır çaplı düz bir tel bile sabit boğazı geçemez. Daha küçük açılar için de montaj, gerçek tel çapı ve tel yolu kontrol edilmelidir.

## Zımpara haritaları

Küp haritasında dış yüzey normali boyunca teorik fazlalık, levha haritasında kesit düzlemi içindeki fark gösterilir. Yuzey.csv tüm örnekleri içerir. Yeşil bölgeleri bırakın. Sarı ve turuncu bölgeleri önce ölçün. Kırmızı hedefi aşan payı gösterir. Mor, küpte örtülü yüzeyi veya kanalı, levhada eksik malzemeyi gösterir. Bu noktalarda zımpara uygulamayın. Örnekleme bütün yüzeyler için tolerans garantisi vermez. Fikstür, kesim sırasında atığın kopması, tel sarkması, ısıl genleşme ve gerçek kerf deneyle doğrulanmalıdır.

Test komutları **Sove-CAM.cmd test** ve **Tek-Kule.cmd test**. Yerel kullanıcı dosyalarını sove/tek_kule/isler altında tutun. Bu klasör Git dışında bırakılır.
