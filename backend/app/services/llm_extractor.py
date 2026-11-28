import instructor
from openai import AsyncOpenAI

from app.core.config import settings
from app.schemas.meeting import MeetingMinutesExtraction, TranscriptSegment

SYSTEM_PROMPT = """Anda adalah AI Meeting Analyst yang presisi dan objektif.
Tugas Anda mengekstrak ringkasan eksekutif, topik utama, keputusan final (decisions), dan tindak lanjut (action items) dari transkrip rapat berlabel pembicara.

ATURAN KETAT ANTI-HALUSINASI:
1. HANYA ekstrak keputusan dan tugas yang benar-benar dinyatakan secara eksplisit dalam transkrip. Jangan berasumsi atau mengarang.
2. Setiap item pada `decisions` dan `action_items` WAJIB menyertakan `source_quote` (kutipan kalimat asli dari transkrip) serta `timestamp_start` (angka detik yang sesuai dengan baris transkrip sumber).
3. Gunakan bahasa yang sama dengan bahasa dominan pada transkrip (Indonesia/Inggris), namun pertahankan istilah teknis asli.
4. Jika tidak ada keputusan atau tugas dalam rapat, kembalikan list kosong `[]`.
"""


class StructuredMinutesExtractor:
    def __init__(self) -> None:
        raw_client = AsyncOpenAI(
            base_url=settings.LLM_BASE_URL,
            api_key=settings.LLM_API_KEY,
        )
        # Mode.JSON kompatibel luas dengan Ollama lokal maupun OpenAI/Groq/Gemini
        self.client = instructor.from_openai(raw_client, mode=instructor.Mode.JSON)

    @staticmethod
    def _format_transcript_with_timestamps(segments: list[TranscriptSegment]) -> str:
        lines: list[str] = []
        for seg in segments:
            minutes = int(seg.start // 60)
            seconds = seg.start % 60
            lines.append(
                f"[{minutes:02d}:{seconds:05.2f} | {seg.start}s] {seg.speaker}: {seg.text}"
            )
        return "\n".join(lines)

    async def extract_minutes(
        self, segments: list[TranscriptSegment]
    ) -> MeetingMinutesExtraction:
        if not segments:
            return MeetingMinutesExtraction(
                executive_summary="Transkrip kosong; tidak ada percakapan yang terdeteksi.",
                key_topics=[],
                decisions=[],
                action_items=[],
            )

        formatted_transcript = self._format_transcript_with_timestamps(segments)

        return await self.client.chat.completions.create(
            model=settings.LLM_MODEL,
            response_model=MeetingMinutesExtraction,
            max_retries=settings.LLM_MAX_RETRIES,
            temperature=0.1,
            messages=[
                {"role": "system", "content": SYSTEM_PROMPT},
                {
                    "role": "user",
                    "content": f"Berikut adalah transkrip rapat yang harus dianalisis:\n\n{formatted_transcript}",
                },
            ],
        )