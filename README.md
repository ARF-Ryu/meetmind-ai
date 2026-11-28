# MeetMind AI — Intelligent Meeting & Action Engine

![Python](https://img.shields.io/badge/Python-3.11-3776AB?logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-0.115+-009688?logo=fastapi&logoColor=white)
![Next.js](https://img.shields.io/badge/Next.js-15_App_Router-000000?logo=nextdotjs&logoColor=white)
![Docker](https://img.shields.io/badge/Docker-Compose-2496ED?logo=docker&logoColor=white)
![Qdrant](https://img.shields.io/badge/Qdrant-Vector_DB-DC244C)
![WhisperX](https://img.shields.io/badge/WhisperX-Pyannote_4.1-6366F1)
![License](https://img.shields.io/badge/License-MIT-green)

**MeetMind AI** adalah platform *Meeting Intelligence* dan *Autonomous Action Engine* berbasis arsitektur **Local-Hybrid AI** dengan penjagaan **Human-in-the-Loop (HITL)**. Aplikasi ini mengubah rekaman rapat mentah (Bahasa Indonesia & Inggris) menjadi transkrip berlabel pembicara dengan cap waktu tingkat kata, notulensi terstruktur anti-halusinasi, asisten tanya-jawab lintas rapat (*Cross-Meeting RAG*), serta eksekusi tindak lanjut otomatis ke **GitHub Issues**, **Notion**, dan **Email Drafts**.

---

## Daftar Isi
- [Arsitektur Sistem](#arsitektur-sistem)
- [Fitur Utama & Keputusan Rekayasa](#fitur-utama--keputusan-rekayasa)
- [Hasil Evaluasi & Benchmark](#hasil-evaluasi--benchmark)
- [Struktur Proyek](#struktur-proyek)
- [Prasyarat Sistem](#prasyarat-sistem)
- [Panduan Menjalankan Proyek](#panduan-menjalankan-proyek)
  - [Opsi A: Mode Hybrid (Docker Infra + Local GPU Worker) — Direkomendasikan](#opsi-a-mode-hybrid-docker-infra--local-gpu-worker--direkomendasikan)
  - [Opsi B: Menjalankan Semua Layanan via Docker Compose](#opsi-b-menjalankan-semua-layanan-via-docker-compose)
- [Konfigurasi Environment Variables](#konfigurasi-environment-variables)
- [Ringkasan API Endpoints](#ringkasan-api-endpoints)
- [Menjalankan Automated Evaluation & CI Tests](#menjalankan-automated-evaluation--ci-tests)
- [Lisensi](#lisensi)

---

## Arsitektur Sistem

```mermaid
flowchart TD
    UI["Next.js Workspace UI<br/>Click-to-Seek Player • HITL Review • RAG Chat"]
    API["FastAPI Async Gateway"]
    REDIS[("Redis 7<br/>Celery Broker & Pub/Sub SSE")]
    CELERY["Celery GPU Worker<br/>Sequential VRAM Offloading"]
    PG[("PostgreSQL 16<br/>Meetings, Transcripts & HITL State")]
    QDRANT[("Qdrant Vector DB<br/>1024-dim BAAI/bge-m3")]
    LLM["Ollama Local LLM / OpenAI-Compatible API<br/>Instructor + Pydantic & Tool Calling"]
    TOOLS["External Integrations<br/>GitHub Issues • Notion API • Email Drafts"]

    UI -->|"1. Upload Audio/Video"| API
    API -->|"2. Enqueue Background Job"| REDIS
    API <-->|"3. Real-Time Progress SSE"| REDIS
    REDIS -->|"4. Consume Task"| CELERY

    CELERY -->|"5. FFmpeg → WhisperX → Wav2Vec2 → Pyannote"| CELERY
    CELERY -->|"6. Extract Structured MoM"| LLM
    CELERY -->|"7. Persist Transcript & Pending Tasks"| PG
    CELERY -->|"8. Embed Speaker-Turn Chunks"| QDRANT

    UI -->|"9. Edit / Approve Action Item"| API
    API -->|"10. Update Status = approved"| PG
    UI -->|"11. Trigger AI Agent"| API
    API -->|"12. Enforce HITL Guardrail"| PG
    API -->|"13. Function Calling"| LLM
    LLM -->|"14. Execute Approved Tool"| TOOLS

    UI -->|"15. Cross-Meeting Query"| API
    API -->|"16. Cosine Search + Metadata Filter"| QDRANT
    QDRANT -->|"17. Cited Chunks (Title - MM:SS)"| LLM
```

---

## Fitur Utama & Keputusan Rekayasa

1. **Multilingual ASR & Speaker Diarization (`WhisperX` + `Pyannote 4.1`)**
   - Normalisasi audio/video otomatis ke format standar `16kHz Mono PCM WAV` menggunakan FFmpeg.
   - *Word-level forced alignment* dengan `Wav2Vec2` menghasilkan cap waktu milidetik untuk fitur **Click-to-Seek** antara daftar transkrip, kutipan bukti keputusan, dan pemutar audio.
   - **Sequential VRAM Offloading:** Model WhisperX, Wav2Vec2, dan Pyannote dibersihkan dari memori GPU (`gc.collect()` + `torch.cuda.empty_cache()`) secara bertahap sebelum memuat model berikutnya agar stabil berjalan pada GPU dengan **4 GB VRAM**.
2. **Asynchronous Queue & Real-Time SSE Progress**
   - Pemrosesan audio panjang didelegasikan ke **Celery Worker** dengan pembaruan progres secara *real-time* melalui **Redis Pub/Sub** ke antarmuka web via *Server-Sent Events* (SSE).
3. **Zero-Hallucination Structured Extraction (`Instructor` + `Pydantic`)**
   - Mengekstrak `executive_summary`, `key_topics`, `decisions`, dan `action_items` dengan validasi tipe data ketat, kutipan bukti sumber (`source_quote`), serta *guardrail* penolakan tugas fiktif pada obrolan non-rapat.
4. **Cross-Meeting RAG dengan Sitasi Interaktif (`BAAI/bge-m3` + `Qdrant`)**
   - Pengelompokan giliran bicara (*speaker-turn chunking*) menggunakan UUID deterministik (`uuid5`) sehingga proses *re-indexing* bersifat *idempotent* tanpa duplikasi vektor.
   - Setiap jawaban disertai tag sitasi `[Judul Rapat - MM:SS]` yang langsung melompat ke detik audio sumber ketika diklik di antarmuka web.
5. **Human-in-the-Loop (HITL) Guarded AI Agent**
   - Seluruh *action item* berstatus awal `pending_review` dan diblokir di level API hingga pengguna meninjau serta mengubah statusnya menjadi `approved` di PostgreSQL sebelum AI Agent menjalankan *function calling* ke GitHub Issues, Notion, atau draf email Markdown.

---

## Hasil Evaluasi & Benchmark

Dievaluasi menggunakan *Automated Evaluation Suite* (`backend/evals/run_eval.py`) dengan model LLM `qwen2.5:7b` dan embedding `BAAI/bge-m3` (`1024-dim`):

| Komponen Pipeline | Metrik Evaluasi | Hasil | Target PRD |
| :--- | :--- | :---: | :---: |
| **1. Speech-to-Text (WhisperX)** | Character Error Rate (CER) | **5.88%** | < 8.0% |
| **1. Speech-to-Text (WhisperX)** | Word Error Rate (WER)* | **23.53%** | < 15.0% |
| **2. Structured Extraction** | Action Item F1-Score | **100.0%** (P: 100% / R: 100%) | > 85.0% |
| **2. Structured Extraction** | Presisi Timestamp (<= 3 detik) | **100.0%** | > 90.0% |
| **2. Anti-Halusinasi Guard** | False Positive Rate (Obrolan Non-Rapat) | **0.0%** | 0.0% |
| **3. Cross-Meeting RAG** | Retrieval Hit Rate@3 (`BAAI/bge-m3`) | **100.0%** | > 85.0% |
| **3. Cross-Meeting RAG** | Kepatuhan Format Sitasi `[Judul - MM:SS]` | **100.0%** | 100.0% |
| **3. Cross-Meeting RAG** | LLM-as-a-Judge Faithfulness | **4.5 / 5.0** | >= 4.0 |
| **3. Cross-Meeting RAG** | LLM-as-a-Judge Answer Relevance | **5.0 / 5.0** | >= 4.0 |

> *\*Catatan Analisis WER vs. CER: Nilai WER 23.53% disebabkan oleh variasi ejaan percakapan kasual Bahasa Indonesia yang ditranskripsikan secara verbatim oleh WhisperX (seperti `"kalo"`, `"dateng"`, `"kesini"`) dibandingkan teks referensi baku (`"kalau"`, `"datang"`, `"ke sini"`), sementara akurasi karakter (CER) mencapai 5.88% (melampaui target < 8.0%).*

### Optimasi Performa Hardware (GPU 4 GB VRAM)
- **Sequential VRAM Offloading + Speaker Turn Merging:** Memangkas waktu pemrosesan audio berdurasi 120 detik dari **451.08 detik (`RTF 3.76x`)** menjadi **311.01 detik (`RTF 2.59x`)** (lebih cepat **31%**) sekaligus mengonsolidasikan 37 segmen terfragmentasi menjadi **17 giliran bicara utuh**.

---

## Struktur Proyek

```text
meetmind-ai/
├── .github/workflows/ci.yml       # GitHub Actions CI (Docker, Ruff, Pytest, Next.js Build)
├── docker-compose.yml             # Infrastruktur PostgreSQL 16, Redis 7, & Qdrant
├── LICENSE                        # Lisensi MIT
├── README.md                      # Dokumentasi proyek
├── backend/
│   ├── .env.example               # Template konfigurasi environment backend
│   ├── requirements.txt           # Dependensi Python
│   ├── sample_meeting.mp3         # Sampel audio untuk uji coba cepat
│   ├── app/
│   │   ├── api/v1/endpoints/      # REST & SSE Endpoints (meetings, rag, agents)
│   │   ├── core/                  # Konfigurasi aplikasi & Celery app
│   │   ├── db/                    # Model SQLAlchemy (HITL state) & koneksi Qdrant
│   │   ├── schemas/               # Kontrak skema Pydantic
│   │   ├── services/              # AudioProcessor, LLMExtractor, RAGService, ActionAgent
│   │   └── workers/               # Celery Background Worker + Redis Pub/Sub
│   ├── evals/                     # Automated AI Evaluation Suite & Golden Dataset
│   └── tests/                     # Unit & Schema Sanity Tests
└── frontend/
    └── src/
        ├── app/page.tsx           # Workspace Dashboard 3-Kolom
        ├── components/            # AudioPlayer, ActionItemsPanel, RagChatPanel
        ├── lib/api.ts             # HTTP API Client & SSE Stream Subscriber
        └── types/meetmind.ts      # Tipe data TypeScript
```

---

## Prasyarat Sistem

- **Docker & Docker Compose** (untuk menjalankan PostgreSQL, Redis, dan Qdrant)
- **Python 3.11** & **FFmpeg** (terpasang di system `PATH`)
- **Node.js 20+** & **npm**
- **Ollama** (menjalankan model lokal seperti `qwen2.5:7b`) atau endpoint API yang kompatibel dengan OpenAI
- **Hugging Face Token (`HF_TOKEN`)** dengan akses ke model `pyannote/speaker-diarization-community-1`
- *(Opsional)* **NVIDIA GPU + CUDA 12.x** untuk akselerasi transkripsi WhisperX & diarization (aplikasi otomatis beralih ke mode CPU jika GPU tidak tersedia)

---

## Panduan Menjalankan Proyek

### Opsi A: Mode Hybrid (Docker Infra + Local GPU Worker) — Direkomendasikan

Mode ini sangat disarankan untuk pengembangan lokal di Windows/Linux karena **Celery Worker** dapat mengakses GPU NVIDIA dan Ollama di host secara langsung tanpa *overhead* passthrough GPU di dalam kontainer.

#### 1. Jalankan Infrastruktur Database & Vector Store (Docker)
```bash
docker compose up -d
```
Pastikan ketiga layanan berjalan sehat:
- **PostgreSQL 16:** `127.0.0.1:5433` (Database: `meetmind_db`)
- **Redis 7:** `127.0.0.1:6379`
- **Qdrant Dashboard:** `http://localhost:6333/dashboard`

#### 2. Jalankan Backend FastAPI & Celery Worker
Buka terminal pertama untuk **FastAPI**:
```bash
cd backend
cp .env.example .env
# Edit file .env dan isi HF_TOKEN serta konfigurasi Ollama/LLM Anda

python -m venv .venv
# Windows PowerShell:
.\.venv\Scripts\Activate.ps1
# Linux/macOS:
# source .venv/bin/activate

# Instal PyTorch CUDA terlebih dahulu (untuk pengguna GPU NVIDIA)
pip install torch==2.8.0 torchaudio==2.8.0 torchvision==0.23.0 --index-url [https://download.pytorch.org/whl/cu128](https://download.pytorch.org/whl/cu128)
pip install -r requirements.txt

uvicorn app.main:app --reload --port 8000
```

Buka terminal kedua (aktifkan `.venv` yang sama) untuk **Celery Worker**:
```bash
cd backend
.\.venv\Scripts\Activate.ps1

# Windows (wajib menggunakan --pool=solo):
celery -A app.core.celery_app:celery_app worker --loglevel=info --pool=solo

# Linux/macOS:
# celery -A app.core.celery_app:celery_app worker --loglevel=info
```

#### 3. Jalankan Frontend Next.js
Buka terminal ketiga untuk antarmuka web:
```bash
cd frontend
npm install
npm run dev
```

Akses aplikasi melalui browser:
- **Workspace UI (Next.js):** `http://localhost:3000`
- **Swagger OpenAPI Docs:** `http://127.0.0.1:8000/docs`
- **Health Check (Cek Status Worker & GPU):** `http://127.0.0.1:8000/health`

---

### Opsi B: Menjalankan Semua Layanan via Docker Compose

Jika Anda ingin menjalankan infrastruktur beserta build container dari root proyek:

1. Pastikan file `backend/.env` sudah dibuat dari `backend/.env.example` dan ubah host koneksi antar-kontainer jika menjalankan backend di dalam jaringan Docker:
   - `DATABASE_ASYNC_URL=postgresql+asyncpg://meetmind:meetmind_secret@postgres:5432/meetmind_db`
   - `DATABASE_SYNC_URL=postgresql+psycopg2://meetmind:meetmind_secret@postgres:5432/meetmind_db`
   - `REDIS_URL=redis://redis:6379/0`
   - `QDRANT_URL=http://qdrant:6333`
   - `LLM_BASE_URL=http://host.docker.internal:11434/v1` (untuk mengakses Ollama di mesin host)
2. Jalankan layanan Docker Compose:
   ```bash
   docker compose up -d --build
   ```
3. Untuk menghentikan seluruh kontainer tanpa menghapus data volume:
   ```bash
   docker compose down
   ```

---

## Konfigurasi Environment Variables

Salin `backend/.env.example` menjadi `backend/.env` dan sesuaikan parameter berikut:

| Variabel | Contoh Nilai | Keterangan |
| :--- | :--- | :--- |
| `HF_TOKEN` | `hf_xxxxxxxxxxxx` | **Wajib** untuk mengunduh model diarization `pyannote` |
| `LLM_BASE_URL` | `http://127.0.0.1:11434/v1` | Endpoint Ollama lokal atau API kompatibel OpenAI |
| `LLM_API_KEY` | `ollama` | API key penyedia LLM (`ollama` untuk lokal) |
| `LLM_MODEL` | `qwen2.5:7b` | Model untuk ekstraksi JSON & tool calling |
| `WHISPER_MODEL` | `small` | Ukuran model Whisper (`base`, `small`, `medium`, `large-v3`) |
| `DEVICE` | `auto` | `auto`, `cuda`, atau `cpu` |
| `EMBEDDING_MODEL` | `BAAI/bge-m3` | Model embedding multilingual (1024 dimensi) |
| `EMBEDDING_DEVICE` | `cpu` | Disarankan `cpu` agar tidak berebut VRAM 4 GB dengan Ollama |
| `GITHUB_TOKEN` | *(opsional)* | Personal Access Token GitHub (jika kosong, agent berjalan dalam mode `dry_run`) |
| `GITHUB_REPO` | `username/repo` | Target repositori pembuatan GitHub Issue |
| `NOTION_TOKEN` | *(opsional)* | Integration Secret Notion (jika kosong, agent berjalan dalam mode `dry_run`) |
| `NOTION_DATABASE_ID` | *(opsional)* | ID database Notion untuk penyimpanan tugas |

---

## Ringkasan API Endpoints

| Method | Endpoint | Fungsi |
| :--- | :--- | :--- |
| `GET` | `/health` | Memeriksa status server, perangkat GPU/CPU, dan worker Celery aktif |
| `POST` | `/api/v1/meetings/upload` | Mengunggah file rekaman (`.mp3`, `.wav`, `.m4a`, `.mp4`) ke antrean proses |
| `GET` | `/api/v1/meetings/{id}/stream` | Streaming progres pemrosesan *real-time* via Server-Sent Events (SSE) |
| `GET` | `/api/v1/meetings/{id}` | Mengambil transkrip lengkap, ringkasan, keputusan, dan daftar *action items* |
| `PATCH` | `/api/v1/meetings/action-items/{item_id}/review` | Gerbang **HITL**: menyetujui (`approved`), mengedit, atau menolak tugas |
| `POST` | `/api/v1/rag/index/{meeting_id}` | Mengindeks ulang segmen rapat ke Qdrant Vector DB |
| `POST` | `/api/v1/rag/chat` | Tanya-jawab semantik lintas rapat dengan sitasi waktu klik-lompat |
| `POST` | `/api/v1/agents/action-items/{item_id}/execute` | Mengeksekusi tugas berstatus `approved` via AI Agent Tool Calling |

---

## Menjalankan Automated Evaluation & CI Tests

1. **Automated AI Evaluation Suite (ASR WER/CER, Extraction F1, & RAG Faithfulness):**
   ```bash
   cd backend
   python evals/run_eval.py
   ```
   Hasil evaluasi otomatis tersimpan ke `backend/evals/EVAL_REPORT.md`.

2. **Unit & Schema Sanity Tests (CI):**
   ```bash
   cd backend
   pytest -v tests/test_ci_sanity.py
   ```

---

## Lisensi

Proyek ini didistribusikan di bawah **Lisensi MIT** — lihat file [LICENSE](./LICENSE) untuk detail lengkap. Anda bebas menggunakan, memodifikasi, dan mengembangkan kode ini untuk keperluan pembelajaran maupun portofolio dengan tetap mencantumkan pemberitahuan hak cipta asli.