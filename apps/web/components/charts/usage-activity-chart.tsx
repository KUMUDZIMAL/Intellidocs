"use client";

import {
  Area,
  AreaChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";

const sampleData = [
  { day: "Mon", queries: 12, documents: 2 },
  { day: "Tue", queries: 19, documents: 4 },
  { day: "Wed", queries: 14, documents: 3 },
  { day: "Thu", queries: 28, documents: 6 },
  { day: "Fri", queries: 24, documents: 5 },
  { day: "Sat", queries: 9, documents: 1 },
  { day: "Sun", queries: 16, documents: 3 },
];

export function UsageActivityChart() {
  return (
    <div className="h-[240px] w-full">
      <ResponsiveContainer width="100%" height="100%">
        <AreaChart data={sampleData} margin={{ top: 8, right: 8, left: -18, bottom: 0 }}>
          <defs>
            <linearGradient id="queries" x1="0" y1="0" x2="0" y2="1">
              <stop offset="5%" stopColor="hsl(var(--primary))" stopOpacity={0.35} />
              <stop offset="95%" stopColor="hsl(var(--primary))" stopOpacity={0} />
            </linearGradient>
            <linearGradient id="documents" x1="0" y1="0" x2="0" y2="1">
              <stop offset="5%" stopColor="hsl(var(--muted-foreground))" stopOpacity={0.25} />
              <stop offset="95%" stopColor="hsl(var(--muted-foreground))" stopOpacity={0} />
            </linearGradient>
          </defs>
          <CartesianGrid strokeDasharray="3 3" stroke="hsl(var(--border))" vertical={false} />
          <XAxis
            dataKey="day"
            tickLine={false}
            axisLine={false}
            tick={{ fill: "hsl(var(--muted-foreground))", fontSize: 11 }}
          />
          <YAxis
            tickLine={false}
            axisLine={false}
            tick={{ fill: "hsl(var(--muted-foreground))", fontSize: 11 }}
            width={36}
          />
          <Tooltip
            contentStyle={{
              background: "hsl(var(--popover))",
              border: "1px solid hsl(var(--border))",
              borderRadius: 8,
              fontSize: 12,
            }}
          />
          <Area
            type="monotone"
            dataKey="queries"
            name="Queries"
            stroke="hsl(var(--primary))"
            strokeWidth={2}
            fill="url(#queries)"
          />
          <Area
            type="monotone"
            dataKey="documents"
            name="Documents"
            stroke="hsl(var(--muted-foreground))"
            strokeWidth={1.5}
            fill="url(#documents)"
          />
        </AreaChart>
      </ResponsiveContainer>
    </div>
  );
}
