import { useEffect, useState } from "react";
import api, { errorMessage } from "../api";

const STATUS_STYLES = {
  Pending: "bg-yellow-100 text-yellow-800",
  Processing: "bg-blue-100 text-blue-800",
  Completed: "bg-green-100 text-green-800",
  "Completed with gaps": "bg-yellow-100 text-yellow-800",
  Interrupted: "bg-red-100 text-red-800",
  Failed: "bg-red-100 text-red-800",
};

function ResearchProgress({ task }) {
  if (!task.steps.length) return null;
  return (
    <div className="mt-2 min-w-52">
      <progress aria-label={`${task.ticker} research progress`} value={task.progress} max={100} className="h-2 w-full accent-blue-600" />
      <div aria-hidden="true" className="grid grid-cols-4 text-right text-xs text-gray-500">
        {[25, 50, 75, 100].map((value) => (
          <span className="border-r border-gray-300 pr-1" key={value}>{value}%</span>
        ))}
      </div>
      <details className="mt-1">
        <summary className="cursor-pointer text-blue-700">{task.progress}% · Agent steps</summary>
        <ul className="mt-1 space-y-1">
          {task.steps.map((step) => (
            <li key={step.agent}>
              <span className="capitalize">{step.agent} · {step.status}</span>
              {step.attempts > 0 && <> · Attempt {step.attempts}</>}
              {step.highlight && <p className="text-xs text-gray-700">{step.highlight}</p>}
              {step.message && <p className="text-xs text-gray-600">{step.message}</p>}
            </li>
          ))}
        </ul>
      </details>
    </div>
  );
}

export default function ResearchHistory({ refreshKey }) {
  const [tasks, setTasks] = useState([]);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(true);
  const [refresh, setRefresh] = useState(0);

  useEffect(() => {
    const controller = new AbortController();
    let timer;
    const load = async () => {
      try {
        const { data } = await api.get("/research", { signal: controller.signal });
        if (controller.signal.aborted) return;
        setTasks(data);
        setError("");
        if (data.some((task) => task.steps.length && ["Pending", "Processing"].includes(task.status))) {
          timer = setTimeout(load, 1500);
        }
      } catch (err) {
        if (!controller.signal.aborted) {
          setError(errorMessage(err));
          if (!err.response || err.response.status >= 500) timer = setTimeout(load, 3000);
        }
      } finally {
        if (!controller.signal.aborted) setLoading(false);
      }
    };
    load();
    return () => { controller.abort(); clearTimeout(timer); };
  }, [refreshKey, refresh]);

  const resume = async (task) => {
    try {
      await api.post(`/research/${task.task_id}/resume`);
      setRefresh((value) => value + 1);
    } catch (err) {
      setError(errorMessage(err));
    }
  };

  const download = async (task) => {
    try {
      const { data } = await api.get(`/research/${task.task_id}/report`, { responseType: "blob" });
      const url = URL.createObjectURL(data);
      const link = document.createElement("a");
      link.href = url;
      link.download = `research-${task.ticker}-${task.task_id}.md`;
      link.click();
      setTimeout(() => URL.revokeObjectURL(url), 1000);
    } catch (err) {
      setError(errorMessage(err));
    }
  };
  return (
    <div className="rounded-xl bg-white p-6 shadow">
      <div className="flex items-center justify-between">
        <h3 className="font-semibold text-gray-900">Research History</h3>
        <button className="text-sm text-blue-700" onClick={() => setRefresh((value) => value + 1)}>Refresh</button>
      </div>

      {error && <p className="mt-3 text-sm text-red-600">{error}</p>}
      {loading && <p className="mt-3 text-sm text-gray-500">Loading...</p>}

      {!loading && !error && tasks.length === 0 && (
        <p className="mt-3 text-sm text-gray-500">
          No research yet. Save a stock to your watchlist and click Research.
        </p>
      )}

      {tasks.length > 0 && (
        <div className="mt-4 overflow-x-auto">
          <table className="w-full text-left text-sm">
            <thead className="border-b text-gray-500">
              <tr>
                <th className="py-2 pr-4">Company</th>
                <th className="py-2 pr-4">Ticker</th>
                <th className="py-2 pr-4">Market</th>
                <th className="py-2 pr-4">Saved period preference</th>
                <th className="py-2 pr-4">Date</th>
                <th className="py-2 pr-4">Status</th>
                <th className="py-2">Report</th>
              </tr>
            </thead>
            <tbody className="divide-y">
              {tasks.map((t) => (
                <tr key={t.task_id}>
                  <td className="py-2 pr-4 font-medium text-gray-900">
                    {t.company_name}
                    {t.request && <p className="max-w-56 break-words text-xs font-normal text-gray-600">{t.request}</p>}
                  </td>
                  <td className="py-2 pr-4">{t.ticker}</td>
                  <td className="py-2 pr-4">{t.market}</td>
                  <td className="py-2 pr-4">{t.analysis_period}</td>
                  <td className="py-2 pr-4">{new Date(t.created_at).toLocaleString()}</td>
                  <td className="py-2 pr-4">
                    <span className={`rounded-full px-2 py-0.5 text-xs font-medium ${STATUS_STYLES[t.status] || ""}`}>
                      {t.status}
                    </span>
                    <ResearchProgress task={t} />
                  </td>
                  <td className="py-2">
                    {t.report_ready ? (
                      <button className="text-blue-600 hover:underline" onClick={() => download(t)}>Download report</button>
                    ) : t.status === "Interrupted" ? (
                      <button className="text-blue-600 hover:underline" onClick={() => resume(t)}>Resume research</button>
                    ) : (
                      <span className="text-gray-400">-</span>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}
