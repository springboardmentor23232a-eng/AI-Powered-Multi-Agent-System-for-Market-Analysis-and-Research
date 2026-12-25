import api from "./api.js";

const d = (p) => p.then((r) => r.data);

// Module 7: Supervisor Agent. A task runs in the background; the page polls its progress.
export const supervisorService = {
  start: (payload) => d(api.post("/api/supervisor/tasks", payload)),
  list: () => d(api.get("/api/supervisor/tasks")),
  detail: (id) => d(api.get(`/api/supervisor/tasks/${id}`)),
  sources: (id) => d(api.get(`/api/supervisor/tasks/${id}/sources`)),
};
