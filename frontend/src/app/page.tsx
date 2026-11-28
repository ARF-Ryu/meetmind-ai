"use client";

import React, { useCallback, useEffect, useRef, useState } from "react";
import {
  CheckCircle2,
  Clock,
  FileAudio,
  ListChecks,
  Loader2,
  Mic,
  PlayCircle,
  Sparkles,
  Upload,
} from "lucide-react";
import ActionItemsPanel from "@/components/ActionItemsPanel";
import AudioPlayer from "@/components/AudioPlayer";
import RagChatPanel from "@/components/RagChatPanel";
import {
  fetchMeetingDetail,
  fetchMeetings,
  formatTimestamp,
  subscribeMeetingProgress,
  uploadMeetingFile,
} from "@/lib/api";
import {
  ActionItem,
  MeetingDetail,
  MeetingSummary,
  ProgressEventPayload,
} from "@/types/meetmind";

const SPEAKER_COLORS: Record<string, string> = {
  SPEAKER_00: "bg-blue-100 text-blue-800 border-blue-200",
  SPEAKER_01: "bg-emerald-100 text-emerald-800 border-emerald-200",
  SPEAKER_02: "bg-purple-100 text-purple-800 border-purple-200",
  SPEAKER_03: "bg-amber-100 text-amber-800 border-amber-200",
};

export default function MeetMindDashboard() {
  const [meetings, setMeetings] = useState<MeetingSummary[]>([]);
  const [activeMeeting, setActiveMeeting] = useState<MeetingDetail | null>(null);
  const [loadingDetail, setLoadingDetail] = useState(false);

  // State Upload & SSE Progress
  const [file, setFile] = useState<File | null>(null);
  const [titleInput, setTitleInput] = useState("");
  const [uploading, setUploading] = useState(false);
  const [liveProgress, setLiveProgress] = useState<ProgressEventPayload | null>(
    null
  );

  // State Pemutar Audio Click-to-Seek
  const audioRef = useRef<HTMLAudioElement | null>(null);
  const [currentTime, setCurrentTime] = useState(0);
  const [pendingSeekTime, setPendingSeekTime] = useState<number | null>(null);

  const loadMeetingsList = useCallback(async () => {
    try {
      const list = await fetchMeetings();
      setMeetings(list);
      return list;
    } catch {
      return [];
    }
  }, []);

  const selectMeeting = useCallback(
    async (meetingId: string, seekAfterLoad?: number) => {
      setLoadingDetail(true);
      try {
        const detail = await fetchMeetingDetail(meetingId);
        setActiveMeeting(detail);
        setCurrentTime(0);
        if (typeof seekAfterLoad === "number") {
          setPendingSeekTime(seekAfterLoad);
        }
      } finally {
        setLoadingDetail(false);
      }
    },
    []
  );

  useEffect(() => {
    let cancelled = false;

    async function bootstrap() {
      try {
        const list = await fetchMeetings();
        if (cancelled) return;
        setMeetings(list);
        if (list.length > 0) {
          const detail = await fetchMeetingDetail(list[0].id);
          if (!cancelled) {
            setActiveMeeting(detail);
          }
        }
      } catch {
        // Abaikan error awal jika backend belum menyala
      }
    }

    bootstrap();
    return () => {
      cancelled = true;
    };
  }, []);

  const handleUpload = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!file || uploading) return;

    setUploading(true);
    try {
      const res = await uploadMeetingFile({
        file,
        title: titleInput,
      });
      setFile(null);
      setTitleInput("");
      await loadMeetingsList();

      setLiveProgress({
        meeting_id: res.meeting_id,
        status: "queued",
        progress: 5,
        current_step: "File diunggah, menunggu worker...",
        error_message: null,
      });

      subscribeMeetingProgress(res.meeting_id, async (eventData) => {
        setLiveProgress(eventData);
        if (eventData.status === "completed") {
          await loadMeetingsList();
          await selectMeeting(res.meeting_id);
          setTimeout(() => setLiveProgress(null), 4000);
        } else if (eventData.status === "failed") {
          await loadMeetingsList();
        }
      });
    } catch (err: unknown) {
      alert(err instanceof Error ? err.message : "Upload gagal.");
    } finally {
      setUploading(false);
    }
  };

  const handleSeek = (seconds: number) => {
    const el = audioRef.current;
    if (!el) return;
    el.currentTime = seconds;
    setCurrentTime(seconds);
    el.play().catch(() => {});
  };

  const handleCitationClick = async (
    meetingId: string,
    timestampStart: number
  ) => {
    if (activeMeeting?.id === meetingId) {
      handleSeek(timestampStart);
    } else {
      await selectMeeting(meetingId, timestampStart);
    }
  };

  const handleActionItemUpdated = (updated: ActionItem) => {
    setActiveMeeting((prev) =>
      prev
        ? {
            ...prev,
            action_items: prev.action_items.map((item) =>
              item.id === updated.id ? updated : item
            ),
          }
        : null
    );
  };

  return (
    <div className="min-h-screen bg-slate-100 text-slate-900">
      {/* Top Navbar */}
      <header className="sticky top-0 z-20 border-b border-slate-200 bg-white/95 backdrop-blur">
        <div className="mx-auto flex max-w-[1440px] items-center justify-between px-4 py-3 sm:px-6">
          <div className="flex items-center gap-2.5">
            <div className="flex h-9 w-9 items-center justify-center rounded-lg bg-indigo-600 text-white">
              <Mic className="h-5 w-5" />
            </div>
            <div>
              <h1 className="text-base font-bold tracking-tight text-slate-900">
                MeetMind AI
              </h1>
              <p className="text-[11px] text-slate-500">
                Intelligent Meeting & Action Engine
              </p>
            </div>
          </div>

          <span className="rounded-full border border-emerald-200 bg-emerald-50 px-3 py-1 text-xs font-medium text-emerald-700">
            Local Hybrid AI • HITL Guarded
          </span>
        </div>
      </header>

      {/* Main 3-Column Layout */}
      <main className="mx-auto grid max-w-[1440px] grid-cols-1 gap-5 px-4 py-5 sm:px-6 lg:grid-cols-12">
        {/* Kolom Kiri: Upload & Daftar Rapat */}
        <aside className="space-y-4 lg:col-span-3">
          {/* Card Upload */}
          <form
            onSubmit={handleUpload}
            className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm space-y-3"
          >
            <h2 className="flex items-center gap-2 text-sm font-semibold text-slate-900">
              <Upload className="h-4 w-4 text-indigo-600" />
              Unggah Rekaman Rapat
            </h2>

            <input
              type="text"
              value={titleInput}
              onChange={(e) => setTitleInput(e.target.value)}
              placeholder="Judul rapat (opsional)"
              className="w-full rounded-lg border border-slate-300 px-3 py-1.5 text-xs focus:border-indigo-500 focus:outline-none"
            />

            <label className="flex cursor-pointer flex-col items-center justify-center rounded-lg border border-dashed border-slate-300 bg-slate-50 px-3 py-4 text-center hover:bg-slate-100">
              <FileAudio className="mb-1 h-5 w-5 text-indigo-500" />
              <span className="text-xs font-medium text-slate-700">
                {file ? file.name : "Pilih file MP3, WAV, M4A, MP4"}
              </span>
              <input
                type="file"
                accept=".mp3,.wav,.m4a,.mp4,.ogg,.webm"
                onChange={(e) => setFile(e.target.files?.[0] || null)}
                className="hidden"
              />
            </label>

            <button
              type="submit"
              disabled={!file || uploading}
              className="flex w-full items-center justify-center gap-2 rounded-lg bg-indigo-600 px-3 py-2 text-xs font-semibold text-white transition hover:bg-indigo-700 disabled:opacity-50"
            >
              {uploading ? (
                <Loader2 className="h-3.5 w-3.5 animate-spin" />
              ) : (
                <Sparkles className="h-3.5 w-3.5" />
              )}
              Proses dengan WhisperX & LLM
            </button>

            {/* Real-time SSE Progress Bar */}
            {liveProgress && (
              <div className="rounded-lg border border-indigo-100 bg-indigo-50/70 p-2.5 text-xs">
                <div className="mb-1 flex justify-between font-medium text-indigo-900">
                  <span>{liveProgress.status.toUpperCase()}</span>
                  <span>{liveProgress.progress}%</span>
                </div>
                <div className="h-1.5 w-full overflow-hidden rounded-full bg-indigo-200">
                  <div
                    className="h-full bg-indigo-600 transition-all duration-300"
                    style={{ width: `${liveProgress.progress}%` }}
                  />
                </div>
                <p className="mt-1.5 text-[11px] text-indigo-700">
                  {liveProgress.error_message || liveProgress.current_step}
                </p>
              </div>
            )}
          </form>

          {/* Riwayat Rapat */}
          <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
            <h2 className="mb-3 text-sm font-semibold text-slate-900">
              Riwayat Rapat ({meetings.length})
            </h2>
            <div className="space-y-2 max-h-[460px] overflow-y-auto">
              {meetings.map((m) => {
                const isSelected = activeMeeting?.id === m.id;
                return (
                  <button
                    key={m.id}
                    type="button"
                    onClick={() => selectMeeting(m.id)}
                    className={`w-full rounded-lg border p-2.5 text-left transition ${
                      isSelected
                        ? "border-indigo-500 bg-indigo-50/70"
                        : "border-slate-200 hover:bg-slate-50"
                    }`}
                  >
                    <div className="flex items-center justify-between gap-2">
                      <span className="truncate text-xs font-semibold text-slate-900">
                        {m.title}
                      </span>
                      <span
                        className={`shrink-0 rounded-full px-2 py-0.5 text-[10px] font-medium ${
                          m.status === "completed"
                            ? "bg-emerald-100 text-emerald-700"
                            : m.status === "failed"
                              ? "bg-rose-100 text-rose-700"
                              : "bg-amber-100 text-amber-700"
                        }`}
                      >
                        {m.status}
                      </span>
                    </div>
                    <div className="mt-1 flex items-center gap-3 text-[11px] text-slate-500">
                      {m.duration_seconds && (
                        <span className="inline-flex items-center gap-1">
                          <Clock className="h-3 w-3" />
                          {formatTimestamp(m.duration_seconds)}
                        </span>
                      )}
                      {m.language && (
                        <span className="uppercase">{m.language}</span>
                      )}
                    </div>
                  </button>
                );
              })}
            </div>
          </div>
        </aside>

        {/* Kolom Tengah: Audio Player, Ringkasan, HITL Action Items & Transkrip */}
        <section className="space-y-5 lg:col-span-6">
          {loadingDetail ? (
            <div className="flex h-64 items-center justify-center rounded-xl border border-slate-200 bg-white">
              <Loader2 className="h-6 w-6 animate-spin text-indigo-600" />
            </div>
          ) : !activeMeeting ? (
            <div className="rounded-xl border border-slate-200 bg-white p-10 text-center text-sm text-slate-500">
              Pilih rapat dari daftar di sebelah kiri atau unggah rekaman baru.
            </div>
          ) : (
            <>
              {/* Sticky Audio Player */}
              <AudioPlayer
                key={activeMeeting.audio_url}
                audioUrl={activeMeeting.audio_url}
                title={activeMeeting.title}
                audioRef={audioRef}
                currentTime={currentTime}
                onTimeUpdate={setCurrentTime}
                pendingSeekTime={pendingSeekTime}
                onPendingSeekConsumed={() => setPendingSeekTime(null)}
              />

              {/* Executive Summary & Decisions */}
              <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm space-y-4">
                <div>
                  <h2 className="text-base font-bold text-slate-900">
                    {activeMeeting.title}
                  </h2>
                  <p className="mt-1.5 text-sm leading-relaxed text-slate-700">
                    {activeMeeting.executive_summary ||
                      "Ringkasan belum tersedia."}
                  </p>
                </div>

                {activeMeeting.key_topics.length > 0 && (
                  <div className="flex flex-wrap gap-1.5">
                    {activeMeeting.key_topics.map((topic, i) => (
                      <span
                        key={i}
                        className="rounded-full bg-slate-100 px-2.5 py-1 text-xs font-medium text-slate-700"
                      >
                        #{topic}
                      </span>
                    ))}
                  </div>
                )}

                {activeMeeting.decisions.length > 0 && (
                  <div className="border-t border-slate-100 pt-3">
                    <h3 className="mb-2 flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wide text-slate-500">
                      <CheckCircle2 className="h-4 w-4 text-emerald-600" />
                      Keputusan Rapat ({activeMeeting.decisions.length})
                    </h3>
                    <div className="space-y-2">
                      {activeMeeting.decisions.map((d) => (
                        <div
                          key={d.id}
                          className="rounded-lg border border-emerald-100 bg-emerald-50/50 p-3 text-xs"
                        >
                          <div className="flex items-center justify-between">
                            <span className="font-semibold text-slate-900">
                              {d.topic}
                            </span>
                            <button
                              type="button"
                              onClick={() => handleSeek(d.timestamp_start)}
                              className="inline-flex items-center gap-1 font-mono text-emerald-700 hover:underline"
                            >
                              <PlayCircle className="h-3 w-3" />
                              {formatTimestamp(d.timestamp_start)}
                            </button>
                          </div>
                          <p className="mt-1 text-slate-700">{d.decision}</p>
                        </div>
                      ))}
                    </div>
                  </div>
                )}
              </div>

              {/* Human-in-the-Loop Action Items */}
              <ActionItemsPanel
                items={activeMeeting.action_items}
                onSeek={handleSeek}
                onItemUpdated={handleActionItemUpdated}
              />

              {/* Transkrip Interaktif Click-to-Seek */}
              <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
                <div className="mb-3 flex items-center justify-between">
                  <h3 className="flex items-center gap-2 font-semibold text-slate-900">
                    <ListChecks className="h-5 w-5 text-indigo-600" />
                    Transkrip Berlabel Pembicara
                  </h3>
                  <span className="text-xs text-slate-500">
                    Klik segmen mana pun untuk memutar audio
                  </span>
                </div>

                <div className="space-y-2 max-h-[520px] overflow-y-auto pr-1">
                  {activeMeeting.segments.map((seg) => {
                    const isActive =
                      currentTime >= seg.start && currentTime <= seg.end;
                    const badgeClass =
                      SPEAKER_COLORS[seg.speaker] ||
                      "bg-slate-100 text-slate-700 border-slate-200";

                    return (
                      <div
                        key={seg.id}
                        onClick={() => handleSeek(seg.start)}
                        className={`cursor-pointer rounded-lg border p-3 transition ${
                          isActive
                            ? "border-indigo-400 bg-indigo-50/80 shadow-2xs"
                            : "border-transparent hover:border-slate-200 hover:bg-slate-50"
                        }`}
                      >
                        <div className="mb-1 flex items-center justify-between">
                          <span
                            className={`rounded border px-2 py-0.5 text-[11px] font-semibold ${badgeClass}`}
                          >
                            {seg.speaker}
                          </span>
                          <span className="font-mono text-xs text-slate-500">
                            {formatTimestamp(seg.start)} -{" "}
                            {formatTimestamp(seg.end)}
                          </span>
                        </div>
                        <p className="text-sm leading-relaxed text-slate-800">
                          {seg.text}
                        </p>
                      </div>
                    );
                  })}
                </div>
              </div>
            </>
          )}
        </section>

        {/* Kolom Kanan: Cross-Meeting RAG Assistant */}
        <aside className="lg:col-span-3">
          <RagChatPanel
            activeMeetingId={activeMeeting?.id || null}
            onCitationClick={handleCitationClick}
          />
        </aside>
      </main>
    </div>
  );
}