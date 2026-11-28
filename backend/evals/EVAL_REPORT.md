# MeetMind AI — Automated Evaluation Report

- **Timestamp (UTC):** `2026-11-26T09:03:37.711243+00:00`
- **LLM Model:** `qwen2.5:7b`
- **Embedding Model:** `BAAI/bge-m3` (`1024-dim`)

## Ringkasan Metrik Kualitas AI

| Komponen Pipeline | Metrik Evaluasi | Hasil | Target PRD |
| :--- | :--- | :---: | :---: |
| **1. Speech-to-Text (WhisperX)** | Word Error Rate (WER) | **23.53%** | < 15.0% |
| **1. Speech-to-Text (WhisperX)** | Character Error Rate (CER) | **5.88%** | < 8.0% |
| **2. Structured Extraction** | Action Item F1-Score | **100.0%** (P: 100.0% / R: 100.0%) | > 85.0% |
| **2. Structured Extraction** | Presisi Timestamp ($\le 3	ext{s}$) | **100.0%** | > 90.0% |
| **2. Anti-Halusinasi Guard** | False Positive Rate (Obrolan Non-Rapat) | **0.0%** | 0.0% |
| **3. Cross-Meeting RAG** | Retrieval Hit Rate@3 (`BAAI/bge-m3`) | **100.0%** | > 85.0% |
| **3. Cross-Meeting RAG** | Kepatuhan Format Sitasi `[Judul - MM:SS]` | **100.0%** | 100.0% |
| **3. Cross-Meeting RAG** | LLM-as-a-Judge Faithfulness | **4.5 / 5.0** | $\ge 4.0$ |
| **3. Cross-Meeting RAG** | LLM-as-a-Judge Answer Relevance | **5.0 / 5.0** | $\ge 4.0$ |
