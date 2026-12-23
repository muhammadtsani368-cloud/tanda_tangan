# Backend Pendeteksi Tanda Tangan (Python + OpenCV + PyTorch + FastAPI + SQLite)

Implementasi **Fase 1 (Image Processing & Model AI)** dan **Fase 2 (Backend API & SQLite)** sesuai `PRD.md` (Draft v1.2).

## Setup Lingkungan (Python 3.10+)

```bash
cd backend
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
```

## Menjalankan Unit & API Test

```bash
pytest -v
```

## Fase 1: Training & Evaluasi Model

### 1. Training & Kalibrasi `model_config.json`
Mendukung struktur folder **CEDAR** (`full_org/`, `full_forg/`) maupun struktur folder generik (`<writer_id>/genuine/`, `<writer_id>/forged/`):

```bash
python ml/train.py \
  --dataset-dir path/to/cedar \
  --backbone resnet18 \
  --mode-input grayscale_bg_removed \
  --epochs 20
```

Skrip ini melakukan pembagian *writer-disjoint* (70/15/15), melatih Siamese Network dengan `TripletMarginWithDistanceLoss` (cosine distance), menyimpan bobot ke `weights/siamese_signature.pt`, dan menuliskan ambang terkalibrasi ke `model_config.json`.

### 2. Evaluasi & Tabel Studi Ablasi (30 Foto Kamera HP / Cross-Dataset)

```bash
# Evaluasi tunggal sesuai mode_input di model_config.json
python ml/evaluate.py --dataset-dir path/to/phone_30_samples

# Studi ablasi 3 skenario (Tanpa OpenCV vs Biner vs Grayscale + Background Removal)
python ml/evaluate.py --dataset-dir path/to/phone_30_samples --ablation
```

## Fase 2: Menjalankan Server FastAPI (Demo LAN / Wi-Fi)

```bash
uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
```

- Swagger UI: `http://localhost:8000/docs`
- Pastikan firewall Windows mengizinkan *inbound* TCP port `8000` agar HP Flutter di jaringan Wi-Fi/hotspot yang sama dapat terhubung.
