import React, { useEffect, useRef } from 'react';
import Plotly from 'plotly.js-dist-min';

interface PlotlyChartProps {
  data: Record<string, unknown>[];
  layout: Record<string, unknown>;
  className?: string;
}

export const PlotlyChart: React.FC<PlotlyChartProps> = ({ data, layout, className }) => {
  const containerRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    const el = containerRef.current;
    if (!el) return;

    const mergedLayout: Record<string, unknown> = {
      paper_bgcolor: 'rgba(13, 19, 34, 0)',
      plot_bgcolor: 'rgba(7, 11, 20, 0.6)',
      font: { color: '#cbd5e1', family: 'Inter, system-ui, sans-serif', size: 11 },
      margin: { t: 36, r: 20, b: 36, l: 52 },
      xaxis: {
        gridcolor: '#1e293b',
        zerolinecolor: '#334155',
      },
      yaxis: {
        gridcolor: '#1e293b',
        zerolinecolor: '#334155',
      },
      legend: {
        orientation: 'h',
        y: 1.12,
        x: 0,
        font: { size: 11 },
      },
      autosize: true,
      ...layout,
    };

    Plotly.react(el, data, mergedLayout, {
      responsive: true,
      displayModeBar: true,
      displaylogo: false,
    });

    const handleResize = () => {
      if (containerRef.current && Plotly.Plots?.resize) {
        Plotly.Plots.resize(containerRef.current);
      }
    };
    window.addEventListener('resize', handleResize);
    return () => {
      window.removeEventListener('resize', handleResize);
    };
  }, [data, layout]);

  useEffect(() => {
    const el = containerRef.current;
    return () => {
      if (el) {
        Plotly.purge(el);
      }
    };
  }, []);

  return <div ref={containerRef} className={className || 'w-full h-80'} />;
};
