# tanda_tangan

Sistem verifikasi tanda tangan offline (foto kertas) berbasis **Flutter** (mobile), **Python FastAPI + OpenCV + PyTorch Siamese Network** (backend), dan **SQLite** (database). Spesifikasi lengkap ada di [`PRD.md`](PRD.md).

## Struktur Proyek

- `backend/` — API FastAPI, preprocessing OpenCV, model Siamese, training/evaluasi, tes (`pytest`).
- `mobile/` — Aplikasi Flutter Android (kamera + overlay, crop, kompresi 1280px/JPEG 85%, verifikasi, kelola pemilik, riwayat, pengaturan server).
- `PRD.md` — Dokumen kebutuhan produk (Draft v1.2).

## Menjalankan Backend

```bash
cd backend
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
```

Cek: buka `http://localhost:8000/health` atau `http://localhost:8000/docs`.
Database SQLite (`backend/data/signatures.db`) dan folder `backend/uploads/` dibuat otomatis saat server pertama kali berjalan.

### Tes Backend

```bash
cd backend
pytest -v
```

### Training & Evaluasi Model (opsional, butuh dataset CEDAR/BHSig260)

```bash
cd backend
python ml/train.py --dataset-dir path/to/cedar --backbone resnet18 --mode-input grayscale_bg_removed --epochs 20
python ml/evaluate.py --dataset-dir path/to/dataset --ablation
```

Tanpa bobot hasil training, backend memakai bobot ImageNet default (`weights_loaded: false`) — cukup untuk uji alur aplikasi, tetapi skor belum terkalibrasi.

## Menjalankan Aplikasi Flutter

```bash
cd mobile
flutter pub get
flutter run
```

Di aplikasi, buka ikon **Pengaturan Server** lalu isi URL backend:

- **HP Android via kabel USB (disarankan):** jalankan `adb reverse tcp:8000 tcp:8000`, lalu isi `http://127.0.0.1:8000`.
- **Android Emulator:** `http://10.0.2.2:8000`.
- **Wi-Fi/LAN:** `http://<IP-Laptop>:8000` (pastikan port 8000 diizinkan di firewall).

Tekan **Simpan & Uji Koneksi (`/health`)** untuk memastikan tersambung.

## Konfigurasi Lokal yang Tidak Di-commit

`.venv/`, `mobile/build/`, `.dart_tool/`, `backend/data/*.db`, `backend/uploads/*`, `backend/weights/`, dan `local.properties` diabaikan lewat `.gitignore`.
