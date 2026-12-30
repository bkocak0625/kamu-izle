# Kamu İzle

Ankara, Antalya ve Eskişehir'in bütün ilçelerinde başvurusu açık olan kamu alımlarını izler. PDR lisansını veya herhangi bir lisans programını kabul eden kadrolar (4001 ve eşdeğer açık mezuniyet ifadeleri) listelenir. Merkezi yerleştirme yoktur. Puan, ehliyet, yaş ve diğer özel şartlar eleme filtresi değildir; aday resmi ilandan kontrol eder. Görev yeri doğrulanamayan ilanlar listelenmez.

GitHub Actions her gün Türkiye saatiyle 07.37'de taramayı başlatır. Ulusal kaynaklar hedef illerdeki alımları bulabilmek için korunur. İŞKUR taraması üç ille sınırlıdır. Kaynak erişim sorunları ve son tarama bilgileri sitede görünür. Başvuru tarihleri doğrulanamayan veya süresi geçmiş ilanlar aktif listede yer almaz. Belediye şirketi/işçi statüsü ayrıca belirtilir.

Tarayıcı: `docs/index.html`. Veri: `docs/data.js`. Test: `python -m unittest`. Yayın kontrolü: `python validate.py`.

Son başvuru tarihi bugün olan ancak kapanış saati belirtilmeyen uygun adaylar kontrol bekliyor olarak gösterilir ve açık ilan sayısına dahil edilmez. İŞKUR il dizininden kaybolan, son tarihi geçmemiş kayıtlar doğrudan yeniden okunur; güncel dizinde doğrulanamadıkları sürece açık olarak sayılmaz. Açıkça iptal edilen veya son tarihi geçen ilanlar kaldırılır. Geçici ağ hataları için sınırlı ikinci geçiş uygulanır; erişim reddi ve sertifika hataları tekrar yoluyla aşılmaz.


### Kritik kaynak kesintileri

Kariyer Kapısı RSS ve 21 günlük Resmî Gazete dizinlerinin canlı erişim durumu ayrı izlenir. Geçici kesintide son başarılı dizin bağlantıları (RSS 7 gün, Gazete 21 gün) yalnızca yeniden araştırma için kullanılır; eski RSS kayıtları canlı doğrulama sayısına katılmaz. Güncel listeden desteklenmeyen eski bağlantılar kontrol bekler. RSS kesintisinde küratörlü resmî kurum kaynakları doğrudan taranır; yeni ilanların bulunamaması halinde site kısmi tarama uyarısı gösterir. Erişim engeli veya kaldırılmış sayfa etrafından dolaşılmaz.

### 30 Aralık güvenilirlik güncellemesi

- Kariyer Kapısı'nda kurumun tanınması, aynı duyurunun eşleştirilmesi ve şartların doğrulanması ayrı adımlardır. Site, doğrulanamayan kayıtların kurumlarını ve nedenlerini tarama durumunda gösterir. Erişilemeyen kaynaklar, eksik ekler ve şehir dizinleri ayrıca izlenir.
- İŞKUR il listesindeki saat sadece belgeyle bitiş tarihi aynıysa ve saat 00.00 değilse kullanılabilir. Saatler çelişirse erken saate kadar kontrol bekler. Açılış ve kapanışlar İstanbul saatine göre izlenir. Açık kalan sekme görünür durumdayken 15 dakika aralıkla aynı sitedeki veriyi yeniden kontrol eder.
- Resmî Gazete PDF'leri için ayrı üç işçi kullanılır. Güçlü ETag ve önbellekte ilgili metin varsa sunucuya koşullu istek yapılır. Yalnızca o URL için 304 yanıtı alındığında tekrar indirme atlanır. Bağlantı hatası yeni bir doğrulama sayılmaz.
- Günlük çalışma özetinde kaynak kapsamı ve eksiklerin nedenleri yer alır.
