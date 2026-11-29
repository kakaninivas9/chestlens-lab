import { useCallback, useEffect, useState } from "react";
import { api } from "./api";
import { AdminInboxView } from "./components/AdminInboxView";
import { AuthView } from "./components/AuthView";
import { HistoryView } from "./components/HistoryView";
import { WorkspaceView } from "./components/WorkspaceView";
import type { ModelStatus, Submission, TokenResponse, User } from "./types";

type Tab = "workspace" | "history" | "admin";

const TOKEN_KEY = "chestlens_token";

export function App() {
  const [token, setToken] = useState<string | null>(() => localStorage.getItem(TOKEN_KEY));
  const [user, setUser] = useState<User | null>(null);
  const [tab, setTab] = useState<Tab>("workspace");
  const [submissions, setSubmissions] = useState<Submission[]>([]);
  const [modelStatus, setModelStatus] = useState<ModelStatus | null>(null);
  const [authChecked, setAuthChecked] = useState(false);

  const refreshData = useCallback(async () => {
    if (!token) return;
    const [subs, status] = await Promise.all([api.listSubmissions(token), api.modelStatus(token)]);
    setSubmissions(subs);
    setModelStatus(status);
  }, [token]);

  useEffect(() => {
    if (!token) {
      setUser(null);
      setAuthChecked(true);
      return;
    }
    let cancelled = false;
    api
      .me(token)
      .then(async (u) => {
        if (cancelled) return;
        setUser(u);
        await refreshData();
      })
      .catch(() => {
        if (cancelled) return;
        localStorage.removeItem(TOKEN_KEY);
        setToken(null);
        setUser(null);
      })
      .finally(() => {
        if (!cancelled) setAuthChecked(true);
      });
    return () => {
      cancelled = true;
    };
  }, [token, refreshData]);

  function handleAuthenticated(res: TokenResponse) {
    localStorage.setItem(TOKEN_KEY, res.access_token);
    setToken(res.access_token);
    setUser(res.user);
  }

  function handleLogout() {
    localStorage.removeItem(TOKEN_KEY);
    setToken(null);
    setUser(null);
    setSubmissions([]);
    setTab("workspace");
  }

  if (!authChecked) {
    return (
      <div className="min-h-screen bg-navy-900 flex items-center justify-center text-white text-sm">
        Loading ChestLens Lab…
      </div>
    );
  }

  if (!token || !user) {
    return <AuthView onAuthenticated={handleAuthenticated} />;
  }

  return (
    <div className="min-h-screen bg-slate-50 flex flex-col md:flex-row">
      {/* Sidebar */}
      <aside className="w-full md:w-64 bg-navy-900 text-slate-200 flex flex-col p-5 shrink-0">
        <div className="flex items-center gap-2.5 mb-8">
          <span className="text-2xl text-teal-500">◉</span>
          <div>
            <div className="font-bold text-white text-lg leading-tight">ChestLens Lab</div>
            <div className="text-[10px] uppercase tracking-widest text-teal-100/80">Research Edition</div>
          </div>
        </div>

        <nav className="flex md:flex-col gap-1.5 overflow-x-auto">
          <button
            type="button"
            onClick={() => setTab("workspace")}
            className={`px-3.5 py-2.5 rounded-lg text-left text-sm font-medium transition ${
              tab === "workspace" ? "bg-navy-700 text-teal-100" : "hover:bg-navy-800 text-slate-300"
            }`}
          >
            Image Workspace
          </button>
          <button
            type="button"
            onClick={() => setTab("history")}
            className={`px-3.5 py-2.5 rounded-lg text-left text-sm font-medium transition ${
              tab === "history" ? "bg-navy-700 text-teal-100" : "hover:bg-navy-800 text-slate-300"
            }`}
          >
            Prediction History
          </button>
          {user.role === "admin" && (
            <button
              type="button"
              onClick={() => setTab("admin")}
              className={`px-3.5 py-2.5 rounded-lg text-left text-sm font-medium transition ${
                tab === "admin" ? "bg-navy-700 text-teal-100" : "hover:bg-navy-800 text-slate-300"
              }`}
            >
              Admin Inbox
            </button>
          )}
        </nav>

        <div className="mt-6 md:mt-auto pt-4 border-t border-navy-700 text-xs text-slate-300 space-y-2">
          <div>
            <div className="font-semibold text-white truncate">{user.full_name}</div>
            <div className="text-slate-400 truncate">{user.email}</div>
            <span className="inline-block mt-1 px-2 py-0.5 rounded bg-navy-700 text-teal-100 uppercase text-[10px] font-bold">
              {user.role}
            </span>
          </div>
          <p className="text-[11px] text-slate-400 leading-relaxed">
            Built for educational research. Not for medical diagnosis.
          </p>
          <button
            type="button"
            onClick={handleLogout}
            className="w-full py-1.5 rounded border border-navy-700 hover:bg-navy-800 text-slate-200 font-medium"
          >
            Sign out
          </button>
        </div>
      </aside>

      {/* Main Content */}
      <div className="flex-1 flex flex-col min-w-0">
        <header className="bg-white border-b border-slate-200 px-6 py-4 flex flex-wrap items-center justify-between gap-2">
          <div className="text-sm text-slate-500">
            Research Workspace <span className="mx-2">/</span>
            <strong className="text-navy-900">
              {tab === "workspace" ? "Image Review" : tab === "history" ? "Prediction History" : "Admin Inbox"}
            </strong>
          </div>
          <span
            className={`text-xs font-semibold px-3 py-1 rounded-full border ${
              modelStatus?.configured
                ? "bg-teal-50 text-teal-700 border-teal-100"
                : "bg-amber-50 text-amber-800 border-amber-200"
            }`}
          >
            {modelStatus?.configured ? `Model: ${modelStatus.model_version}` : "Model not configured"}
          </span>
        </header>

        <main className="flex-1 p-6 max-w-7xl w-full mx-auto">
          {tab === "workspace" && (
            <WorkspaceView
              token={token}
              submissions={submissions}
              modelStatus={modelStatus}
              onRefresh={refreshData}
            />
          )}
          {tab === "history" && <HistoryView token={token} submissions={submissions} onRefresh={refreshData} />}
          {tab === "admin" && user.role === "admin" && <AdminInboxView token={token} />}
        </main>

        <footer className="px-6 py-4 text-xs text-slate-500 border-t border-slate-200 flex justify-between">
          <span>ChestLens Lab · Educational Research Platform</span>
          <span>Not for medical diagnosis.</span>
        </footer>
      </div>
    </div>
  );
}

export default App;
