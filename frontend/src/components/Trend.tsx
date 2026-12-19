import {
  AreaChart,
  Area,
  CartesianGrid,
  Tooltip,
  XAxis,
  YAxis,
  ResponsiveContainer,
} from "recharts";
export default function Trend({
  rows,
  label,
}: {
  rows: { day: string; amount: number | null }[];
  label: string;
}) {
  return (
    <div className="h-60 text-xs mt-5">
      <ResponsiveContainer width="100%" height="100%">
        <AreaChart data={rows} margin={{ right: 18, bottom: 10 }}>
          <defs>
            <linearGradient id="volume" x1="0" y1="0" x2="0" y2="1">
              <stop stopColor="#2563eb" stopOpacity=".28" />
              <stop offset="1" stopColor="#2563eb" stopOpacity=".01" />
            </linearGradient>
          </defs>
          <CartesianGrid
            vertical={false}
            strokeDasharray="4 4"
            stroke="#e1e8f3"
          />
          <XAxis
            dataKey="day"
            tickFormatter={(v) => v.slice(5)}
            axisLine={false}
            tickLine={false}
            minTickGap={22}
            tickMargin={10}
          />
          <YAxis axisLine={false} tickLine={false} width={54} />
          <Tooltip />
          <Area
            name={label}
            type="monotone"
            dataKey="amount"
            stroke="#2563eb"
            strokeWidth={2.5}
            fill="url(#volume)"
            isAnimationActive={false}
          />
        </AreaChart>
      </ResponsiveContainer>
    </div>
  );
}
