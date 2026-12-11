import React, { useState } from 'react';
import { FileDown, Loader2 } from 'lucide-react';
import { generatePDFReport } from '../../utils/pdfReportGenerator';

export default function PDFExportButton({
  buildReport,
  disabled = false,
  label = 'Export PDF',
  className = '',
}) {
  const [exporting, setExporting] = useState(false);
  const [error, setError] = useState(null);

  const handleExport = async () => {
    if (disabled || exporting) return;
    setExporting(true);
    setError(null);
    try {
      const payload = typeof buildReport === 'function' ? await buildReport() : buildReport;
      if (!payload) {
        setError('No data available to export.');
        return;
      }
      await generatePDFReport(payload);
    } catch (err) {
      setError(err?.message || 'PDF export failed.');
    } finally {
      setExporting(false);
    }
  };

  return (
    <div className="inline-flex flex-col items-end gap-1">
      <button
        type="button"
        onClick={handleExport}
        disabled={disabled || exporting}
        className={`btn-secondary text-xs px-3 py-1.5 text-blue-700 hover:text-blue-800 ${className}`}
        title={disabled ? 'Data not yet loaded' : 'Download PDF report'}
      >
        {exporting ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <FileDown className="h-3.5 w-3.5" />}
        <span>{exporting ? 'Exporting...' : label}</span>
      </button>
      {error && <span className="text-[11px] text-red-400">{error}</span>}
    </div>
  );
}
