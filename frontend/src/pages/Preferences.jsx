import { Save } from "lucide-react";
import { useEffect, useState } from "react";
import { Card, ErrorMessage, PageHeader, Select, Spinner } from "../components/ui.jsx";
import useAsync from "../hooks/useAsync.js";
import { errorMessage } from "../services/api.js";
import { preferenceService } from "../services/endpoints.js";
import { MARKETS, PERIODS } from "../utils/constants.js";

export default function Preferences() {
  const { data, loading, error } = useAsync(preferenceService.get, []);
  const [form, setForm] = useState(null);
  const [state, setState] = useState({ saving: false, ok: false, err: null });
  useEffect(() => { if (data) setForm(data); }, [data]);

  const save = async (e) => {
    e.preventDefault();
    setState({ saving: true, ok: false, err: null });
    try { await preferenceService.save(form); setState({ saving: false, ok: true, err: null }); }
    catch (er) { setState({ saving: false, ok: false, err: errorMessage(er) }); }
  };

  return (
    <>
      <PageHeader title="Preferences" subtitle="Defaults used across the dashboard." />
      {loading ? <Spinner /> : error ? <ErrorMessage message={error} /> : form && (
        <Card className="max-w-xl">
          <form onSubmit={save} className="space-y-5">
            <ErrorMessage message={state.err} />
            {state.ok && <p className="rounded-lg bg-teal-50 p-3 text-sm text-teal-700 dark:bg-teal-500/10 dark:text-teal-300">Preferences saved.</p>}
            <div><label className="mb-1 block text-sm font-medium">Preferred stock market</label>
              <Select value={form.preferred_market} onChange={(v) => setForm({ ...form, preferred_market: v })} options={MARKETS} /></div>
            <div><label className="mb-1 block text-sm font-medium">Analysis period</label>
              <Select value={form.analysis_period} onChange={(v) => setForm({ ...form, analysis_period: v })} options={PERIODS} /></div>
            <button className="btn-primary" disabled={state.saving}><Save className="h-4 w-4" /> {state.saving ? "Saving…" : "Save Preferences"}</button>
          </form>
        </Card>)}
    </>
  );
}
