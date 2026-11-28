import asyncio
import json
import re
import sys
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path

# Pastikan root folder backend masuk ke sys.path
BACKEND_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND_DIR))

import instructor
import jiwer
from openai import AsyncOpenAI
from pydantic import BaseModel, Field

from app.schemas.meeting import TranscriptSegment

DATASET_PATH = Path(__file__).parent / "datasets" / "golden_dataset.json"
REPORT_MD_PATH = Path(__file__).parent / "EVAL_REPORT.md"
EVAL_COLLECTION = "meetmind_eval_benchmark"

class FaithfulnessJudgeOutput(BaseModel):
    faithfulness_score: int = Field(
        ...,
        ge=1,
        le=5,
        description="1-5: Apakah jawaban 100% didukung oleh konteks transkrip tanpa halusinasi?",
    )
    relevance_score: int = Field(
        ...,
        ge=1,
        le=5,
        description="1-5: Apakah jawaban menjawab pertanyaan pengguna secara akurat dan lengkap?",
    )
    reasoning: str = Field(..., description="Penjelasan singkat penilaian")


def normalize_text(text: str) -> str:
    text = text.lower()
    text = re.sub(r"[^\w\s]", " ", text)
    text = re.sub(r"\s+", " ", text).strip()
    return text


def token_overlap_similarity(a: str, b: str) -> float:
    tokens_a = set(normalize_text(a).split())
    tokens_b = set(normalize_text(b).split())
    if not tokens_a or not tokens_b:
        return 0.0
    intersection = tokens_a & tokens_b
    return len(intersection) / max(len(tokens_a), len(tokens_b))


def evaluate_asr(asr_samples: list[dict]) -> dict:
    wer_scores: list[float] = []
    cer_scores: list[float] = []
    details: list[dict] = []

    for sample in asr_samples:
        ref = normalize_text(sample["reference"])
        hyp = normalize_text(sample["hypothesis"])
        sample_wer = round(jiwer.wer(ref, hyp) * 100, 2)
        sample_cer = round(jiwer.cer(ref, hyp) * 100, 2)
        wer_scores.append(sample_wer)
        cer_scores.append(sample_cer)
        details.append(
            {
                "id": sample["id"],
                "wer_percent": sample_wer,
                "cer_percent": sample_cer,
            }
        )

    return {
        "avg_wer_percent": round(sum(wer_scores) / len(wer_scores), 2) if wer_scores else 0.0,
        "avg_cer_percent": round(sum(cer_scores) / len(cer_scores), 2) if cer_scores else 0.0,
        "samples": details,
    }


async def evaluate_extraction(extraction_cases: list[dict]) -> dict:
    from app.services.llm_extractor import StructuredMinutesExtractor
    from app.core.config import settings

    extractor = StructuredMinutesExtractor()
    total_tp = 0
    total_fp = 0
    total_fn = 0
    timestamp_hits = 0
    timestamp_total = 0
    hallucination_cases = 0
    negative_cases = 0
    latencies: list[float] = []

    for case in extraction_cases:
        segments = [
            TranscriptSegment(
                speaker=s["speaker"],
                start=s["start"],
                end=s["end"],
                text=s["text"],
                words=[],
            )
            for s in case["segments"]
        ]

        t0 = time.perf_counter()
        result = await extractor.extract_minutes(segments)
        latencies.append(round(time.perf_counter() - t0, 2))

        if case.get("expect_empty"):
            negative_cases += 1
            if len(result.decisions) > 0 or len(result.action_items) > 0:
                hallucination_cases += 1
            continue

        expected_items = case["expected_action_items"]
        predicted_items = result.action_items
        matched_pred_indices: set[int] = set()

        for exp in expected_items:
            best_idx = -1
            best_sim = 0.0
            for idx, pred in enumerate(predicted_items):
                if idx in matched_pred_indices:
                    continue
                task_sim = token_overlap_similarity(exp["task"], pred.task)
                assignee_match = (
                    normalize_text(exp["assignee"]) in normalize_text(pred.assignee)
                    or normalize_text(pred.assignee) in normalize_text(exp["assignee"])
                )
                combined_score = task_sim + (0.25 if assignee_match else 0.0)
                if combined_score > best_sim:
                    best_sim = combined_score
                    best_idx = idx

            if best_idx != -1 and best_sim >= 0.45:
                total_tp += 1
                matched_pred_indices.add(best_idx)
                timestamp_total += 1
                if abs(predicted_items[best_idx].timestamp_start - exp["timestamp_start"]) <= 3.0:
                    timestamp_hits += 1
            else:
                total_fn += 1

        total_fp += max(0, len(predicted_items) - len(matched_pred_indices))

    precision = total_tp / (total_tp + total_fp) if (total_tp + total_fp) > 0 else 0.0
    recall = total_tp / (total_tp + total_fn) if (total_tp + total_fn) > 0 else 0.0
    f1 = (
        2 * precision * recall / (precision + recall)
        if (precision + recall) > 0
        else 0.0
    )
    ts_accuracy = (
        (timestamp_hits / timestamp_total) * 100 if timestamp_total > 0 else 100.0
    )
    hallucination_rate = (
        (hallucination_cases / negative_cases) * 100 if negative_cases > 0 else 0.0
    )

    return {
        "precision": round(precision * 100, 2),
        "recall": round(recall * 100, 2),
        "f1_score": round(f1 * 100, 2),
        "timestamp_accuracy_within_3s": round(ts_accuracy, 2),
        "hallucination_rate_percent": round(hallucination_rate, 2),
        "avg_latency_seconds": round(sum(latencies) / len(latencies), 2) if latencies else 0.0,
    }


async def evaluate_rag_faithfulness(
    extraction_cases: list[dict], rag_qa_cases: list[dict]
) -> dict:
    from qdrant_client.http import models as qmodels
    from app.db.qdrant import EMBEDDING_DIMENSION, get_qdrant_client
    from app.services.rag_service import format_seconds_to_mmss, get_embedding_model
    from app.core.config import settings

    qdrant = get_qdrant_client()
    embed_model = get_embedding_model()

    # Buat collection sementara khusus evaluasi
    existing = [c.name for c in qdrant.get_collections().collections]
    if EVAL_COLLECTION in existing:
        qdrant.delete_collection(EVAL_COLLECTION)

    qdrant.create_collection(
        collection_name=EVAL_COLLECTION,
        vectors_config=qmodels.VectorParams(
            size=EMBEDDING_DIMENSION,
            distance=qmodels.Distance.COSINE,
        ),
    )

    raw_client = AsyncOpenAI(
        base_url=settings.LLM_BASE_URL,
        api_key=settings.LLM_API_KEY,
    )
    judge_client = instructor.from_openai(raw_client, mode=instructor.Mode.JSON)

    try:
        # Indeks seluruh segmen dari dataset uji
        points: list[qmodels.PointStruct] = []
        idx = 0
        for case in extraction_cases:
            for seg in case["segments"]:
                text = f"{seg['speaker']}: {seg['text']}"
                vec = embed_model.encode(
                    f"Rapat: {case['title']}\n{text}", normalize_embeddings=True
                ).tolist()
                points.append(
                    qmodels.PointStruct(
                        id=str(uuid.uuid5(uuid.NAMESPACE_DNS, f"eval:{idx}")),
                        vector=vec,
                        payload={
                            "meeting_id": case["id"],
                            "meeting_title": case["title"],
                            "speaker": seg["speaker"],
                            "start": seg["start"],
                            "end": seg["end"],
                            "formatted_time": format_seconds_to_mmss(seg["start"]),
                            "text": text,
                        },
                    )
                )
                idx += 1

        qdrant.upsert(collection_name=EVAL_COLLECTION, points=points, wait=True)

        retrieval_hits = 0
        citation_format_hits = 0
        faithfulness_scores: list[int] = []
        relevance_scores: list[int] = []

        citation_regex = re.compile(r"\[.+?\s-\s\d{2}:\d{2}\]")

        for qa in rag_qa_cases:
            q_vec = embed_model.encode(qa["question"], normalize_embeddings=True).tolist()
            search_res = qdrant.query_points(
                collection_name=EVAL_COLLECTION,
                query=q_vec,
                limit=3,
                with_payload=True,
            )

            context_blocks: list[str] = []
            hit_found = False
            for hit in search_res.points:
                p = hit.payload or {}
                if (
                    p.get("meeting_title") == qa["expected_meeting_title"]
                    and abs(float(p.get("start", -99)) - qa["expected_timestamp"]) <= 3.0
                ):
                    hit_found = True
                context_blocks.append(
                    f"[{p.get('meeting_title')} - {p.get('formatted_time')}] {p.get('text')}"
                )

            if hit_found:
                retrieval_hits += 1

            joined_ctx = "\n".join(context_blocks)
            completion = await raw_client.chat.completions.create(
                model=settings.LLM_MODEL,
                temperature=0.1,
                messages=[
                    {
                        "role": "system",
                        "content": (
                            "Jawab HANYA berdasarkan konteks rapat berikut dan sertakan sitasi "
                            "persis dengan format [Judul Rapat - MM:SS]."
                        ),
                    },
                    {
                        "role": "user",
                        "content": f"KONTEKS:\n{joined_ctx}\n\nPERTANYAAN:\n{qa['question']}",
                    },
                ],
            )
            generated_answer = (completion.choices[0].message.content or "").strip()
            if citation_regex.search(generated_answer):
                citation_format_hits += 1

            # LLM-as-a-Judge untuk menilai Faithfulness & Relevance
            verdict = await judge_client.chat.completions.create(
                model=settings.LLM_MODEL,
                response_model=FaithfulnessJudgeOutput,
                max_retries=2,
                temperature=0.0,
                messages=[
                    {
                        "role": "system",
                        "content": (
                            "Anda adalah evaluator RAG objektif. Nilai jawaban AI berdasarkan "
                            "konteks sumber dan jawaban referensi pada skala 1 sampai 5."
                        ),
                    },
                    {
                        "role": "user",
                        "content": (
                            f"PERTANYAAN: {qa['question']}\n"
                            f"KONTEKS SUMBER:\n{joined_ctx}\n"
                            f"JAWABAN REFERENSI: {qa['ground_truth_answer']}\n"
                            f"JAWABAN MODEL: {generated_answer}"
                        ),
                    },
                ],
            )
            faithfulness_scores.append(verdict.faithfulness_score)
            relevance_scores.append(verdict.relevance_score)

        total_qa = len(rag_qa_cases)
        return {
            "retrieval_hit_rate_at_3": round((retrieval_hits / total_qa) * 100, 2),
            "citation_compliance_percent": round((citation_format_hits / total_qa) * 100, 2),
            "avg_faithfulness_5": round(sum(faithfulness_scores) / total_qa, 2),
            "avg_relevance_5": round(sum(relevance_scores) / total_qa, 2),
        }
    finally:
        qdrant.delete_collection(EVAL_COLLECTION)


def write_markdown_report(results: dict) -> None:
    from app.core.config import settings
    asr = results["asr"]
    ext = results["extraction"]
    rag = results["rag"]

    report = f"""# MeetMind AI — Automated Evaluation Report

- **Timestamp (UTC):** `{results['timestamp']}`
- **LLM Model:** `{settings.LLM_MODEL}`
- **Embedding Model:** `{settings.EMBEDDING_MODEL}` (`1024-dim`)

## Ringkasan Metrik Kualitas AI

| Komponen Pipeline | Metrik Evaluasi | Hasil | Target PRD |
| :--- | :--- | :---: | :---: |
| **1. Speech-to-Text (WhisperX)** | Word Error Rate (WER) | **{asr['avg_wer_percent']}%** | < 15.0% |
| **1. Speech-to-Text (WhisperX)** | Character Error Rate (CER) | **{asr['avg_cer_percent']}%** | < 8.0% |
| **2. Structured Extraction** | Action Item F1-Score | **{ext['f1_score']}%** (P: {ext['precision']}% / R: {ext['recall']}%) | > 85.0% |
| **2. Structured Extraction** | Presisi Timestamp (<= 3 detik) | **{ext['timestamp_accuracy_within_3s']}%** | > 90.0% |
| **2. Anti-Halusinasi Guard** | False Positive Rate (Obrolan Non-Rapat) | **{ext['hallucination_rate_percent']}%** | 0.0% |
| **3. Cross-Meeting RAG** | Retrieval Hit Rate@3 (`BAAI/bge-m3`) | **{rag['retrieval_hit_rate_at_3']}%** | > 85.0% |
| **3. Cross-Meeting RAG** | Kepatuhan Format Sitasi `[Judul - MM:SS]` | **{rag['citation_compliance_percent']}%** | 100.0% |
| **3. Cross-Meeting RAG** | LLM-as-a-Judge Faithfulness | **{rag['avg_faithfulness_5']} / 5.0** | >= 4.0 |
| **3. Cross-Meeting RAG** | LLM-as-a-Judge Answer Relevance | **{rag['avg_relevance_5']} / 5.0** | >= 4.0 |
"""
    REPORT_MD_PATH.write_text(report, encoding="utf-8")


async def main() -> None:
    dataset = json.loads(DATASET_PATH.read_text(encoding="utf-8"))

    print("=== [1/3] Menjalankan Evaluasi ASR (WER & CER) ===")
    asr_res = evaluate_asr(dataset["asr_samples"])
    print(json.dumps(asr_res, indent=2))

    print("\n=== [2/3] Menjalankan Evaluasi Structured Extraction & Anti-Halusinasi ===")
    ext_res = await evaluate_extraction(dataset["extraction_cases"])
    print(json.dumps(ext_res, indent=2))

    print("\n=== [3/3] Menjalankan Evaluasi Cross-Meeting RAG & Faithfulness ===")
    rag_res = await evaluate_rag_faithfulness(
        dataset["extraction_cases"], dataset["rag_qa_cases"]
    )
    print(json.dumps(rag_res, indent=2))

    summary = {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "asr": asr_res,
        "extraction": ext_res,
        "rag": rag_res,
    }
    write_markdown_report(summary)
    print(f"\nLaporan lengkap berhasil disimpan ke: {REPORT_MD_PATH}")


if __name__ == "__main__":
    asyncio.run(main())