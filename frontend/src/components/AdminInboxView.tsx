import { useEffect, useState } from "react";
import { api } from "../api";
import type { Submission } from "../types";
import { AuthenticatedImage } from "./AuthenticatedImage";

interface Props {
  token: string;
}

export function AdminInboxView({ token }: Props) {
  const [records, setRecords] = useState<Submission[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [query, setQuery] = useState("");

  async function load() {
    setLoading(true);
    setError(null);
    try {
      const data = await api.adminListSubmissions(token, query);
      setRecords(data);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load admin inbox.");
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    void load();
  }, [token]);

  async function handleDelete(id: string) {
    await api.deleteSubmission(token, id);
    await load();
  }

  return (
    <div className="space-y-4">
      <div className="bg-white rounded-xl border border-slate-200 p-5 flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="text-lg font-bold text-navy-900">Administrator Inbox (Consented Submissions)</h2>
          <p className="text-xs text-slate-500">
            Displays only submissions where the user granted explicit storage &amp; admin review consent.
          </p>
        </div>
        <div className="flex gap-2">
          <input
            type="search"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="Filter by filename…"
            className="rounded-lg border border-slate-300 px-3 py-1.5 text-sm"
          />
          <button
            type="button"
            onClick={() => void load()}
            className="px-4 py-1.5 rounded-lg bg-navy-900 text-white text-xs font-semibold"
          >
            Refresh
          </button>
        </div>
      </div>

      {error && (
        <div role="alert" className="rounded-lg bg-red-50 border border-red-200 p-3 text-xs text-red-700">
          {error}
        </div>
      )}

      {loading ? (
        <p className="text-sm text-slate-500">Loading consented submissions…</p>
      ) : records.length === 0 ? (
        <div className="bg-white rounded-xl border border-slate-200 p-8 text-center text-sm text-slate-500">
          No consented submissions found.
        </div>
      ) : (
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-4">
          {records.map((r) => (
            <article key={r.id} className="bg-white rounded-xl border border-slate-200 overflow-hidden">
              <AuthenticatedImage
                submissionId={r.id}
                token={token}
                alt={r.filename}
                className="w-full h-44 object-contain bg-navy-950"
              />
              <div className="p-4 space-y-1 text-xs text-slate-600">
                <div className="font-bold text-sm text-navy-900 break-all">{r.filename}</div>
                <div>Submitted by: {r.owner_email ?? r.user_id}</div>
                <div>{new Date(r.created_at).toLocaleString()}</div>
                <div className="pt-1 font-semibold text-teal-600">
                  {r.status === "done" && r.pneumonia_probability !== null
                    ? `${r.predicted_class} · ${(r.pneumonia_probability * 100).toFixed(1)}%`
                    : r.status === "error"
                      ? `Error: ${r.error_message ?? "Failed"}`
                      : "Not analyzed yet"}
                </div>
                <div className="pt-2">
                  <button
                    type="button"
                    onClick={() => void handleDelete(r.id)}
                    className="text-red-600 hover:underline font-semibold"
                  >
                    Delete permanently
                  </button>
                </div>
              </div>
            </article>
          ))}
        </div>
      )}
    </div>
  );
}
