import gc
import inspect
import logging
import subprocess
import tempfile
import warnings
from pathlib import Path

warnings.filterwarnings("ignore", message=".*torchcodec is not installed correctly.*")

import torch
import whisperx

try:
    from whisperx.diarize import DiarizationPipeline
except ImportError:
    from whisperx import DiarizationPipeline

from app.core.config import settings
from app.schemas.meeting import TranscriptSegment, WordTimestamp

logger = logging.getLogger(__name__)


class AudioProcessorService:
    def __init__(self) -> None:
        self.device = settings.resolved_device
        self.compute_type = settings.resolved_compute_type

    def _clear_vram(self) -> None:
        gc.collect()
        if self.device == "cuda" and torch.cuda.is_available():
            torch.cuda.empty_cache()

    def _load_asr_model(self):
        logger.info(
            "Memuat model WhisperX '%s' pada device '%s' (%s)...",
            settings.WHISPER_MODEL,
            self.device,
            self.compute_type,
        )
        return whisperx.load_model(
            settings.WHISPER_MODEL,
            device=self.device,
            compute_type=self.compute_type,
        )

    def _load_diarize_model(self):
        if not settings.HF_TOKEN:
            raise RuntimeError(
                "HF_TOKEN belum diatur di file .env. Diperlukan untuk Pyannote Diarization."
            )
        logger.info("Memuat pipeline Pyannote Speaker Diarization...")
        sig = inspect.signature(DiarizationPipeline.__init__)
        kwargs = {"device": self.device}
        if "token" in sig.parameters:
            kwargs["token"] = settings.HF_TOKEN
        else:
            kwargs["use_auth_token"] = settings.HF_TOKEN
        return DiarizationPipeline(**kwargs)

    @staticmethod
    def normalize_to_wav(input_path: Path, output_wav_path: Path) -> float:
        cmd = [
            "ffmpeg",
            "-y",
            "-i",
            str(input_path),
            "-vn",
            "-acodec",
            "pcm_s16le",
            "-ar",
            "16000",
            "-ac",
            "1",
            str(output_wav_path),
        ]
        result = subprocess.run(cmd, capture_output=True, text=True)
        if result.returncode != 0:
            raise RuntimeError(f"FFmpeg gagal memproses file: {result.stderr}")

        probe_cmd = [
            "ffprobe",
            "-v",
            "error",
            "-show_entries",
            "format=duration",
            "-of",
            "default=noprint_wrappers=1:nokey=1",
            str(output_wav_path),
        ]
        probe = subprocess.run(probe_cmd, capture_output=True, text=True, check=True)
        return float(probe.stdout.strip())

    @staticmethod
    def _merge_consecutive_speakers(
        segments: list[TranscriptSegment], max_gap_seconds: float = 1.5
    ) -> list[TranscriptSegment]:
        """Menggabungkan giliran bicara berurutan dari pembicara yang sama."""
        if not segments:
            return []

        merged: list[TranscriptSegment] = [segments[0]]
        for current in segments[1:]:
            prev = merged[-1]
            gap = current.start - prev.end
            if current.speaker == prev.speaker and gap <= max_gap_seconds:
                prev.end = current.end
                prev.text = f"{prev.text} {current.text}".strip()
                prev.words.extend(current.words)
            else:
                merged.append(current)
        return merged

    def transcribe_and_diarize(
        self,
        input_media_path: Path,
        min_speakers: int | None = None,
        max_speakers: int | None = None,
    ) -> tuple[str, float, list[TranscriptSegment]]:
        with tempfile.TemporaryDirectory() as tmp_dir:
            wav_path = Path(tmp_dir) / "normalized.wav"
            duration_seconds = self.normalize_to_wav(input_media_path, wav_path)
            audio = whisperx.load_audio(str(wav_path))

            # 1. Transkripsi ASR lalu bebaskan VRAM
            asr_model = self._load_asr_model()
            transcription = asr_model.transcribe(
                audio, batch_size=settings.WHISPER_BATCH_SIZE
            )
            detected_lang = transcription.get("language", "id")
            del asr_model
            self._clear_vram()

            # 2. Word-level Forced Alignment lalu bebaskan VRAM
            try:
                align_model, metadata = whisperx.load_align_model(
                    language_code=detected_lang, device=self.device
                )
                aligned = whisperx.align(
                    transcription["segments"],
                    align_model,
                    metadata,
                    audio,
                    self.device,
                    return_char_alignments=False,
                )
                del align_model
                self._clear_vram()
            except Exception as exc:
                logger.warning(
                    "Alignment model untuk bahasa '%s' dilewati (%s).",
                    detected_lang,
                    exc,
                )
                aligned = transcription

            # 3. Speaker Diarization lalu bebaskan VRAM sebelum memanggil Ollama LLM
            diarize_model = self._load_diarize_model()
            diarize_segments = diarize_model(
                audio,
                min_speakers=min_speakers,
                max_speakers=max_speakers,
            )
            final_result = whisperx.assign_word_speakers(diarize_segments, aligned)
            del diarize_model
            self._clear_vram()

            raw_segments: list[TranscriptSegment] = []
            for seg in final_result.get("segments", []):
                words = [
                    WordTimestamp(
                        word=w.get("word", ""),
                        start=w.get("start"),
                        end=w.get("end"),
                        score=w.get("score"),
                    )
                    for w in seg.get("words", [])
                ]
                raw_segments.append(
                    TranscriptSegment(
                        speaker=seg.get("speaker", "UNKNOWN"),
                        start=round(float(seg.get("start", 0.0)), 2),
                        end=round(float(seg.get("end", 0.0)), 2),
                        text=seg.get("text", "").strip(),
                        words=words,
                    )
                )

            merged_segments = self._merge_consecutive_speakers(raw_segments)
            return detected_lang, duration_seconds, merged_segments