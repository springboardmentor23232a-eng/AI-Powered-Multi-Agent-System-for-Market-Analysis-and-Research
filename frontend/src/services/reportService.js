import api from "./api.js";

const d = (p) => p.then((r) => r.data);

// Module 8: Report Generation. Reports are built from a Supervisor task's stored results.
export const reportService = {
  list: () => d(api.get("/api/reports")),
  get: (taskId) => d(api.get(`/api/reports/tasks/${taskId}`)),
  generate: (taskId) => d(api.post(`/api/reports/tasks/${taskId}`, null, { timeout: 120000 })),
  /** Downloads the report as a file (format: "pdf" or "md"). The login token travels in the request header, so a plain link cannot be used. */
  download: async (taskId, format) => {
    const r = await api.get(`/api/reports/tasks/${taskId}/download`, { params: { format }, responseType: "blob", timeout: 120000 });
    const m = /filename="([^"]+)"/.exec(r.headers["content-disposition"] || "");
    const url = URL.createObjectURL(r.data);
    const a = document.createElement("a");
    a.href = url; a.download = m ? m[1] : `research_report.${format}`;
    document.body.appendChild(a); a.click(); a.remove();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  },
};

/** A failed blob request carries its JSON error as a Blob; read the message out of it. */
export async function downloadError(e) {
  try {
    const data = e?.response?.data;
    if (data instanceof Blob) { const j = JSON.parse(await data.text()); if (j.detail) return String(j.detail); }
  } catch { /* fall through */ }
  return e?.message || "The download failed.";
}
