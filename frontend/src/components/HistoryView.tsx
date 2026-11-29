import { useState } from "react";
import { api } from "../api";
import type { Submission } from "../types";

interface Props {
  token: string;
  submissions: Submission[];
  onRefresh: () => Promise<void>;
}

function escapeCsvCell(value: unknown): string {
  const str = String(value ?? "").replace(/^[=+@-]/, "'$&").replace(/"/g, '""');
  return `"${str}"`;
}

export function HistoryView({ token, submissions, onRefresh }: Props) {
  const [query, setQuery] = useState("");
  const [statusFilter, setStatusFilter] = useState("all");

  const filtered = submissions.filter((s) => {
    const matchesQuery =
      !query.trim() ||
      s.filename.toLowerCase().includes(query.toLowerCase()) ||
      s.submitter_note.toLowerCase().includes(query.toLowerCase());
    const matchesStatus = statusFilter === "all" || s.status === statusFilter;
    return matchesQuery && matchesStatus;
  });

  function handleExportCsv() {
    const headers = [
      "id",
      "filename",
      "width",
      "height",
      "size_bytes",
      "status",
      "pneumonia_probability",
      "threshold_used",
      "predicted_class",
      "model_version",
      "duration_ms",
      "created_at",
      "analyzed_at",
      "error_message",
    ];
    const rows = filtered.map((s) => [
      s.id,
      s.filename,
      s.width,
      s.height,
      s.size_bytes,
      s.status,
      s.pneumonia_probability,
      s.threshold_used,
      s.predicted_class,
      s.model_version,
      s.duration_ms,
      s.created_at,
      s.analyzed_at,
      s.error_message,
    ]);
    const csv = [headers, ...rows].map((r) => r.map(escapeCsvCell).join(",")).join("\r\n");
    const blob = new Blob([csv], { type: "text/csv;charset=utf-8" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = "chestlens-history.csv";
    a.click();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  }

  async function handleDelete(id: string) {
    await api.deleteSubmission(token, id);
    await onRefresh();
  }

  return (
    <div className="bg-white rounded-xl border border-slate-200 p-6 space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="text-lg font-bold text-navy-900">Prediction History</h2>
          <p className="text-xs text-slate-500">Searchable record of your uploaded X-rays and model scores.</p>
        </div>
        <button
          type="button"
          onClick={handleExportCsv}
          disabled={filtered.length === 0}
          className="px-4 py-2 rounded-lg border border-slate-300 text-xs font-semibold text-navy-900 hover:bg-slate-50 disabled:opacity-45"
        >
          Export CSV
        </button>
      </div>

      <div className="flex flex-wrap gap-3">
        <input
          type="search"
          value={query}
          onChange={(e) => setQuery(e.target.value)}
          placeholder="Search by filename or note…"
          className="flex-1 min-w-[200px] rounded-lg border border-slate-300 px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-teal-600"
        />
        <select
          value={statusFilter}
          onChange={(e) => setStatusFilter(e.target.value)}
          aria-label="Filter by status"
          className="rounded-lg border border-slate-300 px-3 py-2 text-sm bg-white"
        >
          <option value="all">All statuses</option>
          <option value="ready">Ready</option>
          <option value="done">Analyzed</option>
          <option value="error">Error</option>
        </select>
      </div>

      <div className="overflow-x-auto">
        <table className="w-full text-left text-xs border-collapse">
          <thead>
            <tr className="border-b border-slate-200 text-slate-500 uppercase">
              <th className="py-2.5 pr-4">Filename</th>
              <th className="py-2.5 pr-4">Status</th>
              <th className="py-2.5 pr-4">Score</th>
              <th className="py-2.5 pr-4">Class</th>
              <th className="py-2.5 pr-4">Model</th>
              <th className="py-2.5 pr-4">Uploaded</th>
              <th className="py-2.5 text-right">Action</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100">
            {filtered.length === 0 ? (
              <tr>
                <td colSpan={7} className="py-8 text-center text-slate-500">
                  No matching records found.
                </td>
              </tr>
            ) : (
              filtered.map((s) => (
                <tr key={s.id} className="hover:bg-slate-50">
                  <td className="py-3 pr-4 font-medium text-navy-900">{s.filename}</td>
                  <td className="py-3 pr-4 capitalize">{s.status}</td>
                  <td className="py-3 pr-4">
                    {s.pneumonia_probability !== null ? `${(s.pneumonia_probability * 100).toFixed(1)}%` : "—"}
                  </td>
                  <td className="py-3 pr-4 font-semibold">{s.predicted_class ?? "—"}</td>
                  <td className="py-3 pr-4 text-slate-500">{s.model_version ?? "—"}</td>
                  <td className="py-3 pr-4 text-slate-500">{new Date(s.created_at).toLocaleString()}</td>
                  <td className="py-3 text-right">
                    <button
                      type="button"
                      onClick={() => void handleDelete(s.id)}
                      className="text-red-600 hover:underline font-semibold"
                    >
                      Delete
                    </button>
                  </td>
                </tr>
              ))
            )}
          </tbody>
        </table>
      </div>
    </div>
  );
}
