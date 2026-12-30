import api from "./api.js";

const d = (p) => p.then((r) => r.data);

// Module 7: Supervisor Agent. A task runs in the background; the page polls its progress.
export const supervisorService = {
  start: (payload) => d(api.post("/api/supervisor/tasks", payload)),
  aiTest: () => d(api.post("/api/supervisor/ai/test", {}, { timeout: 90000 })),
  aiStatus: () => d(api.get("/api/supervisor/ai")),
  list: () => d(api.get("/api/supervisor/tasks")),
  detail: (id) => d(api.get(`/api/supervisor/tasks/${id}`)),
  agent: (id, name) => d(api.get(`/api/supervisor/tasks/${id}/agents/${name}`)),
  sources: (id) => d(api.get(`/api/supervisor/tasks/${id}/sources`)),
};
