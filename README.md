# Kamuİzle

[İlanları aç](https://bkocak0625.github.io/kamu-izle/) · [Günlük tarama](https://github.com/bkocak0625/kamu-izle/actions/workflows/daily.yml)

GitHub Actions her gün 04.37 UTC (Türkiye saatiyle 07.37) için planlanır. Çalıştırma gecikebilir. **Run workflow** güncel kaynakları yeniden tarar. Koda bir saatten yeni, doğrulanmış bir tarama sonucu eşlik ettiğinde bu sonuç doğrudan yayımlanabilir. Zamanlanmış ve elle başlatılan taramalar daima kaynaklara yeniden gider. Ücretli API veya ChatGPT çağrısı yapılmaz.

## Sonuçları okuma

- PDR ve idari kadrolar aynı listede. İlanlar gerçek görev yerine göre gruplanır. Görev yeri belirsiz kayıtlar ile işçi ve şirket kadroları ayrı gösterilir.
- Puan ve ehliyet bilgilerini sayfadan kaydet. Filtre yalnızca o tarayıcıda uygulanır. Siteye veya depoya kişisel belge yükleme. Tarayıcı verilerini silmek profili ve favorileri de kaldırır.
- Diğer açık alımlarda kurum ilanı ve başvuru dönemi doğrulanmıştır. Bu bölüm kişiselleştirilmez. Psikolojiyle sınırlı kadrolar PDR kabul edilmez.
- Kapanış saati doğrulanamayan kayıt son gün gösterilmez. Son 48 saat için saat gerekir. Başvurunun başlaması, bitişi ve 36 saatten eski bir tarama tarayıcıda tekrar kontrol edilir.
- Genel şartlar, diploma adı, yaş, bölge, deneyim, sınav ve sertifika gibi koşulları resmî ilan üzerinden kontrol et. Hiçbir işlem otomatik başvuru yapmaz.

## Kapsam

Kaynak listesi sources.json içinde. Son 21 günlük Resmî Gazete dizinleri, İŞKUR listeleri, SBB, Kariyer Kapısı RSS, kurum, belediye ve üniversite sayfaları taranır. ÖSYM merkezi yerleştirmeleri dışarıda tutulur. Kariyer Kapısı başlıkları tek başına yayımlanmaz. Kurum sayfası, duyuru bağlantısı, tarih ve eklerden yararlanılır. rss_routes.json içindeki elle doğrulanmış bağlantılar yalnızca ilgili RSS kimliğinde kullanılır. Hazır notlar tek başına kayıt oluşturmaz.

Kapsam tüm kamu sitelerini garanti etmez. Kapalı sayfalar, eksik ekler, tarama sınırları, OCR, kurumların sayfa değişiklikleri veya eşleşmeyen unvanlar eksik sonuç üretebilir. Tarama durumu bölümünden uyarıları kontrol et. Boş sonuç, uygun ilan bulunmadığını kanıtlamaz.

## Kontrol

Python 3.12 ile bağımlılıklar ve sistem paketleri .github/workflows/daily.yml içinde yer alır. Testler için python -m unittest -v, tam tarama için python scan.py ve yayın kontrolü için python validate.py çalıştırılır. Yayına yalnızca docs klasörü çıkar.

## Sürüm 6

Tarama ayrıntılarında kaynak adına ve hata türüne göre arama yapılabilir. Kaynak sayfasına erişim, belge okuma, ek veya tablo hataları ve Kariyer Kapısı eşleşme sorunları ayrı izlenir. Eksik kaydın kısa kodunu GitHub Actions günlüğünde arayabilirsin. Kaynak başına aday sayısı kişisel filtreler ve son birleştirme öncesindedir.

PDF dosyaları her taramada yeniden indirilir. Aynı içeriğin okunmuş metin ve tablo sonuçları GitHub Actions önbelleğinde yeniden kullanılabilir. Bu klasör siteye yüklenmez. Değişen belge yeniden işlenir. Kaynak sayfası veya başvuru dönemi doğrulanamadığında eski bir eşleşme otomatik taşınmaz.
