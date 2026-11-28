import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND_DIR))

from app.schemas.meeting import (
    ActionItem,
    ActionItemReviewRequest,
    MeetingMinutesExtraction,
    TranscriptSegment,
)
from evals.run_eval import evaluate_asr, normalize_text


def test_minutes_extraction_schema_validation():
    sample = MeetingMinutesExtraction(
        executive_summary="Tim menyepakati migrasi ke Qdrant untuk pencarian vektor.",
        key_topics=["Qdrant", "Vector Search"],
        decisions=[],
        action_items=[
            ActionItem(
                task="Selesaikan integrasi Qdrant",
                assignee="Arfian",
                deadline="Jumat",
                priority="high",
                source_quote="Arfian tolong selesaikan integrasi Qdrant sebelum Jumat.",
                timestamp_start=19.0,
            )
        ],
    )
    assert len(sample.action_items) == 1
    assert sample.action_items[0].priority == "high"


def test_hitl_review_payload():
    review = ActionItemReviewRequest(status="approved", assignee="Arfian")
    assert review.status == "approved"


def test_asr_metric_calculation():
    samples = [
        {
            "id": "unit_01",
            "reference": "kita putuskan pakai qdrant",
            "hypothesis": "Kita putuskan pakai Qdrant.",
        }
    ]
    res = evaluate_asr(samples)
    assert res["avg_wer_percent"] == 0.0
    assert res["avg_cer_percent"] == 0.0
    assert normalize_text("Halo, Dunia!") == "halo dunia"