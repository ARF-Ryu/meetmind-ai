import {
  ActionItem,
  ActionPriority,
  ActionItemStatus,
  AgentExecuteResponse,
  MeetingDetail,
  MeetingSummary,
  ProgressEventPayload,
  RAGChatResponse,
} from "@/types/meetmind";

export const BACKEND_ORIGIN =
  process.env.NEXT_PUBLIC_BACKEND_ORIGIN || "http://127.0.0.1:8000";
export const API_URL =
  process.env.NEXT_PUBLIC_API_URL || "http://127.0.0.1:8000/api/v1";

export function formatTimestamp(seconds: number): string {
  const total = Math.max(0, Math.floor(seconds));
  const mins = Math.floor(total / 60);
  const secs = total % 60;
  return `${String(mins).padStart(2, "0")}:${String(secs).padStart(2, "0")}`;
}

export async function fetchMeetings(): Promise<MeetingSummary[]> {
  const res = await fetch(`${API_URL}/meetings/`, { cache: "no-store" });
  if (!res.ok) throw new Error("Gagal mengambil daftar rapat.");
  return res.json();
}

export async function fetchMeetingDetail(
  meetingId: string
): Promise<MeetingDetail> {
  const res = await fetch(`${API_URL}/meetings/${meetingId}`, {
    cache: "no-store",
  });
  if (!res.ok) throw new Error("Gagal memuat detail rapat.");
  return res.json();
}

export async function uploadMeetingFile(params: {
  file: File;
  title?: string;
  minSpeakers?: number;
  maxSpeakers?: number;
}): Promise<{ meeting_id: string; title: string; status: string }> {
  const formData = new FormData();
  formData.append("file", params.file);
  if (params.title?.trim()) formData.append("title", params.title.trim());
  if (params.minSpeakers)
    formData.append("min_speakers", String(params.minSpeakers));
  if (params.maxSpeakers)
    formData.append("max_speakers", String(params.maxSpeakers));

  const res = await fetch(`${API_URL}/meetings/upload`, {
    method: "POST",
    body: formData,
  });

  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error(err.detail || "Gagal mengunggah file rekaman.");
  }
  return res.json();
}

export function subscribeMeetingProgress(
  meetingId: string,
  onProgress: (data: ProgressEventPayload) => void,
  onError?: () => void
): () => void {
  const eventSource = new EventSource(
    `${API_URL}/meetings/${meetingId}/stream`
  );

  eventSource.onmessage = (event) => {
    try {
      const payload: ProgressEventPayload = JSON.parse(event.data);
      onProgress(payload);
      if (payload.status === "completed" || payload.status === "failed") {
        eventSource.close();
      }
    } catch {
      // Abaikan heartbeat comment atau payload non-JSON
    }
  };

  eventSource.onerror = () => {
    eventSource.close();
    if (onError) onError();
  };

  return () => eventSource.close();
}

export async function reviewActionItem(
  itemId: number,
  payload: {
    status: ActionItemStatus;
    task?: string;
    assignee?: string;
    deadline?: string | null;
    priority?: ActionPriority;
  }
): Promise<ActionItem> {
  const res = await fetch(`${API_URL}/meetings/action-items/${itemId}/review`, {
    method: "PATCH",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error(err.detail || "Gagal memperbarui status action item.");
  }
  return res.json();
}

export async function executeActionItemAgent(
  itemId: number,
  payload: {
    target_tool: "auto" | "github" | "notion" | "email";
    extra_instructions?: string;
  }
): Promise<AgentExecuteResponse> {
  const res = await fetch(`${API_URL}/agents/action-items/${itemId}/execute`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error(err.detail || "Gagal mengeksekusi AI Agent.");
  }
  return res.json();
}

export async function askCrossMeetingRag(payload: {
  question: string;
  meeting_id?: string | null;
  speaker?: string | null;
  top_k?: number;
}): Promise<RAGChatResponse> {
  const res = await fetch(`${API_URL}/rag/chat`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error(err.detail || "Gagal memproses pertanyaan RAG.");
  }
  return res.json();
}