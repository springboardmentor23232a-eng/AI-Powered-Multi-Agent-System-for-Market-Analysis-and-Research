import React from 'react';
import createPlotlyComponent from 'react-plotly.js/factory';
import Plotly from 'plotly.js-dist-min';
import { BarChart3 } from 'lucide-react';

const Plot = createPlotlyComponent(Plotly);

const FundamentalChart = ({ historical = [], ticker, currency = 'INR', isDark = true }) => {
  if (!historical || historical.length === 0) {
    return null;
  }

  const dates = historical.map((h) => h.fiscal_date);
  const divisor = currency === 'USD' ? 1e9 : 1e7; // Billions USD or Crores INR
  const unitLabel = currency === 'USD' ? '($B)' : '(₹ Cr)';

  const revenues = historical.map((h) => (h.total_revenue != null ? Number((h.total_revenue / divisor).toFixed(2)) : null));
  const opIncomes = historical.map((h) => (h.operating_income != null ? Number((h.operating_income / divisor).toFixed(2)) : null));
  const netIncomes = historical.map((h) => (h.net_income != null ? Number((h.net_income / divisor).toFixed(2)) : null));

  const gridColor = isDark ? '#1e293b' : '#e2e8f0';
  const textColor = isDark ? '#94a3b8' : '#475569';

  return (
    <div className={`border rounded-2xl p-5 shadow-sm ${isDark ? 'bg-slate-900 border-slate-800' : 'bg-white border-slate-200'}`}>
      <div className="flex items-center justify-between mb-3">
        <div className="flex items-center space-x-2">
          <BarChart3 className="h-4 w-4 text-emerald-500" />
          <h3 className={`text-xs font-mono font-bold uppercase tracking-wider ${isDark ? 'text-white' : 'text-slate-900'}`}>
            MULTI-YEAR REVENUE & EARNINGS COMPARISON {unitLabel} // {ticker}
          </h3>
        </div>
        <span className="text-[10px] font-mono text-slate-400">Live Fiscal Filings (yfinance)</span>
      </div>

      <Plot
        data={[
          {
            type: 'bar',
            name: `Total Revenue ${unitLabel}`,
            x: dates,
            y: revenues,
            marker: { color: '#0ea5e9' },
          },
          {
            type: 'bar',
            name: `Operating Income ${unitLabel}`,
            x: dates,
            y: opIncomes,
            marker: { color: '#6366f1' },
          },
          {
            type: 'bar',
            name: `Net Income ${unitLabel}`,
            x: dates,
            y: netIncomes,
            marker: { color: '#10b981' },
          },
        ]}
        layout={{
          barmode: 'group',
          autosize: true,
          height: 290,
          margin: { l: 55, r: 20, t: 10, b: 40 },
          paper_bgcolor: 'rgba(0,0,0,0)',
          plot_bgcolor: 'rgba(0,0,0,0)',
          font: { color: textColor, family: 'monospace', size: 11 },
          legend: { orientation: 'h', y: 1.12, x: 0 },
          xaxis: { gridcolor: gridColor, type: 'category' },
          yaxis: { gridcolor: gridColor, title: { text: unitLabel, font: { size: 10 } } },
        }}
        config={{ responsive: true, displaylogo: false }}
        style={{ width: '100%', height: '290px' }}
        useResizeHandler={true}
      />
    </div>
  );
};

export default FundamentalChart;

