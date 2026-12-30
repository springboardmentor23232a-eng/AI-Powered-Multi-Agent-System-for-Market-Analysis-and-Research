import api from "./api.js";

const d = (p) => p.then((r) => r.data);

// Module 10: Testing and Evaluation. Everything is measured from stored results; no agent is re-run.
export const evaluationService = {
  overview: () => d(api.get("/api/evaluation")),
  task: (taskId) => d(api.get(`/api/evaluation/tasks/${taskId}`, { timeout: 120000 })),
  /** Downloads the Markdown results document. The login token travels in the request header. */
  exportMarkdown: async () => {
    const r = await api.get("/api/evaluation/export", { responseType: "blob", timeout: 180000 });
    const url = URL.createObjectURL(r.data);
    const a = document.createElement("a");
    a.href = url; a.download = "evaluation_results.md";
    document.body.appendChild(a); a.click(); a.remove();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  },
};
