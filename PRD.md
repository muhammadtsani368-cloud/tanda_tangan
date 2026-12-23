# Product Requirements Document (PRD): Aplikasi Pendeteksi Tanda Tangan Asli dan Palsu

- **Konteks Proyek:** Projek Akhir Mata Kuliah *Image Processing*
- **Referensi Teknis:** `rancangan_dan_rekomendasi_proyek_pendeteksi_tanda_tangan.md`
- **Stack Utama:** Flutter (Mobile Client) + Python FastAPI (Backend & ML/CV Engine) + SQLite (Database Backend, mode WAL)
- **Status:** Draft v1.2

---

## 1. Executive Summary

### Problem Statement
Verifikasi keaslian tanda tangan pada dokumen fisik secara visual oleh manusia bersifat subjektif, lambat, dan rentan keliru saat menghadapi variasi alami tulisan tangan maupun pemalsuan terampil (*skilled forgery*). Di sisi lain, foto tanda tangan dari kamera ponsel memiliki banyak *noise* dunia nyata (bayangan kertas, sudut miring, perbedaan pencahayaan, dan orientasi EXIF) sehingga membutuhkan *pipeline* *image processing* dan komparasi fitur yang terukur.

### Proposed Solution
Membangun aplikasi mobile **Flutter** yang terhubung ke backend **Python (FastAPI)** untuk memverifikasi tanda tangan *offline* (foto dokumen kertas) secara *writer-independent* menggunakan *pipeline* *preprocessing* **OpenCV** dan model **Siamese Network**, dengan metadata pemilik, vektor *embedding*, serta riwayat verifikasi tersimpan di **SQLite** pada backend. Sistem diposisikan sebagai **alat bantu skrining (*decision-support tool*)** dengan keluaran 3 zona keputusan (Terindikasi Asli, Meragukan, Terindikasi Palsu).

### Success Criteria
1. **Akurasi Model (EER In-Dataset):** Mencapai *Equal Error Rate* (**EER <= 10%**) dan **ROC-AUC >= 0.92** pada evaluasi *in-dataset* (*writer-disjoint* pada dataset yang sama, mis. CEDAR), dengan pelaporan eksplisit nilai **FAR** (*False Acceptance Rate*) dan **FRR** (*False Rejection Rate*), serta laporan terpisah untuk evaluasi lintas-dataset dan uji dunia nyata.
2. **Ketahanan Preprocessing:** Minimal **90%** foto sampel uji dari kamera HP pada kondisi asumsi awal (**kertas polos tanpa garis tabel atau stempel yang menimpa tanda tangan, dengan pencahayaan ruang normal**) berhasil melewati tahap koreksi EXIF, *adaptive thresholding*, pembersihan komponen terhubung, dan *auto-crop* tanpa memotong goresan tinta utama.
3. **Waktu Respons End-to-End:** Proses verifikasi (`POST /verify`) dari unggah gambar di Flutter hingga hasil tampil di layar selesai dalam **<= 3 detik** pada jaringan lokal/Wi-Fi untuk gambar yang telah dikompresi di klien (maks sisi panjang `1280 px`, <= 5 MB).
4. **Efisiensi Registrasi:** Pemilik tanda tangan baru dapat didaftarkan hanya dengan **3–5 sampel** foto tanpa perlu melatih ulang (*retraining*) model AI.
5. **Keandalan Penyimpanan:** **100%** transaksi registrasi, riwayat verifikasi, dan penghapusan tercatat konsisten di SQLite (mode WAL dengan `PRAGMA foreign_keys = ON`) tanpa menyimpan gambar mentah sebagai BLOB dan tanpa menyisakan *orphan file*.

---

## 2. User Experience & Functionality

### User Personas
1. **Operator / Mahasiswa Penguji (Primary User):** Pengguna tunggal (*single-user*) yang mengambil foto tanda tangan dari dokumen fisik menggunakan kamera HP untuk mendaftarkan profil referensi dan menguji keaslian tanda tangan baru.
2. **Dosen Penguji / Evaluator Akademik (Secondary Stakeholder):** Mengevaluasi efektivitas *pipeline* *image processing* (visualisasi tahapan *preprocessing* OpenCV dan studi ablasi), metrik model (FAR, FRR, EER), serta kelancaran integrasi sistem Flutter–Python–SQLite saat demo.

### User Stories & Acceptance Criteria

#### US-1: Registrasi Profil Pemilik Tanda Tangan
> Sebagai operator, saya ingin mendaftarkan nama pemilik beserta 3–5 foto tanda tangan aslinya agar sistem memiliki referensi pembanding tanpa harus melatih ulang model.

**Acceptance Criteria:**
- Pengguna memasukkan nama pemilik (wajib, panjang **2–100 karakter setelah `trim()`** spasi awal/akhir; **nama pemilik duplikat diizinkan** dan dibedakan secara unik melalui `owner_id` serta `created_at` pada daftar pemilik) dan memilih/memotret **3 hingga 5 gambar** tanda tangan asli.
- Aplikasi menampilkan panduan bingkai kamera (*overlay* persegi panjang), menyediakan fitur *crop* manual, serta melakukan kompresi/resize sisi klien ke **maksimal sisi panjang `1280 px` dengan kualitas JPEG `85%`** sebelum gambar dikirim.
- Endpoint `POST /owners/register` memvalidasi ukuran file secara bertahap (*chunked*, maks 5 MB -> `413`), format MIME/*magic bytes* (`JPEG`/`PNG` -> `415`), menjalankan koreksi EXIF, *preprocessing* OpenCV, dan ekstraksi *embedding* seluruh sampel **di memori terlebih dahulu**, lalu menyimpan file permanen (mentah JPEG/input tervalidasi, *preprocessed* **PNG lossless**) serta metadata dan *embedding* (`BLOB` `float32`) ke SQLite.
- Menerapkan mekanisme **all-or-nothing** untuk error parsial: jika jumlah sampel < 3 atau > 5, nama tidak valid setelah `trim()`, atau ada minimal 1 foto yang gagal diproses (tidak ditemukan piksel tinta setelah filter *noise*), seluruh registrasi dibatalkan tanpa menyimpan file maupun baris database, dan API mengembalikan HTTP `400` berisi daftar indeks/urutan foto yang gagal beserta alasannya agar operator cukup mengganti foto yang bermasalah.

#### US-2: Verifikasi Tanda Tangan Uji
> Sebagai operator, saya ingin memotret atau memilih 1 foto tanda tangan uji dan memilih pemilik referensi agar sistem menampilkan skor kemiripan, penanda ambang batas, status keaslian, serta tahapan *preprocessing*-nya.

**Acceptance Criteria:**
- Pengguna memilih profil pemilik yang sudah terdaftar, lalu mengambil foto (dengan *overlay* bingkai + *crop*) atau memilih gambar dari galeri; aplikasi otomatis mengompresi/resize gambar ke **maksimal sisi panjang `1280 px` dengan kualitas JPEG `85%`** sebelum diunggah.
- Klien Flutter mengirim `include_stages=true` secara **default** pada mode demo/aplikasi utama (dengan *toggle* opsional untuk mematikannya guna menghemat penyimpanan) agar keempat tahapan tetap tersedia saat membuka ulang riwayat.
- Endpoint `POST /verify` mengembalikan: `history_id`, `similarity_score` (`0–100%`), `distance`, `decision` (3 zona: `GENUINE` / `UNCERTAIN` / `FORGED`), objek `thresholds` (`t_bawah`, `t_atas`, `t_eer`, `d_genuine_max`, `d_forged_min`), `model_version`, `preprocessed_image_url`, `reference_image_url` (sampel referensi pemilik dengan jarak cosinus paling dekat ke `mean_embedding`, plus opsi array `reference_image_urls`), serta 4 URL pratinjau tahapan (**Original -> Grayscale -> Thresholded -> Auto-Crop & Pad**) saat `include_stages=true`.
- UI menampilkan hasil dalam **<= 3 detik**, merender *gauge*/bar skor dengan garis penanda ambang dinamis dari objek `thresholds` (tanpa *hardcode*, sehingga jelas mengapa skor numerik 60%–80% bisa tetap berstatus `FORGED`), menampilkan perbandingan *side-by-side* gambar uji vs referensi pemilik serta 4 tahapan *preprocessing*, dan menyertakan label *disclaimer* singkat bahwa hasil bersifat alat bantu skrining.
- Setiap hasil verifikasi otomatis tersimpan ke tabel `verification_history` di SQLite.

#### US-3: Manajemen Daftar Pemilik, Riwayat Verifikasi & Konfigurasi Server
> Sebagai operator, saya ingin mengelola daftar pemilik, meninjau detail atau menghapus riwayat pengujian, serta mengatur alamat server lokal agar demo berjalan lancar di jaringan berbeda.

**Acceptance Criteria:**
- Halaman Daftar Pemilik (`GET /owners`) menampilkan `owner_id`, nama, jumlah sampel, dan tanggal registrasi; mendukung hapus profil (`DELETE /owners/{owner_id}`) beserta seluruh sampel, riwayat, dan file gambar terkait secara aman.
- Halaman Riwayat (`GET /history`, default `limit=20`, `offset=0`) menampilkan total data (`total`) dan daftar ringkasan pengujian terbaru terurut waktu menurun (`history_id`, `owner_id`, `owner_name`, `similarity_score`, `decision`, `thumbnail_url`, `created_at`).
- Membuka detail riwayat (`GET /history/{history_id}`) menampilkan gambar uji, `reference_image_url` paling representatif (dan opsional `reference_image_urls` untuk geser antar sampel) secara *side-by-side* melalui `GET /files/{category}/{filename}`, gambar *preprocessed*, skor, jarak, keputusan 3 zona, objek `thresholds`, `model_version`, serta 4 tahapan *preprocessing* bila tersimpan.
- Pengguna dapat menghapus satu entri riwayat (`DELETE /history/{history_id}`) beserta file gambar uji, *preprocessed*, dan 2 file perantara *stages* miliknya tanpa menghapus profil atau sampel referensi pemilik.
- Tersedia layar/kolom pengaturan alamat IP/URL server FastAPI di aplikasi Flutter yang tersimpan persisten di penyimpanan lokal (`shared_preferences`) dilengkapi tombol uji koneksi ke `GET /health` sehingga tidak perlu *rebuild* APK saat berpindah jaringan Wi-Fi atau hotspot.

### Non-Goals
- **Tidak membangun sistem autentikasi / multi-user** (login, role, manajemen sesi).
- **Tidak mendukung tanda tangan digital di layar (*online signature*)** beserta fitur tekanan/kecepatan pena.
- **Tidak menjalankan inferensi AI secara lokal di HP** (TFLite/ONNX atau embed runtime Python di APK).
- **Tidak menyimpan file gambar mentah sebagai BLOB di SQLite.**
- **Tidak memberikan vonis forensik/hukum mutlak** (aplikasi hanya alat bantu skrining).

---

## 3. AI System Requirements

### Tool & Pipeline Requirements
- **Image Processing (`Pillow` + `OpenCV / cv2`):**
  1. **Koreksi Orientasi EXIF:** Muat gambar mentah dengan koreksi orientasi EXIF kamera ponsel (mis. Pillow `ImageOps.exif_transpose`) sebelum konversi ke array OpenCV agar foto potret tidak masuk miring 90 derajat.
  2. **Grayscale & Reduksi Noise:** Konversi ke *grayscale* 1 kanal dan terapkan *Gaussian/Median Blur* ringan.
  3. **Segmentasi Tinta:** Terapkan **Adaptive Thresholding** (atau *Otsu Thresholding*) yang menghasilkan konvensi warna **tinta hitam (`0`) di atas latar kertas putih (`255`)** untuk menghilangkan bayangan kertas dan variasi pencahayaan.
  4. **Filter Noise Relatif & Auto-Crop:** Lakukan **inversi sementara** (`tinta = 255`, `latar = 0`) -> jalankan filter komponen terhubung (`cv2.connectedComponentsWithStats`) dengan ambang luas minimum dinyatakan sebagai **rasio relatif terhadap luas citra** (`min_area_ratio`, mis. `0.0002`–`0.0005` dari total piksel `H × W`, bukan angka piksel absolut) agar konsisten lintas resolusi antara dataset publik dan foto kamera HP -> hitung *bounding box* piksel tinta menggunakan `cv2.findNonZero` -> potong (*crop*) area tanda tangan -> kembalikan ke konvensi **tinta hitam (`0`) di atas latar putih (`255`)**. Jika tidak ada piksel tinta tersisa setelah filter, lempar error validasi (`HTTP 400`).
  5. **Resize & Padding:** *Resize* ke dimensi standar model (`224x224` px untuk MobileNetV2/ResNet-18 atau `155x220` px) dengan *aspect-ratio preserving white padding* (`255`).
- **Rencana Eksperimen Representasi Input:** Melakukan perbandingan eksperimental pada Fase 1 antara input **biner murni** (hasil *adaptive thresholding*) vs. input **grayscale dengan *background removal*** (latar belakang dijadikan putih `255` menggunakan *mask* hasil segmentasi, sementara piksel tinta mempertahankan intensitas *grayscale* asli agar informasi gradasi ketebalan/tekanan tinta tidak hilang). Varian dengan EER validasi terbaik dipilih untuk model final.
- **Model Arsitektur & Kompatibilitas Input:**
  - **Siamese Network** berbasis PyTorch dengan *backbone* ringan (**ResNet-18** atau **MobileNetV2** *pretrained* ImageNet), menghasilkan vektor *embedding* berdimensi **128 atau 256**.
  - **Kompatibilitas Input Backbone Pretrained:** Citra 1 kanal hasil *preprocessing* diduplikasi menjadi **3 kanal RGB** disertai normalisasi *mean/std* ImageNet (`mean=[0.485, 0.456, 0.406]`, `std=[0.229, 0.224, 0.225]`), **atau** layer `conv1` backbone dimodifikasi ke `in_channels=1` dengan inisialisasi rata-rata bobot 3 kanal RGB.
- **Fungsi Loss & Keselarasan Distance Metric:**
  - Gunakan **Triplet Loss** atau **Contrastive Loss**.
  - Jika memakai *Euclidean distance* (`L2`) pada *loss*, karena seluruh *embedding* di-L2-normalisasi berlaku relasi eksak $\|a - b\|_2^2 = 2(1 - a \cdot b)$ sehingga minimisasi kuadrat jarak Euclidean selaras secara monoton dengan minimisasi *Cosine Distance*; **atau** gunakan `TripletMarginWithDistanceLoss` berbasis *cosine distance* agar fungsi *loss* selaras langsung dengan metrik inferensi.
- **Matematika Embedding & Normalisasi (dengan Guard Pembagian Nol $\varepsilon = 10^{-12}$):**
  - Setiap vektor *embedding* sampel $e_i$ wajib melalui **L2-normalization**:
    $$\hat{e}_i = \frac{e_i}{\max(\|e_i\|_2,\ \varepsilon)}, \quad \varepsilon = 10^{-12}$$
  - *Embedding* referensi pemilik (`mean_embedding`) dihitung dari rata-rata $\mu = \frac{1}{N}\sum_{i=1}^{N}\hat{e}_i$ lalu dilakukan **L2-normalization ulang**:
    $$\bar{e} = \frac{\mu}{\max(\|\mu\|_2,\ \varepsilon)}, \quad \varepsilon = 10^{-12}$$
  - Saat verifikasi, *embedding* gambar uji juga dinormalisasi ($\hat{e}_{\text{uji}}$), kemudian dihitung:
    - **Cosine Similarity:** $s = \hat{e}_{\text{uji}} \cdot \bar{e} \in [-1, 1]$
    - **Cosine Distance (`distance`):** $d = 1 - s \in [0, 2]$
    - **Skor Kemiripan (`similarity_score`, skala `0–100%`):**
      $$\text{similarity\_score} = \text{clip}\left(\frac{s + 1}{2} \times 100,\ 0,\ 100\right) = \text{clip}\left(\left(1 - \frac{d}{2}\right) \times 100,\ 0,\ 100\right)$$
- **Dataset Pelatihan & Validasi:**
  - Tahap awal / validasi *pipeline*: **CEDAR** Signature Dataset.
  - Tahap penguatan generalisasi & uji lintas-dataset: **BHSig260** (dan/atau **GPDS**) yang mencakup pemalsuan terampil (*skilled forgery*).
  - Pembagian data ketat berbasis *writer-disjoint* (penulis pada data uji tidak pernah muncul pada data latih) dengan rasio 70% latih / 15% validasi / 15% uji.

### Evaluation Strategy
- **Pemisahan Target Metrik Evaluasi:**
  1. **Evaluasi In-Dataset (*Writer-Disjoint* pada dataset yang sama, mis. CEDAR):** Target **EER <= 10%** dan **ROC-AUC >= 0.92**, dengan pelaporan lengkap **FAR** dan **FRR**.
  2. **Evaluasi Lintas-Dataset (*Cross-Dataset*, mis. latih CEDAR -> uji BHSig260):** Dilaporkan terpisah (nilai FAR, FRR, EER, ROC-AUC) disertai analisis *domain shift* (perbedaan gaya tulisan, resolusi, dan jenis pena), tanpa memaksakan target kaku <= 10%.
  3. **Uji Dunia Nyata (*Real-World Sanity Check*):** Minimal **30 sampel uji** dari foto kamera HP (kombinasi asli dan tiruan dari minimal 5 relawan) yang dilaporkan terpisah (FAR, FRR, EER empiris) disertai analisis *domain shift* kamera HP dan evaluasi kualitas *preprocessing* OpenCV.
- **Kalibrasi 3 Zona Keputusan (Konsisten pada Skala Skor & Jarak):**
  - Tentukan ambang optimal $T_{\text{EER}}$ pada skala `similarity_score` (`0–100%`) yang dikonversi dari ambang jarak optimal $d_{\text{EER}}$ pada kurva validasi.
  - Tetapkan margin zona abu-abu $\Delta$ (misal $\Delta = 5$ poin persentase), sehingga:
    - Pada skala skor (`0–100%`): $T_{\text{bawah}} = \max(0,\ T_{\text{EER}} - \Delta)$ dan $T_{\text{atas}} = \min(100,\ T_{\text{EER}} + \Delta)$ dengan $T_{\text{bawah}} < T_{\text{EER}} < T_{\text{atas}}$.
    - Pada skala jarak (`distance` $d \in [0, 2]$): $d_{\text{genuine\_max}} = 2\left(1 - \frac{T_{\text{atas}}}{100}\right)$ dan $d_{\text{forged\_min}} = 2\left(1 - \frac{T_{\text{bawah}}}{100}\right)$, sehingga berlaku **`d_genuine_max < d_forged_min`** (karena jarak lebih kecil berarti lebih mirip):
      - **Terindikasi Asli (`GENUINE`):** $\text{similarity\_score} > T_{\text{atas}}$ (ekuivalen $d < d_{\text{genuine\_max}}$)
      - **Meragukan / Perlu Cek Manual (`UNCERTAIN`):** $T_{\text{bawah}} \le \text{similarity\_score} \le T_{\text{atas}}$ (ekuivalen $d_{\text{genuine\_max}} \le d \le d_{\text{forged\_min}}$)
      - **Terindikasi Palsu (`FORGED`):** $\text{similarity\_score} < T_{\text{bawah}}$ (ekuivalen $d > d_{\text{forged\_min}}$)
- **Rencana Studi Ablasi (*Image Processing*):**
  Untuk membuktikan kontribusi *pipeline* OpenCV pada laporan akhir mata kuliah *Image Processing*, dilakukan pengujian ablasi pada **30 sampel foto kamera HP nyata**. Secara default, skenario **Tanpa Preprocessing OpenCV** menguji **model terlatih yang sama** dengan input *resize/pad* langsung (untuk mengukur dampak langsung penghilangan *preprocessing* saat inferensi); bila ingin mengisolasi *distribution mismatch* saat pelatihan, dapat ditambahkan baris baseline terpisah yang ikut dilatih tanpa *preprocessing* agar perbandingan metrik FAR/FRR/EER tetap sah secara akademik.

| Skenario Pengujian (30 Sampel Foto Kamera HP) | Model yang Diuji | FAR (%) | FRR (%) | EER (%) | Catatan Analisis |
| :--- | :--- | :---: | :---: | :---: | :--- |
| **Tanpa Preprocessing OpenCV** (Resize/Pad langsung) | Model final terlatih yang sama *(opsional: + baseline latih tanpa preprocessing)* | *TBD* | *TBD* | *TBD* | Mengukur dampak bayangan, latar kertas, & margin kosong |
| **Dengan Preprocessing OpenCV — Biner Murni** | Model final (biner) | *TBD* | *TBD* | *TBD* | Mengukur efek *adaptive thresholding*, filter komponen relatif, & *auto-crop* |
| **Dengan Preprocessing OpenCV — Grayscale + Background Removal** | Model final (grayscale bg-removed) | *TBD* | *TBD* | *TBD* | Perbandingan pelestarian gradasi ketebalan tinta |

---

## 4. Technical Specifications

### Architecture Overview
```text
[Flutter Mobile App]
  (Kamera + Overlay, Crop, Resize 1280px/JPEG 85%, Pengaturan IP Server, Dio HTTP)
        │  HTTP/JSON + Multipart Image (LAN / Wi-Fi)
        ▼
[Python FastAPI Backend]
  ├── Image Preprocessing Service (EXIF Transpose -> Grayscale -> Threshold -> Filter Komponen Relatif & Auto-Crop -> Resize/Pad)
  ├── ML Inference Engine (PyTorch Siamese Network -> L2-Norm Embedding -> Cosine Distance & Score 0–100% + Thresholds)
  ├── Local File Storage (uploads/samples/, uploads/verifications/, uploads/preprocessed/, uploads/stages/)
  └── SQLite Database (WAL mode + PRAGMA foreign_keys=ON via SQLModel / sqlite3)
```

- **Format Penyimpanan File di Server:**
  - Foto mentah terkompresi yang sudah dikoreksi EXIF (`uploads/samples/` raw dan `uploads/verifications/`): disimpan sebagai **JPEG** (atau sesuai format input tervalidasi).
  - Citra hasil pemrosesan (`uploads/preprocessed/` serta `grayscale` dan `thresholded` di `uploads/stages/`): disimpan sebagai **PNG lossless** agar tepi tinta biner tidak mengalami artefak kompresi.
- **Efisiensi File `include_stages=true` (Tanpa Duplikasi):**
  - URL `original` merujuk langsung ke file di `uploads/verifications/` (versi sudah dikoreksi EXIF).
  - URL `autocrop_pad` merujuk langsung ke file di `uploads/preprocessed/`.
  - Folder `uploads/stages/` **hanya menyimpan 2 file perantara**: `grayscale` dan `thresholded` (PNG lossless). Kolom `stage_images_json` di SQLite hanya menyimpan path 2 file perantara tersebut (`{"grayscale": "...", "thresholded": "..."}`), sedangkan API menyusun 4 URL lengkap secara otomatis.
- **Alur Registrasi Aman (`POST /owners/register`, *All-or-Nothing*):**
  1. Validasi `name` (setelah `trim()`, 2–100 karakter) dan jumlah file (3–5).
  2. Untuk seluruh file: validasi ukuran secara bertahap/*chunked* (`<= 5 MB`), validasi MIME/*magic bytes*, koreksi EXIF, *preprocessing* OpenCV, dan ekstraksi *embedding* L2-normalized **seluruhnya di memori terlebih dahulu** tanpa menulis file permanen ke disk. Jika ada ≥ 1 sampel gagal, langsung kembalikan kode error yang sesuai (`400`/`413`/`415`) beserta indeks gagal.
  3. Hitung `mean_embedding` L2-normalized, lalu tulis file fisik permanen ke disk.
  4. Bungkus `INSERT` SQLite (`owners` & `signature_samples`) dalam blok `try/except`: apabila transaksi database gagal/*rollback*, hapus kembali seluruh file fisik baru yang baru ditulis agar tidak meninggalkan *orphan file*.
- **Alur Verifikasi (`POST /verify`):**
  - Validasi `owner_id` (`404` bila tidak ada), ukuran file *chunked* (`413`), dan MIME/*magic bytes* (`415`) -> jalankan *pipeline* OpenCV (simpan 2 file perantara di `uploads/stages/` bila `include_stages=true`) -> ekstrak *embedding* uji L2-normalized -> baca `mean_embedding` (`numpy.frombuffer(..., dtype=np.float32)`) -> hitung `distance`, `similarity_score`, dan `decision` 3 zona -> pilih `reference_image_url` paling representatif (sampel dari `signature_samples` dengan jarak cosinus terkecil ke `mean_embedding`) -> simpan log ke `verification_history` -> kembalikan JSON lengkap termasuk `thresholds` dan `model_version`.

### Integration Points

#### Aturan Kode Status HTTP Global
- **`200 OK` / `201 Created`**: Permintaan berhasil.
- **`400 Bad Request`**: Validasi bisnis gagal (nama kosong atau di luar 2–100 karakter setelah `trim()`, jumlah sampel != 3–5, tidak ada piksel tinta terdeteksi setelah filter *noise*, parameter query tidak valid).
- **`404 Not Found`**: `owner_id`, `history_id`, atau file pada `/files/{category}/{filename}` tidak ditemukan.
- **`413 Content Too Large`**: Ukuran file melebihi batas **5 MB** (dicek secara bertahap/*chunked* saat membaca stream agar tidak membebani RAM).
- **`415 Unsupported Media Type`**: MIME type atau *magic bytes* file bukan `JPEG` atau `PNG`.

#### REST API Endpoints (FastAPI)
| Method | Endpoint | Input | Output Utama | Kode Error Utama |
| :--- | :--- | :--- | :--- | :--- |
| `GET` | `/health` | - | Status server, status model termuat, & `model_version` (`200 OK`) | - |
| `POST` | `/owners/register` | `name` (form, `trim()`, 2–100 kar, duplikat diizinkan), `files[]` (3–5 gambar) | `owner_id`, `name`, `sample_count`, `created_at` (`201 Created`) | `400` (termasuk daftar indeks gagal), `413`, `415` |
| `GET` | `/owners` | - | Daftar pemilik terdaftar (`owner_id`, `name`, `sample_count`, `created_at`) | - |
| `DELETE` | `/owners/{owner_id}` | `owner_id` (path) | Konfirmasi penghapusan profil, sampel, riwayat, & file fisik terkait | `404` |
| `POST` | `/verify` | `owner_id` (form), `file` (1 gambar), `include_stages` (opsional bool, default `false`; klien Flutter default `true`) | `history_id`, `similarity_score`, `distance`, `decision`, `thresholds` (`t_bawah`, `t_atas`, `t_eer`, `d_genuine_max`, `d_forged_min`), `model_version`, `preprocessed_image_url`, `reference_image_url` (terdekat ke `mean_embedding`, + opsional `reference_image_urls[]`), `stages` (opsional 4 URL: `original`, `grayscale`, `thresholded`, `autocrop_pad`) | `400`, `404`, `413`, `415` |
| `GET` | `/history` | `limit` (default `20`), `offset` (default `0`) | `total`, `limit`, `offset`, `items[]` (`history_id`, `owner_id`, `owner_name`, `similarity_score`, `decision`, `thumbnail_url`, `created_at`) | `400` |
| `GET` | `/history/{history_id}` | `history_id` (path) | Detail riwayat: `history_id`, `owner_id`, `owner_name`, `test_image_url`, `reference_image_url` (terdekat ke `mean_embedding`, + opsional `reference_image_urls[]`), `preprocessed_image_url`, `similarity_score`, `distance`, `decision`, `thresholds`, `model_version`, `stages` (bila tersedia), `created_at` | `404` |
| `DELETE` | `/history/{history_id}` | `history_id` (path) | Konfirmasi penghapusan 1 entri riwayat beserta file uji, *preprocessed*, & 2 file perantara *stages* terkait | `404` |
| `GET` | `/files/{category}/{filename}` | `category` (`samples`/`verifications`/`preprocessed`/`stages`), `filename` (UUID) | Stream file gambar tervalidasi untuk tampilan *side-by-side* & pratinjau tahapan di Flutter (tanpa *directory listing* bebas) | `400`, `404` |

#### Skema Database SQLite & Integritas Data
Wajib mengeksekusi konfigurasi berikut pada **setiap koneksi database** (karena `ON DELETE CASCADE` tidak aktif secara default di SQLite):
```sql
PRAGMA journal_mode = WAL;
PRAGMA foreign_keys = ON;
PRAGMA busy_timeout = 5000;
```

1. **`owners`**:
   - `id` (INTEGER PK AUTOINCREMENT)
   - `name` (TEXT NOT NULL — sudah di-`trim()`, 2–100 karakter; duplikat diizinkan)
   - `mean_embedding` (**BLOB** NOT NULL — serialisasi array `float32` via `numpy.tobytes()`, dibaca kembali via `numpy.frombuffer(blob, dtype=np.float32)`)
   - `created_at` (DATETIME NOT NULL)
2. **`signature_samples`**:
   - `id` (INTEGER PK AUTOINCREMENT)
   - `owner_id` (INTEGER NOT NULL, FK -> `owners.id` ON DELETE CASCADE)
   - `raw_image_path` (TEXT NOT NULL — JPEG/input tervalidasi)
   - `preprocessed_image_path` (TEXT NOT NULL — PNG lossless)
   - `embedding` (**BLOB** NOT NULL — serialisasi array `float32` via `numpy.tobytes()`)
   - `created_at` (DATETIME NOT NULL)
3. **`verification_history`**:
   - `id` (INTEGER PK AUTOINCREMENT)
   - `owner_id` (INTEGER NOT NULL, FK -> `owners.id` ON DELETE CASCADE)
   - `test_image_path` (TEXT NOT NULL — JPEG sudah dikoreksi EXIF; juga dipakai sebagai stage `original`)
   - `preprocessed_image_path` (TEXT NOT NULL — PNG lossless; juga dipakai sebagai stage `autocrop_pad`)
   - `stage_images_json` (TEXT NULLABLE — JSON berisi 2 path file perantara PNG lossless di `uploads/stages/`: `{"grayscale": "...", "thresholded": "..."}`)
   - `similarity_score` (REAL NOT NULL)
   - `distance` (REAL NOT NULL)
   - `decision` (TEXT NOT NULL: `GENUINE` / `UNCERTAIN` / `FORGED`)
   - `thresholds_json` (TEXT NOT NULL — snapshot `t_bawah`, `t_atas`, `t_eer`, `d_genuine_max`, `d_forged_min` saat verifikasi)
   - `model_version` (TEXT NOT NULL)
   - `created_at` (DATETIME NOT NULL)

**Urutan Penghapusan Aman (Mencegah *Orphan File*):**
Pada `DELETE /owners/{owner_id}` dan `DELETE /history/{history_id}`:
1. Query dan kumpulkan seluruh daftar path file terkait dari database terlebih dahulu (untuk `owners`: file pada `signature_samples` dan `verification_history` milik `owner_id` tersebut; untuk `history`: `test_image_path`, `preprocessed_image_path`, dan 2 path pada `stage_images_json` yang tidak lagi direferensikan baris lain).
2. Hapus baris terkait di database (memanfaatkan `ON DELETE CASCADE` untuk `owners`) lalu lakukan `COMMIT` transaksi.
3. Setelah `COMMIT` berhasil, hapus seluruh file fisik dari disk menggunakan `Path.unlink(missing_ok=True)`.

#### Flutter Client Packages & Konektivitas Demo Lokal
- **Packages:**
  - `camera` & `image_picker`: Pengambilan foto dengan *overlay* panduan bingkai atau pilih dari galeri.
  - `image_cropper`: Pemotongan area tanda tangan sebelum kompresi & unggah.
  - `flutter_image_compress` (atau paket kompresi setara): Resize sisi panjang maks `1280 px` & kompresi JPEG kualitas `85%` di sisi klien.
  - `dio`: Komunikasi REST API multipart upload dengan timeout 15 detik.
  - `shared_preferences`: Menyimpan konfigurasi IP/URL server FastAPI secara persisten di perangkat.
- **Kebutuhan Konektivitas Demo Lokal (HP Flutter -> Laptop FastAPI):**
  - Letakkan `android:usesCleartextTraffic="true"` pada **`android/app/src/debug/AndroidManifest.xml`** (khusus build *debug*), **atau** gunakan **`network_security_config.xml`** yang membatasi HTTP *cleartext* hanya ke rentang IP privat LAN/hotspot (mis. `192.168.0.0/16`, `10.0.0.0/8`) apabila harus membuat build APK *release* untuk demo.
  - Buka aturan *inbound firewall* pada laptop server untuk port FastAPI (mis. TCP port `8000`) dan jalankan Uvicorn dengan `--host 0.0.0.0`.
  - Sediakan layar pengaturan URL server di aplikasi (mis. `http://192.168.x.x:8000`) beserta tombol uji koneksi ke `GET /health` agar tidak perlu *rebuild* APK saat berpindah jaringan.

### Security & Privacy
- **Validasi Input Ketat:** Cek ukuran file secara bertahap (*chunked*) dengan batas maksimal **5 MB/file** (`413`) untuk mencegah *memory exhaustion*, dan tolak file non-gambar melalui validasi MIME type serta *magic bytes* `JPEG`/`PNG` (`415`).
- **Sanitasi File Storage & Akses File:** Simpan seluruh file menggunakan nama acak (`UUID`) tanpa memakai nama file asli dari klien. Endpoint `GET /files/{category}/{filename}` hanya mengizinkan `category` dalam *whitelist* (`samples`, `verifications`, `preprocessed`, `stages`), memvalidasi format nama file ketat (tanpa `..` atau pemisah path), dan menonaktifkan *directory listing* bebas.
- **Privasi Data Biometrik:** Data tanda tangan hanya disimpan di server lokal proyek; fitur hapus pemilik (`DELETE /owners/{owner_id}`) dan hapus riwayat (`DELETE /history/{history_id}`) menghapus tuntas data SQLite dan file fisik dari disk.
- **Transport:** Gunakan HTTPS jika di-deploy di jaringan publik; untuk demo jaringan lokal (LAN/hotspot), batasi akses ke jaringan privat internal.

---

## 5. Risks & Roadmap

### Phased Rollout (Estimasi 12 Minggu / *Target 8–12 Minggu, TBD sesuai jadwal semester*)
- **MVP — Fase 1: Image Processing & Model AI (Minggu 1–4)**
  - Implementasi dan pengujian *pipeline* preprocessing OpenCV (koreksi EXIF, *adaptive thresholding*, filter komponen terhubung berbasis rasio luas relatif, *auto-crop* inversi sementara, *resize/pad*).
  - Eksperimen perbandingan representasi input (biner murni vs. *grayscale* + *background removal*).
  - Training & evaluasi *in-dataset* (*writer-disjoint*) Siamese Network (CEDAR) hingga target **EER <= 10%**, evaluasi lintas-dataset (BHSig260), serta kalibrasi ambang 3 zona (`t_bawah`, `t_atas`, `t_eer`, `d_genuine_max`, `d_forged_min`).
- **MVP — Fase 2: Backend FastAPI & SQLite (Minggu 5–7)**
  - Implementasi lengkap seluruh endpoint (`/health`, `/owners/register` *all-or-nothing* in-memory + rollback file, `/owners`, `DELETE /owners/{owner_id}`, `/verify` dengan `include_stages`, `thresholds`, `model_version`, & pemilihan `reference_image_url` paling representatif, `/history` dengan paginasi `limit=20`/`total`, `GET /history/{history_id}`, `DELETE /history/{history_id}`, dan `GET /files/{category}/{filename}`).
  - Implementasi skema SQLite (`BLOB` `float32`, `WAL`, `PRAGMA foreign_keys = ON`, urutan hapus aman, penyimpanan PNG lossless untuk hasil olahan, serta pemanfaatan ulang file `original` & `autocrop_pad` untuk efisiensi *stages*).
  - Uji integrasi via Swagger UI (`/docs`) termasuk seluruh kode status HTTP (`400`, `404`, `413`, `415`) dan uji awal pada 30 sampel foto kamera HP nyata.
- **MVP — Fase 3: Aplikasi Mobile Flutter (Minggu 8–10)**
  - Implementasi UI registrasi (3–5 sampel + penanganan error per indeks), kamera dengan *overlay* + *crop* + kompresi klien (`1280 px`, JPEG `85%`), layar hasil & detail verifikasi (*gauge* skor dinamis dengan garis ambang dari `thresholds`, *side-by-side* gambar uji vs referensi + pratinjau 4 tahapan *preprocessing* dengan default `include_stages=true`), halaman riwayat berpaginasi, dan layar pengaturan IP server (`shared_preferences`).
  - Konfigurasi konektivitas demo lokal (`debug/AndroidManifest.xml` atau `network_security_config.xml`, firewall laptop) dan pengujian *end-to-end* latensi (<= 3 detik).
- **Fase 4: Buffer Uji Dunia Nyata, Studi Ablasi & Laporan Akhir (Minggu 11–12)**
  - Pelaksanaan final **studi ablasi** (tanpa preprocessing OpenCV vs. dengan preprocessing OpenCV pada model terlatih yang sama) terhadap 30 sampel foto kamera HP nyata.
  - Revisi teknis minor hasil uji demo, dokumentasi hasil FAR/FRR/EER (in-dataset, lintas-dataset, dan dunia nyata), serta penyusunan laporan akhir dan presentasi mata kuliah *Image Processing*.
- **v1.1 (Pasca-MVP / Opsional):** Pengaturan sensitivitas ambang batas (*threshold slider*) untuk demonstrasi *trade-off* FAR vs FRR saat presentasi, serta ekspor laporan evaluasi CSV.
- **v2.0 (Skala Lanjut / Di luar Projek Akhir):** Migrasi database ke PostgreSQL, penambahan autentikasi multi-user, atau konversi model ke TFLite/ONNX untuk mode offline penuh.

### Technical Risks & Mitigasi
| Risiko | Dampak | Mitigasi |
| :--- | :--- | :--- |
| **Domain Shift (Dataset Bersih vs Foto Kamera HP)** | Model akurat di CEDAR tetapi menurun pada foto HP dengan bayangan, orientasi miring, atau beda pencahayaan. | Wajibkan koreksi EXIF, *overlay* bingkai + *crop* di Flutter, *adaptive thresholding* + filter komponen relatif OpenCV, serta augmentasi data (rotasi ringan, variasi kecerahan, *noise*) saat training; laporkan metrik lintas-dataset dan dunia nyata secara terpisah. |
| **Intra-class Variance & Skilled Forgery** | Tanda tangan asli yang sedikit berubah ditolak (FRR tinggi), atau tiruan rapi lolos (FAR tinggi). | Gunakan `mean_embedding` L2-normalized dari 3–5 sampel saat registrasi dan terapkan **3 zona keputusan** (zona Meragukan untuk pengecekan manual) dengan visualisasi garis ambang dinamis dari `thresholds`. |
| **SQLite Write Lock & Orphan Files** | Gagal tulis saat permintaan bersamaan atau file gambar tertinggal di disk saat registrasi gagal / data dihapus. | Aktifkan `PRAGMA journal_mode=WAL;`, `PRAGMA foreign_keys=ON;`, dan `PRAGMA busy_timeout=5000;` pada setiap koneksi; proses seluruh sampel registrasi di memori dulu + rollback file bila `INSERT` gagal; terapkan urutan hapus aman (query path -> hapus DB & commit -> hapus file fisik). |
| **Latensi Upload / Inferensi CPU & Beban RAM** | Waktu respons melebihi 3 detik atau RAM melonjak jika foto HP resolusi tinggi dikirim mentah. | Kompresi/resize gambar di sisi Flutter (maks sisi panjang `1280 px`, kualitas JPEG `85%`), cek batas 5 MB secara *chunked* (`413`) di backend, dan muat model PyTorch sekali saat *startup* FastAPI. |
| **Kendala Koneksi Demo Lokal (HP -> Laptop)** | Aplikasi gagal terhubung ke FastAPI saat demo di kelas karena blokir HTTP Android, firewall, atau IP berubah. | Konfigurasi `usesCleartextTraffic` di `debug/AndroidManifest.xml` (atau `network_security_config.xml` khusus IP privat untuk build release), buka port FastAPI di firewall laptop, dan sediakan layar pengaturan IP server berbasis `shared_preferences` dengan uji `/health`. |

---

## Changelog
- **Draft v1.2 (21 Des 2026):**
  - **Kontrak API & Metadata Respons:** Menetapkan aturan pemilihan `reference_image_url` (sampel dengan jarak cosinus terdekat ke `mean_embedding`, plus opsi `reference_image_urls[]`), menambahkan objek `thresholds` (`t_bawah`, `t_atas`, `t_eer`, `d_genuine_max`, `d_forged_min`) dan `model_version` pada `POST /verify` dan `GET /history/{history_id}`, melengkapi paginasi & field `GET /history` (`limit=20`, `offset=0`, `total`, ringkasan item), merinci kode status HTTP (`400`, `404`, `413` *chunked*, `415`), serta menegaskan aturan `owners.name` (`trim()`, 2–100 karakter, duplikat diizinkan).
  - **Efisiensi Stage, Format File & Rollback:** Menghilangkan duplikasi file `include_stages=true` (reuse `uploads/verifications/` sebagai `original` dan `uploads/preprocessed/` sebagai `autocrop_pad`; `uploads/stages/` hanya menyimpan 2 file perantara `grayscale` & `thresholded`), menetapkan **PNG lossless** untuk hasil olahan dan JPEG/input tervalidasi untuk foto mentah, menjadikan `include_stages=true` default di klien Flutter, serta memperketat *all-or-nothing* `POST /owners/register` (proses di memori dulu + hapus file bila `INSERT` DB gagal).
  - **Ketajaman ML & Image Processing:** Mengganti `d_atas`/`d_bawah` menjadi `d_genuine_max < d_forged_min`, menambahkan guard `eps = 1e-12` pada L2-normalization, memperjelas keselarasan *distance metric* saat training ($\|a - b\|_2^2 = 2(1 - a \cdot b)$ / `TripletMarginWithDistanceLoss`), mengubah filter `cv2.connectedComponentsWithStats` ke rasio luas relatif citra, dan memperjelas protokol perbandingan model pada tabel Studi Ablasi.
  - **Keamanan Demo Android:** Memperjelas penggunaan `android/app/src/debug/AndroidManifest.xml` untuk build debug atau `network_security_config.xml` khusus IP privat untuk build release demo.
- **Draft v1.1 (21 Des 2026):** Penyeragaman endpoint `/owners/register`, penambahan `/history/{history_id}`, `DELETE /history/{history_id}`, `/files/{category}/{filename}`, format `BLOB` `float32`, `PRAGMA foreign_keys = ON`, urutan hapus aman, detail OpenCV (EXIF, inversi *auto-crop*, filter kontur, eksperimen biner vs grayscale), matematika L2-norm & pemisahan target evaluasi, parameter `include_stages=true`, studi ablasi, konektivitas lokal, dan jadwal buffer Minggu 11–12.
- **Draft v1.0 (19 Des 2026):** Penyusunan awal PRD berdasarkan `rancangan_dan_rekomendasi_proyek_pendeteksi_tanda_tangan.md`.
