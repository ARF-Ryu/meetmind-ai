"use client";

import React, { useState } from "react";
import {
  Bot,
  Check,
  Edit3,
  ExternalLink,
  Loader2,
  PlayCircle,
  ShieldCheck,
  X,
} from "lucide-react";
import {
  executeActionItemAgent,
  formatTimestamp,
  reviewActionItem,
} from "@/lib/api";
import {
  ActionItem,
  ActionPriority,
  AgentExecuteResponse,
} from "@/types/meetmind";

interface ActionItemsPanelProps {
  items: ActionItem[];
  onSeek: (seconds: number) => void;
  onItemUpdated: (updated: ActionItem) => void;
}

export default function ActionItemsPanel({
  items,
  onSeek,
  onItemUpdated,
}: ActionItemsPanelProps) {
  const [editingId, setEditingId] = useState<number | null>(null);
  const [editForm, setEditForm] = useState<{
    task: string;
    assignee: string;
    deadline: string;
    priority: ActionPriority;
  }>({ task: "", assignee: "", deadline: "", priority: "medium" });

  const [busyId, setBusyId] = useState<number | null>(null);
  const [selectedTools, setSelectedTools] = useState<
    Record<number, "auto" | "github" | "notion" | "email">
  >({});
  const [agentTraces, setAgentTraces] = useState<
    Record<number, AgentExecuteResponse>
  >({});
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  const startEdit = (item: ActionItem) => {
    setEditingId(item.id);
    setEditForm({
      task: item.task,
      assignee: item.assignee,
      deadline: item.deadline || "",
      priority: item.priority,
    });
  };

  const handleReview = async (
    item: ActionItem,
    status: "approved" | "rejected",
    withEdits = false
  ) => {
    setBusyId(item.id);
    setErrorMsg(null);
    try {
      const updated = await reviewActionItem(
        item.id,
        withEdits
          ? {
              status,
              task: editForm.task,
              assignee: editForm.assignee,
              deadline: editForm.deadline || null,
              priority: editForm.priority,
            }
          : { status }
      );
      onItemUpdated(updated);
      setEditingId(null);
    } catch (err: unknown) {
      setErrorMsg(err instanceof Error ? err.message : "Gagal review item.");
    } finally {
      setBusyId(null);
    }
  };

  const handleRunAgent = async (item: ActionItem) => {
    setBusyId(item.id);
    setErrorMsg(null);
    try {
      const targetTool = selectedTools[item.id] || "auto";
      const result = await executeActionItemAgent(item.id, {
        target_tool: targetTool,
      });
      setAgentTraces((prev) => ({ ...prev, [item.id]: result }));
      onItemUpdated({
        ...item,
        status: result.new_status,
        external_url: result.external_url,
      });
    } catch (err: unknown) {
      setErrorMsg(err instanceof Error ? err.message : "Eksekusi agent gagal.");
    } finally {
      setBusyId(null);
    }
  };

  const statusBadge = (status: ActionItem["status"]) => {
    const styles: Record<ActionItem["status"], string> = {
      pending_review: "bg-amber-100 text-amber-800 border-amber-200",
      approved: "bg-emerald-100 text-emerald-800 border-emerald-200",
      rejected: "bg-rose-100 text-rose-700 border-rose-200",
      exported: "bg-indigo-100 text-indigo-800 border-indigo-200",
    };
    const labels: Record<ActionItem["status"], string> = {
      pending_review: "Menunggu Persetujuan",
      approved: "Disetujui (Siap Agent)",
      rejected: "Ditolak",
      exported: "Dieksekusi Agent",
    };
    return (
      <span
        className={`rounded-full border px-2.5 py-0.5 text-xs font-medium ${styles[status]}`}
      >
        {labels[status]}
      </span>
    );
  };

  return (
    <div className="space-y-3">
      <div className="flex items-center justify-between">
        <div className="flex items-center gap-2">
          <ShieldCheck className="h-5 w-5 text-indigo-600" />
          <h3 className="font-semibold text-slate-900">
            Action Items & Human-in-the-Loop ({items.length})
          </h3>
        </div>
        <span className="text-xs text-slate-500">
          Setujui item terlebih dahulu sebelum menjalankan AI Agent
        </span>
      </div>

      {errorMsg && (
        <div className="rounded-lg border border-rose-200 bg-rose-50 px-3 py-2 text-xs text-rose-700">
          {errorMsg}
        </div>
      )}

      {items.length === 0 ? (
        <div className="rounded-xl border border-dashed border-slate-200 bg-slate-50/70 p-6 text-center text-sm text-slate-500">
          Tidak ada action item yang terdeteksi pada rapat ini.
        </div>
      ) : (
        <div className="space-y-3">
          {items.map((item) => {
            const isEditing = editingId === item.id;
            const isBusy = busyId === item.id;
            const trace = agentTraces[item.id];

            return (
              <div
                key={item.id}
                className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm"
              >
                <div className="mb-2 flex flex-wrap items-center justify-between gap-2">
                  <div className="flex items-center gap-2">
                    {statusBadge(item.status)}
                    <span className="rounded bg-slate-100 px-2 py-0.5 text-xs font-medium uppercase text-slate-600">
                      {item.priority}
                    </span>
                    <button
                      type="button"
                      onClick={() => onSeek(item.timestamp_start)}
                      className="inline-flex items-center gap-1 rounded bg-indigo-50 px-2 py-0.5 font-mono text-xs text-indigo-700 hover:bg-indigo-100"
                      title="Lompat ke detik audio ini"
                    >
                      <PlayCircle className="h-3 w-3" />
                      {formatTimestamp(item.timestamp_start)}
                    </button>
                  </div>

                  {!isEditing && item.status !== "exported" && (
                    <button
                      type="button"
                      onClick={() => startEdit(item)}
                      className="inline-flex items-center gap-1 text-xs text-slate-500 hover:text-slate-800"
                    >
                      <Edit3 className="h-3.5 w-3.5" /> Koreksi
                    </button>
                  )}
                </div>

                {isEditing ? (
                  <div className="space-y-2.5 rounded-lg bg-slate-50 p-3">
                    <input
                      type="text"
                      value={editForm.task}
                      onChange={(e) =>
                        setEditForm({ ...editForm, task: e.target.value })
                      }
                      className="w-full rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-sm"
                      placeholder="Deskripsi tugas"
                    />
                    <div className="grid grid-cols-1 gap-2 sm:grid-cols-3">
                      <input
                        type="text"
                        value={editForm.assignee}
                        onChange={(e) =>
                          setEditForm({ ...editForm, assignee: e.target.value })
                        }
                        className="rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-xs"
                        placeholder="Assignee"
                      />
                      <input
                        type="text"
                        value={editForm.deadline}
                        onChange={(e) =>
                          setEditForm({ ...editForm, deadline: e.target.value })
                        }
                        className="rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-xs"
                        placeholder="Deadline"
                      />
                      <select
                        value={editForm.priority}
                        onChange={(e) =>
                          setEditForm({
                            ...editForm,
                            priority: e.target.value as ActionPriority,
                          })
                        }
                        className="rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-xs"
                      >
                        <option value="low">Low</option>
                        <option value="medium">Medium</option>
                        <option value="high">High</option>
                      </select>
                    </div>
                    <div className="flex justify-end gap-2">
                      <button
                        type="button"
                        onClick={() => setEditingId(null)}
                        className="rounded-lg border border-slate-300 bg-white px-3 py-1 text-xs text-slate-600"
                      >
                        Batal
                      </button>
                      <button
                        type="button"
                        disabled={isBusy}
                        onClick={() => handleReview(item, "approved", true)}
                        className="inline-flex items-center gap-1 rounded-lg bg-emerald-600 px-3 py-1 text-xs font-medium text-white hover:bg-emerald-700"
                      >
                        <Check className="h-3.5 w-3.5" /> Simpan & Setujui
                      </button>
                    </div>
                  </div>
                ) : (
                  <>
                    <p className="text-sm font-medium text-slate-900">
                      {item.task}
                    </p>
                    <div className="mt-1 flex flex-wrap gap-x-4 gap-y-1 text-xs text-slate-600">
                      <span>
                        <strong>PIC:</strong> {item.assignee}
                      </span>
                      <span>
                        <strong>Deadline:</strong>{" "}
                        {item.deadline || "Tidak disebutkan"}
                      </span>
                    </div>
                    <blockquote className="mt-2 border-l-2 border-slate-200 pl-2.5 text-xs italic text-slate-500">
                      &ldquo;{item.source_quote}&rdquo;
                    </blockquote>
                  </>
                )}

                {/* Kontrol Persetujuan HITL */}
                {!isEditing &&
                  (item.status === "pending_review" ||
                    item.status === "rejected") && (
                    <div className="mt-3 flex items-center gap-2 border-t border-slate-100 pt-3">
                      <button
                        type="button"
                        disabled={isBusy}
                        onClick={() => handleReview(item, "approved")}
                        className="inline-flex items-center gap-1.5 rounded-lg bg-emerald-600 px-3 py-1.5 text-xs font-medium text-white hover:bg-emerald-700 disabled:opacity-50"
                      >
                        {isBusy ? (
                          <Loader2 className="h-3.5 w-3.5 animate-spin" />
                        ) : (
                          <Check className="h-3.5 w-3.5" />
                        )}
                        Approve Task
                      </button>
                      {item.status !== "rejected" && (
                        <button
                          type="button"
                          disabled={isBusy}
                          onClick={() => handleReview(item, "rejected")}
                          className="inline-flex items-center gap-1.5 rounded-lg border border-slate-200 px-3 py-1.5 text-xs font-medium text-slate-600 hover:bg-rose-50 hover:text-rose-700 disabled:opacity-50"
                        >
                          <X className="h-3.5 w-3.5" /> Tolak
                        </button>
                      )}
                    </div>
                  )}

                {/* Kontrol Eksekusi AI Agent (Hanya muncul setelah Approved) */}
                {item.status === "approved" && !isEditing && (
                  <div className="mt-3 flex flex-wrap items-center justify-between gap-2 rounded-lg border border-indigo-100 bg-indigo-50/60 p-2.5">
                    <div className="flex items-center gap-2">
                      <Bot className="h-4 w-4 text-indigo-600" />
                      <select
                        value={selectedTools[item.id] || "auto"}
                        onChange={(e) =>
                          setSelectedTools({
                            ...selectedTools,
                            [item.id]: e.target.value as
                              | "auto"
                              | "github"
                              | "notion"
                              | "email",
                          })
                        }
                        className="rounded-md border border-indigo-200 bg-white px-2 py-1 text-xs font-medium text-slate-700"
                      >
                        <option value="auto">Auto-Select Tool (AI)</option>
                        <option value="github">GitHub Issue</option>
                        <option value="notion">Notion Task</option>
                        <option value="email">Draft Email</option>
                      </select>
                    </div>

                    <button
                      type="button"
                      disabled={isBusy}
                      onClick={() => handleRunAgent(item)}
                      className="inline-flex items-center gap-1.5 rounded-lg bg-indigo-600 px-3 py-1.5 text-xs font-medium text-white hover:bg-indigo-700 disabled:opacity-50"
                    >
                      {isBusy ? (
                        <Loader2 className="h-3.5 w-3.5 animate-spin" />
                      ) : (
                        <Bot className="h-3.5 w-3.5" />
                      )}
                      Jalankan AI Agent
                    </button>
                  </div>
                )}

                {/* Hasil & Trace Eksekusi Agent */}
                {(item.external_url || trace) && (
                  <div className="mt-3 rounded-lg border border-slate-200 bg-slate-50 p-2.5 text-xs">
                    <div className="flex items-center justify-between">
                      <span className="font-medium text-slate-700">
                        {trace
                          ? `${trace.agent_summary} [${trace.tool_trace.tool_name}]`
                          : "Tugas telah dieksekusi oleh AI Agent"}
                      </span>
                      {item.external_url && (
                        <a
                          href={item.external_url}
                          target="_blank"
                          rel="noreferrer"
                          className="inline-flex items-center gap-1 font-medium text-indigo-600 hover:underline"
                        >
                          Buka Output <ExternalLink className="h-3 w-3" />
                        </a>
                      )}
                    </div>
                  </div>
                )}
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
}