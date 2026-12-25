import { Area, AreaChart, Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { fmtCompact, fmtNumber } from "../utils/format.js";

export default function PriceChart({ data }) {
  const closes = data.map((d) => d.close);
  const min = Math.min(...closes), max = Math.max(...closes);
  const pad = (max - min) * 0.05 || 1;
  const grid = "rgba(148,163,184,.25)";
  return (
    <div>
      <div className="h-72">
        <ResponsiveContainer>
          <AreaChart data={data} margin={{ top: 8, right: 8, left: 0, bottom: 0 }}>
            <defs>
              <linearGradient id="closeFill" x1="0" y1="0" x2="0" y2="1">
                <stop offset="0%" stopColor="#2563eb" stopOpacity={0.25} />
                <stop offset="100%" stopColor="#2563eb" stopOpacity={0} />
              </linearGradient>
            </defs>
            <CartesianGrid stroke={grid} vertical={false} />
            <XAxis dataKey="date" tick={{ fontSize: 11 }} minTickGap={40} />
            <YAxis domain={[min - pad, max + pad]} tick={{ fontSize: 11 }} width={60} tickFormatter={(v) => fmtNumber(v, 0)} />
            <Tooltip formatter={(v, n) => [fmtNumber(v), n]} contentStyle={{ borderRadius: 8, fontSize: 12 }} />
            <Area type="monotone" dataKey="close" name="Close" stroke="#2563eb" strokeWidth={2} fill="url(#closeFill)" />
          </AreaChart>
        </ResponsiveContainer>
      </div>
      <p className="mb-1 mt-3 text-xs font-medium text-slate-500">Volume</p>
      <div className="h-20">
        <ResponsiveContainer>
          <BarChart data={data} margin={{ top: 0, right: 8, left: 0, bottom: 0 }}>
            <XAxis dataKey="date" hide />
            <YAxis tick={{ fontSize: 10 }} width={60} tickFormatter={fmtCompact} />
            <Tooltip formatter={(v) => [fmtCompact(v), "Volume"]} contentStyle={{ borderRadius: 8, fontSize: 12 }} />
            <Bar dataKey="volume" fill="#14b8a6" />
          </BarChart>
        </ResponsiveContainer>
      </div>
    </div>
  );
}
