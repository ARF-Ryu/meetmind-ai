"use client";

import React, { useState } from "react";
import {
  Loader2,
  MessageSquareText,
  PlayCircle,
  Send,
  Sparkles,
} from "lucide-react";
import { askCrossMeetingRag } from "@/lib/api";
import { CitationItem } from "@/types/meetmind";

interface ChatMessage {
  role: "user" | "assistant";
  content: string;
  citations?: CitationItem[];
}

interface RagChatPanelProps {
  activeMeetingId: string | null;
  onCitationClick: (meetingId: string, timestampStart: number) => void;
}

export default function RagChatPanel({
  activeMeetingId,
  onCitationClick,
}: RagChatPanelProps) {
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [question, setQuestion] = useState("");
  const [scopeCurrentOnly, setScopeCurrentOnly] = useState(false);
  const [loading, setLoading] = useState(false);

  const handleSend = async (e: React.FormEvent) => {
    e.preventDefault();
    const trimmed = question.trim();
    if (!trimmed || loading) return;

    setMessages((prev) => [...prev, { role: "user", content: trimmed }]);
    setQuestion("");
    setLoading(true);

    try {
      const response = await askCrossMeetingRag({
        question: trimmed,
        meeting_id: scopeCurrentOnly ? activeMeetingId : null,
        top_k: 4,
      });

      setMessages((prev) => [
        ...prev,
        {
          role: "assistant",
          content: response.answer,
          citations: response.citations,
        },
      ]);
    } catch (err: unknown) {
      setMessages((prev) => [
        ...prev,
        {
          role: "assistant",
          content:
            err instanceof Error
              ? `Error: ${err.message}`
              : "Gagal menghubungi layanan RAG.",
        },
      ]);
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="flex h-full flex-col rounded-xl border border-slate-200 bg-white shadow-sm">
      <div className="border-b border-slate-200 p-4">
        <div className="flex items-center justify-between">
          <div className="flex items-center gap-2">
            <Sparkles className="h-4 w-4 text-indigo-600" />
            <h2 className="text-sm font-semibold text-slate-900">
              Cross-Meeting RAG Assistant
            </h2>
          </div>
        </div>
        <p className="mt-1 text-xs text-slate-500">
          Tanya isi seluruh arsip rapat. Klik sitasi waktu untuk memutar audio
          sumber secara langsung.
        </p>

        {activeMeetingId && (
          <label className="mt-2.5 flex cursor-pointer items-center gap-2 text-xs text-slate-600">
            <input
              type="checkbox"
              checked={scopeCurrentOnly}
              onChange={(e) => setScopeCurrentOnly(e.target.checked)}
              className="rounded border-slate-300 text-indigo-600 focus:ring-indigo-500"
            />
            Batasi pencarian hanya pada rapat yang sedang dibuka
          </label>
        )}
      </div>

      {/* Riwayat Percakapan */}
      <div className="flex-1 space-y-3 overflow-y-auto p-4 max-h-[540px]">
        {messages.length === 0 && (
          <div className="rounded-lg border border-dashed border-slate-200 bg-slate-50 p-4 text-center text-xs text-slate-500">
            <MessageSquareText className="mx-auto mb-2 h-6 w-6 text-slate-400" />
            Contoh pertanyaan:
            <div className="mt-2 space-y-1 text-slate-600">
              <p>&ldquo;Apa keputusan teknis yang disepakati minggu ini?&rdquo;</p>
              <p>&ldquo;Apa opening YouTube yang dipakai Brando?&rdquo;</p>
            </div>
          </div>
        )}

        {messages.map((msg, idx) => (
          <div
            key={idx}
            className={`rounded-xl p-3 text-xs leading-relaxed ${
              msg.role === "user"
                ? "ml-6 bg-indigo-600 text-white"
                : "mr-2 border border-slate-200 bg-slate-50 text-slate-800"
            }`}
          >
            <p className="whitespace-pre-wrap">{msg.content}</p>

            {msg.citations && msg.citations.length > 0 && (
              <div className="mt-2.5 border-t border-slate-200/80 pt-2">
                <span className="mb-1.5 block text-[11px] font-semibold uppercase tracking-wide text-slate-500">
                  Sumber Sitasi (Klik untuk memutar):
                </span>
                <div className="flex flex-wrap gap-1.5">
                  {msg.citations.map((cit, cIdx) => (
                    <button
                      key={cIdx}
                      type="button"
                      onClick={() =>
                        onCitationClick(cit.meeting_id, cit.timestamp_start)
                      }
                      className="inline-flex items-center gap-1 rounded-md border border-indigo-200 bg-white px-2 py-1 text-[11px] font-medium text-indigo-700 shadow-2xs transition hover:bg-indigo-50"
                      title={cit.snippet}
                    >
                      <PlayCircle className="h-3 w-3 shrink-0" />
                      <span className="max-w-[120px] truncate">
                        {cit.meeting_title}
                      </span>
                      <span className="font-mono font-semibold">
                        {cit.formatted_time}
                      </span>
                      <span className="text-[10px] text-slate-400">
                        ({Math.round(cit.score * 100)}%)
                      </span>
                    </button>
                  ))}
                </div>
              </div>
            )}
          </div>
        ))}

        {loading && (
          <div className="flex items-center gap-2 text-xs text-slate-500">
            <Loader2 className="h-3.5 w-3.5 animate-spin text-indigo-600" />
            Mencari konteks di Qdrant & menyusun jawaban...
          </div>
        )}
      </div>

      {/* Form Input Pertanyaan */}
      <form
        onSubmit={handleSend}
        className="border-t border-slate-200 p-3 flex items-center gap-2"
      >
        <input
          type="text"
          value={question}
          onChange={(e) => setQuestion(e.target.value)}
          placeholder="Tanyakan sesuatu dari arsip rapat..."
          className="flex-1 rounded-lg border border-slate-300 px-3 py-2 text-xs focus:border-indigo-500 focus:outline-none"
        />
        <button
          type="submit"
          disabled={loading || !question.trim()}
          className="inline-flex h-8 w-8 shrink-0 items-center justify-center rounded-lg bg-indigo-600 text-white hover:bg-indigo-700 disabled:opacity-50"
        >
          <Send className="h-3.5 w-3.5" />
        </button>
      </form>
    </div>
  );
}