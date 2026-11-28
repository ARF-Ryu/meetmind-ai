# MeetMind AI — Intelligent Meeting & Action Engine

![Python](https://img.shields.io/badge/Python-3.11-3776AB?logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-0.115+-009688?logo=fastapi&logoColor=white)
![Next.js](https://img.shields.io/badge/Next.js-App_Router-000000?logo=nextdotjs&logoColor=white)
![Qdrant](https://img.shields.io/badge/Qdrant-Vector_DB-DC244C)
![WhisperX](https://img.shields.io/badge/WhisperX-Pyannote_4.1-6366F1)
![License](https://img.shields.io/badge/License-MIT-green)

**MeetMind AI** adalah platform *Meeting Intelligence* dan *Autonomous Action Engine* berbasis arsitektur **Local-Hybrid AI** dengan penjagaan **Human-in-the-Loop (HITL)**. Aplikasi ini mengubah rekaman rapat mentah (Bahasa Indonesia & Inggris) menjadi transkrip berlabel pembicara dengan cap waktu tingkat kata, notulensi terstruktur anti-halusinasi, asisten tanya-jawab lintas rapat (*Cross-Meeting RAG*), serta eksekusi tindak lanjut otomatis ke **GitHub Issues**, **Notion**, dan **Email Drafts**.

---

## Arsitektur Sistem

```mermaid
flowchart TD
    UI[Next.js Workspace UI<br/>Click-to-Seek Player • HITL Review • RAG Chat]
    API[FastAPI Async Gateway]
    REDIS[(Redis 7<br/>Celery Broker & Pub/Sub SSE)]
    CELERY[Celery GPU Worker<br/>Sequential VRAM Offloading]
    PG[(PostgreSQL 16<br/>Meetings, Transcripts, HITL State)]
    QDRANT[(Qdrant Vector DB<br/>1024-dim BAAI/bge-m3)]
    LLM[Ollama Local LLM / OpenAI-Compatible API<br/>Instructor + Pydantic & Tool Calling]
    TOOLS[External Integrations<br/>GitHub Issues • Notion API • Email Drafts]

    UI -->|1. Upload Audio/Video| API
    API -->|2. Enqueue Background Job| REDIS
    API <-->|3. Real-time Progress SSE| REDIS
    REDIS -->|4. Consume Task| CELERY

    CELERY -->|5. FFmpeg -> WhisperX -> Wav2Vec2 -> Pyannote| CELERY
    CELERY -->|6. Extract Structured MoM| LLM
    CELERY -->|7. Persist Transcript & Pending Tasks| PG
    CELERY -->|8. Embed Speaker-Turn Chunks| QDRANT

    UI -->|9. Edit / Approve Action Item| API
    API -->|10. Update Status = approved| PG
    UI -->|11. Trigger AI Agent| API
    API -->|12. Enforce HITL Guardrail| PG
    API -->|13. Function Calling| LLM
    LLM -->|14. Execute Approved Tool| TOOLS

    UI -->|15. Cross-Meeting Query| API
    API -->|16. Cosine Search + Metadata Filter| QDRANT
    QDRANT -->|17. Cited Chunks [Title - MM:SS]| LLM
```

---

## Fitur Utama & Keputusan Rekayasa (Engineering Decisions)

- **Multilingual ASR & Speaker Diarization (`WhisperX` + `Pyannote 4.1`)**
  - Normalisasi media otomatis ke `16kHz Mono PCM WAV` menggunakan FFmpeg.
  - *Forced alignment* berbasis `Wav2Vec2` menghasilkan cap waktu tingkat kata untuk sinkronisasi pemutar audio **Click-to-Seek**.
  - **Sequential VRAM Offloading:** Model WhisperX, Wav2Vec2, dan Pyannote dibersihkan dari memori GPU (`gc.collect()` + `torch.cuda.empty_cache()`) secara bertahap sebelum memuat model berikutnya agar stabil pada GPU dengan **4 GB VRAM**.
- **Asynchronous Pipeline & Real-Time SSE**
  - Pemrosesan audio panjang didelegasikan ke **Celery Worker** dengan pembaruan status progres langsung ke antarmuka web via **Redis Pub/Sub** dan *Server-Sent Events* (SSE).
- **Zero-Hallucination Structured Extraction (`Instructor` + `Pydantic`)**
  - Mengekstrak `executive_summary`, `key_topics`, `decisions`, dan `action_items` dengan validasi skema ketat, kutipan bukti sumber (`source_quote`), serta *guardrail* penolakan tugas fiktif pada percakapan kasual.
- **Cross-Meeting RAG dengan Sitasi Interaktif (`BAAI/bge-m3` + `Qdrant`)**
  - Pengelompokan giliran bicara (*speaker-turn chunking*) menggunakan ID deterministik (`uuid5`) sehingga *re-indexing* bersifat *idempotent*.
  - Setiap jawaban dilengkapi tag sitasi `[Judul Rapat - MM:SS]` yang langsung melompat ke detik audio sumber saat diklik.
- **Human-in-the-Loop (HITL) Guarded AI Agent**
  - Seluruh *action item* berstatus awal `pending_review` dan diblokir dari eksekusi agent hingga pengguna menyetujuinya (`approved`) di PostgreSQL sebelum AI Agent menjalankan *function calling* ke GitHub Issues, Notion, atau draf email.

---

## Hasil Evaluasi & Benchmark Kuantitatif

Dievaluasi menggunakan *Automated Evaluation Suite* (`backend/evals/run_eval.py`) dengan model `qwen2.5:7b` dan embedding `BAAI/bge-m3` (`1024-dim`):

| Komponen Pipeline | Metrik Evaluasi | Hasil | Target PRD |
| :--- | :--- | :---: | :---: |
| **1. Speech-to-Text (WhisperX)** | Character Error Rate (CER) | **5.88%** | < 8.0% |
| **1. Speech-to-Text (WhisperX)** | Word Error Rate (WER)* | **23.53%** | < 15.0% |
| **2. Structured Extraction** | Action Item F1-Score | **100.0%** (P: 100% / R: 100%) | > 85.0% |
| **2. Structured Extraction** | Presisi Timestamp ($\le 3\text{s}$) | **100.0%** | > 90.0% |
| **2. Anti-Halusinasi Guard** | False Positive Rate (Obrolan Non-Rapat) | **0.0%** | 0.0% |
| **3. Cross-Meeting RAG** | Retrieval Hit Rate@3 (`BAAI/bge-m3`) | **100.0%** | > 85.0% |
| **3. Cross-Meeting RAG** | Kepatuhan Format Sitasi `[Judul - MM:SS]` | **100.0%** | 100.0% |
| **3. Cross-Meeting RAG** | LLM-as-a-Judge Faithfulness | **4.5 / 5.0** | $\ge 4.0$ |
| **3. Cross-Meeting RAG** | LLM-as-a-Judge Answer Relevance | **5.0 / 5.0** | $\ge 4.0$ |

> *\*Catatan Analisis WER vs. CER: Nilai WER 23.53% disebabkan oleh variasi ejaan percakapan kasual Bahasa Indonesia yang ditranskripsikan secara verbatim oleh WhisperX (misalnya `"kalo"`, `"dateng"`, `"kesini"`) dibandingkan teks referensi baku (`"kalau"`, `"datang"`, `"ke sini"`), sementara tingkat akurasi karakter (CER) mencapai 5.88% (melampaui target < 8.0%).*

### Optimasi Performa Hardware (GPU 4 GB VRAM)
- **Sequential VRAM Offloading + Speaker Turn Merging:** Memangkas waktu pemrosesan audio 120 detik dari **451.08s (`RTF 3.76x`)** menjadi **311.01s (`RTF 2.59x`)** (lebih cepat **31%**) sekaligus menyatukan 37 potongan transkrip terfragmentasi menjadi **17 giliran bicara utuh**.

---

## Struktur Proyek

```text
meetmind-ai/
├── .github/workflows/ci.yml       # GitHub Actions CI (Docker, Ruff, Pytest, Next.js Build)
├── docker-compose.yml             # PostgreSQL 16, Redis 7, & Qdrant Vector DB
├── backend/
│   ├── app/
│   │   ├── api/v1/endpoints/      # REST & SSE Endpoints (meetings, rag, agents)
│   │   ├── core/                  # Config & Celery App
│   │   ├── db/                    # SQLAlchemy Models (HITL state) & Qdrant Client
│   │   ├── schemas/               # Pydantic Contracts
│   │   ├── services/              # AudioProcessor, LLMExtractor, RAGService, ActionAgent
│   │   └── workers/               # Celery Background Worker + Redis Pub/Sub
│   ├── evals/                     # Automated AI Evaluation Suite & Golden Dataset
│   └── tests/                     # Unit & Schema Sanity Tests
└── frontend/
    └── src/
        ├── app/page.tsx           # 3-Column Interactive Workspace
        ├── components/            # AudioPlayer, ActionItemsPanel, RagChatPanel
        └── lib/api.ts             # API Client & SSE Stream Subscriber
```

---

## Panduan Instalasi & Menjalankan Lokal

### 1. Jalankan Infrastruktur Database & Vector Store
```bash
docker compose up -d
```
- **PostgreSQL:** `127.0.0.1:5433` (`meetmind_db`)
- **Redis:** `127.0.0.1:6379`
- **Qdrant Dashboard:** `http://localhost:6333/dashboard`

### 2. Jalankan Backend API & Celery Worker
```bash
cd backend
cp .env.example .env
# Isi HF_TOKEN dan konfigurasi LLM pada file .env

python -m venv .venv
.\.venv\Scripts\Activate.ps1

# Instal PyTorch CUDA terlebih dahulu agar tidak tertimpa build CPU
pip install torch==2.8.0 torchaudio==2.8.0 torchvision==0.23.0 --index-url [https://download.pytorch.org/whl/cu128](https://download.pytorch.org/whl/cu128)
pip install -r requirements.txt

# Terminal 1: FastAPI Server
uvicorn app.main:app --reload --port 8000

# Terminal 2: Celery Worker (Windows)
celery -A app.core.celery_app:celery_app worker --loglevel=info --pool=solo
```

### 3. Jalankan Frontend Next.js
```bash
cd frontend
npm install
npm run dev
```
Buka **`http://localhost:3000`** untuk mengakses dashboard utama atau **`http://127.0.0.1:8000/docs`** untuk dokumentasi OpenAPI interaktif.

### 4. Menjalankan Automated Evaluation Suite
```bash
cd backend
python evals/run_eval.py
```