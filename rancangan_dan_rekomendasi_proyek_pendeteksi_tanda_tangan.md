# Rancangan & Rekomendasi: Aplikasi Pendeteksi Tanda Tangan Asli dan Palsu

Dokumen ini merangkum analisis teknis secara objektif serta rekomendasi arsitektur untuk membangun aplikasi verifikasi tanda tangan menggunakan **Flutter**, **Python**, dan **SQLite**.

---

## Bagian 1: Analisis & Brainstorming Objektif

### 1. Pola Integrasi Flutter + Python

Tantangan teknis terbesar dari stack ini adalah cara Flutter (Dart) berkomunikasi dengan ekosistem Machine Learning di Python. Berikut perbandingan tiga pola arsitektur utama:

| Pola Arsitektur | Cara Kerja | Kelebihan | Kekurangan & Risiko |
| :--- | :--- | :--- | :--- |
| **Client-Server (REST API)** | Flutter mengirim gambar ke backend Python (FastAPI/Flask) via HTTP; hasil dikembalikan sebagai JSON. | Bebas memakai library Python apa pun (PyTorch, OpenCV, TensorFlow); ukuran APK tetap kecil; model mudah diperbarui tanpa update aplikasi. | Wajib terhubung internet (atau jaringan lokal); butuh biaya hosting server/VPS; ada latensi pengiriman gambar. |
| **Train di Python, Inferensi di Flutter (Edge AI)** | Model dilatih di Python lalu diekspor ke **TFLite (LiteRT)** atau **ONNX** untuk dijalankan langsung di Flutter. | Bisa berjalan **100% offline**; privasi data tinggi (tanda tangan tidak keluar dari perangkat); tanpa biaya server. | Preprocessing gambar (misalnya fungsi kompleks OpenCV) harus ditulis ulang di Dart atau lewat *plugin* native; ukuran model dibatasi memori HP. |
| **Embed Python di dalam Flutter** | Memasukkan runtime Python langsung ke APK (misalnya via Chaquopy atau Serious Python). | Kode Python bisa langsung dipakai tanpa server dan tanpa konversi model. | Ukuran aplikasi membengkak drastis (150 MB–500 MB+); dukungan iOS sangat terbatas/rumit; waktu *cold start* lambat dan rawan *crash* memori. |

> **Catatan:** Menanamkan runtime Python langsung ke dalam aplikasi mobile jarang disarankan untuk produksi. Pilihan paling rasional adalah **Client-Server** (fleksibilitas Python penuh) atau **Ekspor ke TFLite/ONNX** (offline penuh).

### 2. Evaluasi Pemilihan Database: SQLite

* **Sangat cocok untuk penyimpanan lokal (On-Device):** Jika memakai `sqflite` atau `drift` di Flutter, SQLite adalah standar industri untuk menyimpan profil pemilik, riwayat pengecekan, dan skor kemiripan secara offline.
* **Terbatas untuk server multi-user:** Jika diletakkan di backend Python dan diakses banyak pengguna bersamaan (*concurrent writes*), SQLite rentan mengalami *database locking*. Aman untuk skala tugas akhir, prototipe, atau *single-user*. Untuk skala produksi multi-user, PostgreSQL/MySQL lebih disarankan.
* **Hindari menyimpan gambar mentah (BLOB):** Menyimpan foto beresolusi tinggi langsung di SQLite akan membuat database cepat membengkak dan lambat. Simpan gambar di *file storage* (direktori lokal/server), lalu simpan **path file** dan **vektor fitur (*embedding*)** di SQLite.

### 3. Tantangan Inti Machine Learning & Computer Vision

1. **Offline (Foto Kertas) vs. Online (Goresan Layar):**
   * *Offline:* Lebih realistis untuk dokumen fisik, tetapi lebih sulit karena tidak ada informasi urutan goresan atau tekanan pena.
   * *Online:* Lebih akurat karena merekam koordinat $(x, y)$, kecepatan, dan jeda, tetapi terbatas pada tanda tangan digital di dalam aplikasi.
2. **Klasifikasi Biasa vs. Komparasi (Writer-Independent):**
   * *CNN Klasifikasi:* Kurang praktis karena model harus dilatih ulang (*retraining*) setiap kali ada pengguna baru.
   * *Siamese Network / Triplet Loss:* Mengukur jarak kemiripan (*similarity score*) antara dua gambar. Pengguna baru cukup mendaftarkan 3–5 sampel tanda tangan tanpa *retraining*.
3. **Noise di Dunia Nyata (*Garbage In, Garbage Out*):**
   * Foto kamera HP rentan terhadap bayangan, sudut miring, garis tabel, dan perbedaan tinta. Pipeline *preprocessing* (seperti *adaptive thresholding* dan *auto-crop*) sangat krusial.
4. **Sifat Alami Tanda Tangan & Risiko Error:**
   * Manusia memiliki variasi alami saat menandatangani (*intra-class variance*), sedangkan pemalsu terampil bisa meniru sangat mirip (*low inter-class variance*).
   * Metrik wajib: **FAR (*False Acceptance Rate*)**, **FRR (*False Rejection Rate*)**, dan **EER (*Equal Error Rate*)**.
   * Posisikan aplikasi sebagai **alat bantu skrining (*decision-support tool*)**, bukan penentu vonis forensik mutlak.

---

## Bagian 2: Rekomendasi Implementasi Terbaik

Rekomendasi yang paling seimbang antara akurasi, kemudahan pengembangan, dan performa adalah arsitektur **Client-Server (Flutter + FastAPI Python)** dengan model **Siamese Network** dan **SQLite** sebagai penyimpanan metadata serta *embedding*.

### 1. Tech Stack yang Direkomendasikan

| Komponen | Pilihan Utama | Alasan Teknis |
| :--- | :--- | :--- |
| **Mobile App** | **Flutter** (`camera`, `image_cropper`, `dio`) | Memberikan panduan bingkai kamera (*overlay*) agar pengguna memotret secara lurus dan fokus. |
| **Backend & ML Engine** | **Python + FastAPI** | Ringan, cepat untuk REST API, dokumentasi otomatis (`/docs`), dan mendukung penuh ekosistem PyTorch/OpenCV. |
| **Image Processing** | **OpenCV (`cv2`)** | Standar paling matang untuk membersihkan bayangan kertas, menghapus latar belakang, dan menstandarkan ukuran gambar. |
| **Model AI** | **Siamese Network** (backbone **MobileNetV2** / **ResNet-18**) | *Writer-independent*, cukup 3–5 sampel registrasi per orang tanpa *retraining*. |
| **Database** | **SQLite** (`sqflite` di Flutter **atau** `SQLModel` + mode `WAL` di Python) | Cukup kuat untuk MVP hingga skala menengah tanpa perlu *setup* server database terpisah. |

### 2. Pola Penempatan SQLite

* **Pola A — SQLite di Backend Python (Direkomendasikan untuk MVP/Skripsi):**
  1. Flutter mengirim 3–5 foto sampel asli ke endpoint `/register` di FastAPI.
  2. Python memproses gambar dengan OpenCV, mengekstrak *embedding* (128 atau 256 dimensi), dan menyimpannya ke **SQLite** bersama `owner_id`, `nama`, dan *path* file gambar.
  3. Saat verifikasi, Flutter mengirim 1 foto uji ke `/verify`. Python membandingkan *embedding* foto uji dengan rata-rata *embedding* referensi menggunakan *Euclidean Distance* atau *Cosine Similarity*.
  4. Aktifkan mode **WAL (*Write-Ahead Logging*)** di SQLite untuk meminimalkan risiko *database locking*.
* **Pola B — SQLite di Flutter (`sqflite` / `drift`):**
  * Gunakan jika backend Python hanya berfungsi sebagai mesin hitung (*stateless*), sedangkan seluruh profil pemilik dan riwayat verifikasi disimpan lokal di perangkat demi privasi.

### 3. Strategi Model, Dataset, dan Preprocessing

* **Dataset Training:** Mulai dengan **CEDAR** untuk validasi awal *pipeline*, lalu tambahkan **BHSig260** atau **GPDS** agar model lebih tahan terhadap variasi tulisan dan pemalsuan terampil (*skilled forgery*).
* **Fungsi Loss:** Gunakan **Triplet Loss** atau **Contrastive Loss**.
* **Pipeline Preprocessing OpenCV Wajib:**
  1. Konversi ke *grayscale* dan terapkan *Gaussian/Median Blur* ringan.
  2. Terapkan **Adaptive Thresholding** (atau *Otsu Thresholding*) untuk memisahkan tinta dari bayangan kertas.
  3. Lakukan *auto-crop* berbasis *bounding box* piksel tinta.
  4. *Resize* ke ukuran tetap (misal `155x220` atau `224x224`) dengan mempertahankan *aspect ratio* (*padding* putih).
* **Keluaran 3 Zona Keputusan (Berdasarkan EER):**
  * **Terindikasi Asli:** Skor kemiripan di atas ambang atas.
  * **Meragukan (Perlu Cek Manual):** Skor di zona abu-abu dekat titik ambang.
  * **Terindikasi Palsu:** Skor di bawah ambang bawah.

### 4. Urutan Eksekusi Bertahap (Roadmap)

1. **Fase 1 (Python & Model):** Bangun *script* preprocessing OpenCV dan latih model Siamese Network di Jupyter/Google Colab hingga nilai **FAR, FRR, dan EER** memuaskan.
2. **Fase 2 (Backend API & SQLite):** Bungkus model ke dalam FastAPI (`/register`, `/verify`, `/history`) dengan SQLite, lalu uji coba via Swagger UI/Postman memakai foto kamera HP sendiri.
3. **Fase 3 (Integrasi Flutter):** Bangun UI Flutter untuk registrasi pemilik, kamera dengan *overlay* panduan, fitur *crop*, tampilan skor + status 3 zona, dan halaman riwayat.