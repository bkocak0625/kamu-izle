# Kamuİzle — ilk sürüm

Günlük tarama, kişisel puan karşılaştırması ve telefonda ilan incelemesi. ChatGPT, OpenAI API, e-posta veya Telegram bağlantısı kullanmaz.

## İlk kurulum
1. https://github.com/signup üzerinden hesap açıp e-postanı doğrula. https://github.com/new üzerinden kamu-izle adlı boş bir Public depo oluştur. Bu seçenek kaynak kodunu ve başlıklar, kısa metinler, bağlantılar dahil tarama verilerini herkese açar. Kişisel JSON, sonuç belgesi veya şifreyi depoya koyma. Herkese açık yayın istemiyorsan bu yöntemi kullanma.
2. Bilgisayarda ZIP’i çıkar. GitHub web sayfasında “uploading an existing file” üzerinden scan.py, sources.json, test_scan.py, README.md ve docs klasörünü köke sürükle ve Commit changes ile kaydet. ZIP’i olduğu gibi yükleme.
3. Gizli klasör için Add file → Create new file. Dosya adı olarak .github/workflows/daily.yml yaz. ZIP’teki Kurulum.txt içeriğinin tamamını yapıştır, Commit changes seç. Git ile yüklediysen ve workflow zaten varsa bu adımı atla.
4. Settings → Pages → Build and deployment → Source altında GitHub Actions seç. Actions → Günlük ilan taraması → Run workflow ile ana dalda ilk çalışmayı başlat. Yeşil tamamlanma işaretini bekle. Pages bölümündeki site bağlantısını aç. Hata olursa Actions içindeki ilk kırmızı adımı incele. Varsayılan dalın yazma ve Pages yayımlama izni olmalı.
5. Telefonda site → Profil ve kullanım → Profil yükle ile özel JSON’u seç. Dosya sadece cihazda okunur. Her tarayıcıda tekrarla. Profil yüklemeden puan süzme kapalıdır. Favoriler ve Başvurdum tarayıcıya özeldir. Kayıtların silinmesiyle kaybolabilir.
6. Günlük görev yaklaşık 07.37 Türkiye saatiyle başlatılır, gecikebilir. Siteyi yenile, son taramayı ve kaynak hatalarını kontrol et. Site kendiliğinden bildirim göndermez. Durdurmak için Actions içinden Disable workflow seç.
## Kapsam
sources.json başlangıç listesidir, ulusal portallar ve seçilmiş kurumlar. Yeni resmî ilan dizinlerini ad ve HTTPS adresiyle ekleyebilirsin. Her belediye, iştirak ve üniversitenin kendi sayfası dahil değildir. İŞKUR haritasındaki dolu iller ve SBB liste sayfası taranır. Kaynaklardaki il, kesin görev yeri olmayabilir. Resmî Gazete bugünkü ve önceki günün ilan dizinini hedefler. Diğer sayfalarda başlığı eşleşen bağlantılar taranır. Dinamik sayfa, PDF ekleri, arşiv, sayfalama, geçici engel ve değişen adresler veri kaybına neden olabilir. Okunamayan belge kaynak sayacında görünür. Başarılı kaynak sayacı içerik bütünlüğü garantisi vermez.
## Yorumlama
Bir kayıt bir ilan bağlantısıdır. Birden fazla kadro, farklı sitelerdeki tekrarlar ve ortak şartlar karışabilir. Kurallar kesin uygunluk kararı vermez. Ana liste, otomatik ek kontrol işareti olmayan aday ilanları gösterir. Ek şart kontrolüne de bak. İlanın aslına tıklayıp unvanı, kontenjanı, ilçeyi, başlangıcı, kapanış saatini, ekleri ve düzeltmeleri doğrula. Son saat yoksa 48 saat filtresi yaklaşık çalışır. Listeye girmeden önce süresi dolan ilanlar arşivlenmez. Önceki veriler son görülmeden itibaren 65 gün tutulabilir. Git geçmişi ayrıca kalır.
Metin eşleştirme PDR ve idari işleri arar, SYDV, fiziki unvanlar ve merkezi yerleştirme ifadelerini eler. KPSS yokluğu varsayılmaz. Puan karşılaştırması yalnızca tanınabilen açık eşiklerde çalışır. Birden fazla puan türü ve özel bölüm şartlarında belgeyi kontrol et. Yaş sınırlaması basit ifadeler için yaklaşık işaretlenir. İkamet süresi, deneyim süresi, belge ve formasyon koşullarını ayrıca doğrula. İlan açmak başvuru yapmaz.
Yerel test: Python 3.12, pip install lxml playwright, python -m unittest. Canlı tarama için Linux bağımlılıkları workflow dosyasında. python scan.py ardından python -m http.server 8000 --directory docs.

## Sürüm 2
- 89 sabit resmî kaynak başlangıç dizini: üç öncelikli ilin 58 ilçe belediyesi, büyükşehirler, seçilmiş bakanlıklar, üniversiteler ve ulusal portallar. İŞKUR işçi listesi belediye şirketlerini de kapsayan bir keşif kaynağıdır. Her iştirakin ayrı sitesi, Türkiye'deki tüm kurumlar ve kaynakların her sayfası kapsanmaz.
- Resmî Gazete için ilk yeni sürüm çalışmasında 14, sonraki veri güncellemelerinde 7 günlük ayrı resmî dizinler hedeflenir. Bir önceki sürümün yanlış kayıtları yeni sürüme taşınmaz. Bağlantı ve ek dosya erişim sorunları kaynak durumu altında raporlanır.
- İlan ve sınav sonucu/hizmet içi duyurusu ayırımı, başvuru tarih aralıkları, başvuru saati, açık KPSS koşulu ve görev yeri ipuçları geliştirilmiştir. Kaynak il etiketi kesin görev yeri sayılmaz. Yalnızca asıl metinde hem başlangıç hem bitiş yakalanırsa açık/yakında listesi kullanılır, diğerleri ayrı tarih doğrulama görünümüne gider. Bir kurumun birden fazla pozisyonu varsa şartlar kadroya göre manuel kontrol edilmelidir. Puan filtresi yalnızca tek, tanınmış 2026 sınav eşiği için eleme yapar. Eksik puan şartı KPSS'siz değildir.
- Kurallar ihtiyatlıdır ve doğru ilanları da kaçırabilir; bu sistem başvuru uygunluğunu garanti etmez. Arayüz kaynak uyarılarını daima gösterir. 20 otomatik regresyon testi vardır. Kod değişiklikleri ilk canlı testi otomatik başlatır; günlük tarama devam eder.

## Sürüm 3
- HTML ve PDF tablosu ile DOCX/XLSX eklerindeki başlık ve satırlar ayrıştırılır. Tablosuz duyurular yalnızca açık unvan/mezuniyet bağlantısıyla aday sayılır; az yapılandırılmış ilanlar kaçabilir.
- KPSS koşulu kadro satırından alınır; sınav yılı belirsizse filtre kesin eleme yapmaz. Tek, açık eşikler yuvarlanmadan tarayıcıdaki kişisel profille karşılaştırılır. Genel şartlar, düzeltmeler, ek koşullar ve görev yeri için asıl ilanı incele. Zorunluluğu açıkça belirlenen bazı belgeler özel profil olumsuz ise elenir.
- Kariyer Kapısı liste bağlantıları beklenir, ayrı ayrıntı sayfalarına gidilir. Okunamayan belgeler ve ekler Actions günlüğünde ve kaynak durumunda raporlanır. PDF çizgili tablo çıkarımı en fazla 30 sayfa, ek sayısı 12, eski taranmış PDF OCR ilk 8 sayfayla sınırlıdır. Bütün Türkiye kaynaklarının ve düzeltme ilanlarının eksiksiz bulunması garanti edilmez.
- benchmarks.json: resmî ilanlardan ayrıntıları kısaltılarak elde edilmiş 57 tarihsel kadro örneği (6 bölüm/unvan eşleşmesi, 51 kapsam dışı). Bu test yalnızca unvan ve mezuniyet kapsamını ölçer; geçmiş puan yılları, yaş, belge, başvuru tarihi ve canlı erişim performansı ölçümden ayrıdır. 57/57 örnek bu ölçütte geçti; çoğunluk negatif örnek olduğundan genel doğruluk oranı olarak yorumlanmamalıdır.
- 31 yerel otomatik test. GitHub Actions yeni sürümü canlıda tarar ve yayımlar; canlı sonuç ayrıca denetlenmelidir.


## V4 — yalnızca başvurusu açık ilanlar

- Kariyer Kapısı RSS sadece keşif kaynağıdır. Kurumun kendi resmî alanındaki ilanı veya doğrulanmış kurum sayfasına ait resmî ekleri incelenir. Kurum merkezinden görev yeri tahmini yapılmaz.
- rss_routes.json içindeki ilan kimliğine özel bağlantılar yalnızca o RSS kaydına uygulanır; yeni kayıtlar kurum adı, başlık ve açık ilan bağlantılarıyla eşleştirilir. Genel başlık tek başına yeterli değildir. Kurum veya ilgili metin bulunamazsa kapsama uyarısı verilir.
- Başlangıç ve bitiş tarihi asıl metinde doğrulanmalı; gelecekte başlayacak, süresi geçmiş, çelişkili veya tarihsiz kayıtlar yayınlanmaz. Son başvuru gününde kapanış saati bilinmiyorsa kayıt gösterilmez. Eski kayıtlar taşınmaz. Kalan açık ilanlar tarayıcıda da kontrol edilir.
- Mevzuat ve genel atama işlemleri sayfaları elenir. İptal/düzeltme işaretleri mümkün olduğunda aynı kaynaktan kontrol edilir; çözülemeyen değişiklikler eşleşen ilanı listeden çıkarır. Kaynak hataları ve RSS doğrulama sayıları tarama durumunda yer alır. Bu sistem eksiksizlik garantisi vermez.
- Puan ve kişisel ek şartlar tarayıcının yerel profilinde değerlendirilir. Başvuru yapılmaz.
