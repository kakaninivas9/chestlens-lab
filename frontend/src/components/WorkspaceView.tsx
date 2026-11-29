import { useRef, useState } from "react";
import { api } from "../api";
import type { ModelStatus, Submission } from "../types";
import { AuthenticatedImage } from "./AuthenticatedImage";

interface Props {
  token: string;
  submissions: Submission[];
  modelStatus: ModelStatus | null;
  onRefresh: () => Promise<void>;
}

const MAX_BATCH = 20;
const MAX_BYTES = 10 * 1024 * 1024;

export function WorkspaceView({ token, submissions, modelStatus, onRefresh }: Props) {
  const [consentGiven, setConsentGiven] = useState(false);
  const [submitterNote, setSubmitterNote] = useState("");
  const [dragActive, setDragActive] = useState(false);
  const [uploading, setUploading] = useState(false);
  const [uploadError, setUploadError] = useState<string | null>(null);
  const [uploadSuccess, setUploadSuccess] = useState<string | null>(null);

  const [selectedId, setSelectedId] = useState<string | null>(submissions[0]?.id ?? null);
  const [zoom, setZoom] = useState(1);
  const [invert, setInvert] = useState(false);
  const [thresholdPct, setThresholdPct] = useState(50);

  const [running, setRunning] = useState(false);
  const [progress, setProgress] = useState<{ done: number; total: number }>({ done: 0, total: 0 });
  const abortRef = useRef<AbortController | null>(null);
  const fileInputRef = useRef<HTMLInputElement | null>(null);

  const selected = submissions.find((s) => s.id === selectedId) ?? submissions[0] ?? null;
  const pendingItems = submissions.filter((s) => s.status === "ready" || s.status === "error");
  const modelReady = Boolean(modelStatus?.configured);

  function classify(prob: number): "PNEUMONIA" | "NORMAL" {
    return prob >= thresholdPct / 100 ? "PNEUMONIA" : "NORMAL";
  }

  async function handleFiles(fileList: FileList | null) {
    if (!fileList || fileList.length === 0) return;
    setUploadError(null);
    setUploadSuccess(null);

    if (!consentGiven) {
      setUploadError("Please check the consent box before uploading and storing images.");
      return;
    }

    const files = Array.from(fileList);
    if (files.length > MAX_BATCH) {
      setUploadError(`You can upload up to ${MAX_BATCH} images per batch.`);
      return;
    }

    for (const f of files) {
      if (!["image/jpeg", "image/png"].includes(f.type)) {
        setUploadError(`${f.name}: Only JPG and PNG images are supported.`);
        return;
      }
      if (f.size > MAX_BYTES) {
        setUploadError(`${f.name}: Exceeds the 10 MB per-file limit.`);
        return;
      }
    }

    setUploading(true);
    try {
      const created = await api.uploadBatch(token, files, true, submitterNote);
      setUploadSuccess(`Uploaded ${created.length} image${created.length === 1 ? "" : "s"} to private storage.`);
      if (created[0]) setSelectedId(created[0].id);
      await onRefresh();
    } catch (err) {
      setUploadError(err instanceof Error ? err.message : "Upload failed.");
    } finally {
      setUploading(false);
      if (fileInputRef.current) fileInputRef.current.value = "";
    }
  }

  async function handleRunBatch() {
    if (!modelReady || running || pendingItems.length === 0) return;
    setRunning(true);
    setProgress({ done: 0, total: pendingItems.length });

    let completed = 0;
    for (const item of pendingItems) {
      const controller = new AbortController();
      abortRef.current = controller;
      const timer = window.setTimeout(() => controller.abort(), 31000);

      try {
        setSelectedId(item.id);
        await api.predict(token, item.id, thresholdPct / 100, controller.signal);
      } catch (err) {
        if (err instanceof DOMException && err.name === "AbortError") {
          window.clearTimeout(timer);
          break;
        }
        // Individual errors are persisted on the backend submission record
      } finally {
        window.clearTimeout(timer);
        completed += 1;
        setProgress({ done: completed, total: pendingItems.length });
        await onRefresh();
      }
    }

    abortRef.current = null;
    setRunning(false);
  }

  function handleStop() {
    abortRef.current?.abort();
    setRunning(false);
  }

  async function handleDelete(id: string) {
    await api.deleteSubmission(token, id);
    if (selectedId === id) setSelectedId(null);
    await onRefresh();
  }

  return (
    <div className="space-y-6">
      {/* Model status banner */}
      {modelStatus && !modelStatus.configured ? (
        <div
          role="status"
          className="rounded-xl border border-amber-300 bg-amber-50 px-4 py-3 text-sm text-amber-900 flex flex-wrap items-center justify-between gap-2"
        >
          <div>
            <strong>Model not configured:</strong> {modelStatus.message}
          </div>
          <span className="text-xs font-semibold uppercase tracking-wide px-2.5 py-1 rounded bg-amber-200/70">
            Prediction Disabled
          </span>
        </div>
      ) : modelStatus ? (
        <div className="rounded-xl border border-teal-100 bg-teal-50 px-4 py-3 text-sm text-navy-900 flex flex-wrap items-center justify-between gap-2">
          <div>
            <strong>Model ready:</strong> {modelStatus.model_version} ({modelStatus.architecture})
          </div>
          <span className="text-xs text-slate-600">{modelStatus.disclaimer}</span>
        </div>
      ) : null}

      {/* Metrics */}
      <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
        <div className="bg-white rounded-xl border border-slate-200 p-4">
          <div className="text-xs font-semibold uppercase tracking-wider text-slate-500">Saved Images</div>
          <div className="text-2xl font-bold text-navy-900 mt-1">{submissions.length}</div>
          <div className="text-xs text-slate-500 mt-1">Up to {MAX_BATCH} per upload batch</div>
        </div>
        <div className="bg-white rounded-xl border border-slate-200 p-4">
          <div className="text-xs font-semibold uppercase tracking-wider text-slate-500">Analyzed</div>
          <div className="text-2xl font-bold text-teal-600 mt-1">
            {submissions.filter((s) => s.status === "done").length}
          </div>
          <div className="text-xs text-slate-500 mt-1">Persisted in PostgreSQL</div>
        </div>
        <div className="bg-white rounded-xl border border-slate-200 p-4">
          <div className="text-xs font-semibold uppercase tracking-wider text-slate-500">Pending / Needs Attention</div>
          <div className="text-2xl font-bold text-navy-900 mt-1">{pendingItems.length}</div>
          <div className="text-xs text-slate-500 mt-1">Validated JPG and PNG files</div>
        </div>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-12 gap-6 items-start">
        {/* Left: Upload + Gallery */}
        <div className="lg:col-span-7 space-y-6">
          <div className="bg-white rounded-xl border border-slate-200 p-5 space-y-4">
            <div className="flex items-center justify-between">
              <h2 className="text-base font-bold text-navy-900">Upload Chest X-Rays</h2>
              <span className="text-xs font-semibold bg-slate-100 text-slate-600 px-2.5 py-1 rounded-md">
                JPG / PNG · Max 10 MB
              </span>
            </div>

            {/* Retention & consent */}
            <div className="rounded-lg bg-teal-50 border border-teal-100 p-4 text-xs text-navy-800 space-y-2">
              <p className="font-semibold text-navy-900">Storage, Consent &amp; Retention Policy</p>
              <p>
                Uploaded X-rays, timestamps, and model outputs are stored in private object storage and PostgreSQL so
                you can review them across reloads. Consented submissions are also visible in the administrator inbox.
                You may delete any submission at any time, which permanently removes both the image and its database
                record.
              </p>
              <label className="flex items-start gap-2 pt-1 cursor-pointer font-medium text-navy-900">
                <input
                  type="checkbox"
                  checked={consentGiven}
                  onChange={(e) => setConsentGiven(e.target.checked)}
                  className="mt-0.5 accent-teal-600"
                />
                <span>
                  I explicitly consent to storing these images and sharing them with the administrator for research
                  review, and confirm I am authorized to upload them.
                </span>
              </label>
              <div className="pt-1">
                <label className="block font-medium text-slate-700 mb-1">Optional batch reference</label>
                <input
                  type="text"
                  maxLength={120}
                  value={submitterNote}
                  onChange={(e) => setSubmitterNote(e.target.value)}
                  placeholder="e.g. Cohort A"
                  className="w-full rounded-md border border-slate-300 bg-white px-3 py-1.5 text-sm focus:outline-none focus:ring-2 focus:ring-teal-600"
                />
              </div>
            </div>

            {/* Dropzone */}
            <div
              onDragOver={(e) => {
                e.preventDefault();
                setDragActive(true);
              }}
              onDragLeave={() => setDragActive(false)}
              onDrop={(e) => {
                e.preventDefault();
                setDragActive(false);
                void handleFiles(e.dataTransfer.files);
              }}
              onClick={() => fileInputRef.current?.click()}
              role="button"
              tabIndex={0}
              onKeyDown={(e) => {
                if (e.key === "Enter" || e.key === " ") {
                  e.preventDefault();
                  fileInputRef.current?.click();
                }
              }}
              className={`border-2 border-dashed rounded-xl p-6 text-center cursor-pointer transition ${
                dragActive ? "border-teal-600 bg-teal-50" : "border-slate-300 bg-slate-50 hover:border-teal-500"
              }`}
            >
              <input
                ref={fileInputRef}
                type="file"
                accept="image/jpeg,image/png"
                multiple
                className="hidden"
                onChange={(e) => void handleFiles(e.target.files)}
              />
              <p className="text-sm font-semibold text-navy-900">
                {uploading ? "Uploading and validating…" : "Drag and drop chest X-rays here"}
              </p>
              <p className="text-xs text-slate-500 mt-1">
                or <span className="text-teal-600 font-semibold underline">browse files</span> (up to 20 JPG/PNG images)
              </p>
            </div>

            {uploadError && (
              <div role="alert" className="text-xs text-red-700 bg-red-50 border border-red-200 rounded-lg p-3">
                {uploadError}
              </div>
            )}
            {uploadSuccess && (
              <div role="status" className="text-xs text-teal-800 bg-teal-50 border border-teal-200 rounded-lg p-3">
                {uploadSuccess}
              </div>
            )}

            {/* Batch controls */}
            <div className="flex flex-wrap items-center justify-between gap-3 pt-2 border-t border-slate-100">
              <div className="text-xs text-slate-600">
                {running
                  ? `Running batch prediction: ${progress.done} / ${progress.total}`
                  : !modelReady
                    ? "Model not configured — prediction disabled"
                    : `${pendingItems.length} image${pendingItems.length === 1 ? "" : "s"} ready for prediction`}
              </div>
              <div className="flex gap-2">
                {running && (
                  <button
                    type="button"
                    onClick={handleStop}
                    className="px-4 py-2 rounded-lg border border-slate-300 text-xs font-semibold text-slate-700 hover:bg-slate-100"
                  >
                    Stop
                  </button>
                )}
                <button
                  type="button"
                  disabled={!modelReady || running || pendingItems.length === 0}
                  onClick={() => void handleRunBatch()}
                  className="px-4 py-2 rounded-lg bg-teal-600 hover:bg-teal-700 disabled:opacity-45 text-white text-xs font-semibold transition"
                >
                  {running ? "Analyzing…" : "Analyze batch"}
                </button>
              </div>
            </div>
          </div>

          {/* Saved gallery */}
          <div className="bg-white rounded-xl border border-slate-200 p-5">
            <h2 className="text-base font-bold text-navy-900 mb-4">Your Saved Submissions ({submissions.length})</h2>
            {submissions.length === 0 ? (
              <p className="text-sm text-slate-500 py-6 text-center">
                No uploaded images yet. Consent and upload X-rays above to begin.
              </p>
            ) : (
              <div className="grid grid-cols-2 sm:grid-cols-3 gap-3">
                {submissions.map((sub) => (
                  <button
                    key={sub.id}
                    type="button"
                    onClick={() => {
                      setSelectedId(sub.id);
                      setZoom(1);
                      setInvert(false);
                    }}
                    className={`text-left rounded-lg border overflow-hidden transition ${
                      selected?.id === sub.id
                        ? "border-teal-600 ring-2 ring-teal-600/30"
                        : "border-slate-200 hover:border-slate-300"
                    }`}
                  >
                    <AuthenticatedImage
                      submissionId={sub.id}
                      token={token}
                      alt={sub.filename}
                      className="w-full h-24 object-contain bg-navy-950"
                    />
                    <div className="p-2">
                      <div className="text-xs font-medium text-navy-900 truncate">{sub.filename}</div>
                      <div
                        className={`text-[11px] font-semibold mt-0.5 ${
                          sub.status === "done"
                            ? "text-teal-600"
                            : sub.status === "error"
                              ? "text-red-600"
                              : "text-slate-500"
                        }`}
                      >
                        {sub.status === "done" && sub.pneumonia_probability !== null
                          ? `${classify(sub.pneumonia_probability)} (${(sub.pneumonia_probability * 100).toFixed(1)}%)`
                          : sub.status === "error"
                            ? "Error"
                            : "Ready"}
                      </div>
                    </div>
                  </button>
                ))}
              </div>
            )}
          </div>
        </div>

        {/* Right: Inspector */}
        <div className="lg:col-span-5 bg-white rounded-xl border border-slate-200 p-5 space-y-4 lg:sticky lg:top-6">
          <div className="flex items-center justify-between">
            <h2 className="text-base font-bold text-navy-900">Image Inspector</h2>
            {selected && (
              <button
                type="button"
                onClick={() => void handleDelete(selected.id)}
                className="text-xs font-semibold text-red-600 hover:text-red-700"
              >
                Delete image &amp; record
              </button>
            )}
          </div>

          <div className="h-72 rounded-xl bg-navy-950 overflow-hidden flex items-center justify-center border border-slate-200">
            {selected ? (
              <AuthenticatedImage
                submissionId={selected.id}
                token={token}
                alt={`Preview of ${selected.filename}`}
                className="w-full h-full object-contain transition-transform duration-150"
                style={{
                  transform: `scale(${zoom})`,
                  filter: invert ? "invert(1)" : "none",
                }}
              />
            ) : (
              <span className="text-sm text-slate-400">Select an image to preview</span>
            )}
          </div>

          {/* Zoom & Invert */}
          <div className="flex items-center justify-between gap-4 text-xs text-slate-600 py-1">
            <label className="flex items-center gap-2 flex-1">
              <span className="font-medium">Zoom ({zoom.toFixed(1)}×)</span>
              <input
                type="range"
                min={1}
                max={3}
                step={0.1}
                value={zoom}
                onChange={(e) => setZoom(Number(e.target.value))}
                className="w-28 accent-teal-600"
              />
            </label>
            <label className="flex items-center gap-2 cursor-pointer font-medium">
              <input
                type="checkbox"
                checked={invert}
                onChange={(e) => setInvert(e.target.checked)}
                className="accent-teal-600"
              />
              Invert grayscale
            </label>
          </div>

          {selected && (
            <div className="text-xs text-slate-600 space-y-1 border-t border-slate-100 pt-3">
              <div className="font-semibold text-sm text-navy-900 break-all">{selected.filename}</div>
              <div>
                {selected.width} × {selected.height} px · {(selected.size_bytes / 1024).toFixed(1)} KB
              </div>
              {selected.submitter_note && <div>Note: {selected.submitter_note}</div>}
            </div>
          )}

          {/* Result card */}
          <div className="rounded-xl bg-slate-50 border border-slate-200 p-4 space-y-2">
            <div className="text-[11px] font-bold uppercase tracking-wider text-teal-600">Model Output</div>
            {!selected ? (
              <p className="text-xs text-slate-500">Select a submission to inspect model output.</p>
            ) : selected.status === "done" && selected.pneumonia_probability !== null ? (
              <>
                <div className="flex items-baseline justify-between">
                  <span className="text-lg font-bold text-navy-900">
                    {classify(selected.pneumonia_probability)}
                  </span>
                  <span className="text-2xl font-extrabold text-teal-600">
                    {(selected.pneumonia_probability * 100).toFixed(1)}%
                  </span>
                </div>
                <p className="text-xs text-slate-600">
                  Pneumonia score ({selected.model_version ?? "unknown"}) · {selected.duration_ms ?? 0} ms
                </p>
                <p className="text-[11px] text-slate-500">
                  This model score is an educational research output, not diagnostic certainty or a clinical diagnosis.
                </p>
              </>
            ) : selected.status === "error" ? (
              <p className="text-xs text-red-700">{selected.error_message || "Inference failed for this image."}</p>
            ) : (
              <p className="text-xs text-slate-500">
                {modelReady
                  ? "Ready for prediction. Click Analyze batch to run the trained model."
                  : "Model not configured. Upload a trained PyTorch checkpoint on the server to enable predictions."}
              </p>
            )}
          </div>

          {/* Threshold slider */}
          <div className="pt-1">
            <div className="flex justify-between text-xs font-medium text-slate-700 mb-1">
              <span>Classification threshold</span>
              <span className="font-bold text-navy-900">{thresholdPct}%</span>
            </div>
            <input
              type="range"
              min={5}
              max={95}
              value={thresholdPct}
              onChange={(e) => setThresholdPct(Number(e.target.value))}
              className="w-full accent-teal-600"
            />
            <p className="text-[11px] text-slate-500 mt-1">
              Adjusts the decision boundary for displaying NORMAL vs. PNEUMONIA. Not for medical diagnosis.
            </p>
          </div>
        </div>
      </div>
    </div>
  );
}
