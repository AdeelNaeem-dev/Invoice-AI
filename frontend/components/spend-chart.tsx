"use client";

import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { Table, Td, Th } from "@/components/ui/table";
import { formatMoney } from "@/lib/format";

export interface Datum {
  label: string;
  total: string; // exact decimal string; converted to a number only to size the bar
}

const SERIES = "#2a78d6";
const compact = new Intl.NumberFormat("en", { notation: "compact" });

/** One series, so one hue and no legend; the table below is the accessible view. */
export function SpendChart({
  data,
  currency,
  name,
  horizontal = false,
}: {
  data: Datum[];
  currency: string;
  name: string;
  horizontal?: boolean;
}) {
  const rows = data.map((d) => ({ ...d, value: Number(d.total) }));
  const height = horizontal ? Math.max(160, rows.length * 34 + 40) : 260;
  const numberAxis = { type: "number" as const, tickFormatter: (v: number) => compact.format(v) };
  const labelAxis = { type: "category" as const, dataKey: "label" };
  const axisStyle = { tick: { fontSize: 12, fill: "#64748b" }, tickLine: false, stroke: "#cbd5e1" };

  return (
    <>
      <ResponsiveContainer width="100%" height={height}>
        <BarChart data={rows} layout={horizontal ? "vertical" : "horizontal"} accessibilityLayer>
          <CartesianGrid stroke="#e2e8f0" vertical={horizontal} horizontal={!horizontal} />
          <XAxis {...(horizontal ? numberAxis : labelAxis)} {...axisStyle} />
          <YAxis {...(horizontal ? { ...labelAxis, width: 170 } : numberAxis)} {...axisStyle} />
          <Tooltip
            cursor={{ fill: "#f1f5f9" }}
            formatter={(_value, _key, item) => [formatMoney(item.payload.total, currency), "Received"]}
          />
          <Bar dataKey="value" isAnimationActive={false}fill={SERIES} maxBarSize={24} radius={horizontal ? [0, 4, 4, 0] : [4, 4, 0, 0]} />
        </BarChart>
      </ResponsiveContainer>
      <details className="mt-2 text-sm">
        <summary className="cursor-pointer text-slate-500">View as table</summary>
        <Table>
          <thead>
            <tr>
              <Th>{name}</Th>
              <Th className="text-right">Received</Th>
            </tr>
          </thead>
          <tbody>
            {data.map((d) => (
              <tr key={d.label}>
                <Td>{d.label}</Td>
                <Td className="text-right tabular-nums">{formatMoney(d.total, currency)}</Td>
              </tr>
            ))}
          </tbody>
        </Table>
      </details>
    </>
  );
}
