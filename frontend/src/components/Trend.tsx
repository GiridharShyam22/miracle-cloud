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
            <linearGradient id="nimbusVolume" x1="0" y1="0" x2="0" y2="1">
              <stop stopColor="#181818" stopOpacity=".16" />
              <stop offset="1" stopColor="#181818" stopOpacity=".01" />
            </linearGradient>
          </defs>
          <CartesianGrid
            vertical={false}
            strokeDasharray="3 3"
            stroke="#E5E5E2"
          />
          <XAxis
            dataKey="day"
            tickFormatter={(v) => v.slice(5)}
            axisLine={false}
            tickLine={false}
            minTickGap={22}
            tickMargin={10}
            stroke="#737373"
          />
          <YAxis axisLine={false} tickLine={false} width={54} stroke="#737373" />
          <Tooltip
            contentStyle={{
              backgroundColor: "#181818",
              border: "none",
              borderRadius: "10px",
              color: "#FFFFFF",
              fontSize: "12px",
            }}
            itemStyle={{ color: "#FFFFFF" }}
            labelStyle={{ color: "#D4D4D0", marginBottom: "2px" }}
          />
          <Area
            name={label}
            type="monotone"
            dataKey="amount"
            stroke="#181818"
            strokeWidth={2}
            fill="url(#nimbusVolume)"
            isAnimationActive={false}
          />
        </AreaChart>
      </ResponsiveContainer>
    </div>
  );
}
