export interface WordTimestamp {
  word: string;
  start: number | null;
  end: number | null;
  score: number | null;
}

export interface TranscriptSegment {
  id: number;
  speaker: string;
  start: number;
  end: number;
  text: string;
  words: WordTimestamp[];
}

export interface DecisionItem {
  id: number;
  topic: string;
  decision: string;
  decided_by: string | null;
  source_quote: string;
  timestamp_start: number;
}

export type ActionItemStatus =
  | "pending_review"
  | "approved"
  | "rejected"
  | "exported";

export type ActionPriority = "low" | "medium" | "high";

export interface ActionItem {
  id: number;
  task: string;
  assignee: string;
  deadline: string | null;
  priority: ActionPriority;
  source_quote: string;
  timestamp_start: number;
  status: ActionItemStatus;
  reviewed_at: string | null;
  external_url: string | null;
}

export interface MeetingSummary {
  id: string;
  title: string;
  filename: string;
  status: "queued" | "processing" | "completed" | "failed";
  progress: number;
  current_step: string;
  language: string | null;
  duration_seconds: number | null;
  processing_time_seconds: number | null;
  rtf: number | null;
  created_at: string;
}

export interface MeetingDetail extends MeetingSummary {
  error_message: string | null;
  executive_summary: string | null;
  key_topics: string[];
  audio_url: string;
  segments: TranscriptSegment[];
  decisions: DecisionItem[];
  action_items: ActionItem[];
}

export interface ProgressEventPayload {
  meeting_id: string;
  status: "queued" | "processing" | "completed" | "failed";
  progress: number;
  current_step: string;
  error_message: string | null;
}

export interface CitationItem {
  meeting_id: string;
  meeting_title: string;
  speaker: string;
  timestamp_start: number;
  timestamp_end: number;
  formatted_time: string;
  score: number;
  snippet: string;
}

export interface RAGChatResponse {
  question: string;
  answer: string;
  citations: CitationItem[];
}

export interface ToolCallTrace {
  tool_name: string;
  arguments: Record<string, unknown>;
  mode: "live" | "dry_run";
  output: Record<string, unknown>;
}

export interface AgentExecuteResponse {
  action_item_id: number;
  previous_status: string;
  new_status: ActionItemStatus;
  external_url: string | null;
  agent_summary: string;
  tool_trace: ToolCallTrace;
}