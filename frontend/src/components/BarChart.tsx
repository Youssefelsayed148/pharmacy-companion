import { Bar, BarChart as RBarChart, ResponsiveContainer, XAxis } from "recharts";

export interface BarDatum { key: string; axis: string; value: number; highlight?: boolean; text: string }

/** Bar chart. A hidden table repeats the numbers for screen readers. */
export function BarChart({ data, caption, height = 140, columnLabel, valueLabel }: {
  data: BarDatum[]; caption: string; height?: number; columnLabel: string; valueLabel: string;
}) {
  const reduce = typeof matchMedia === "function" && matchMedia("(prefers-reduced-motion: reduce)").matches;
  return (
    <div>
      {/* Time runs left to right in every language, so the chart stays LTR inside an RTL page. */}
      <div style={{ height }} dir="ltr" aria-hidden="true">
        <ResponsiveContainer width="100%" height="100%">
          <RBarChart accessibilityLayer={false} data={data} margin={{ top: 4, right: 0, bottom: 0, left: 0 }}>
            <XAxis dataKey="axis" tickLine={false} axisLine={false} interval={0} tick={{ fontSize: 10, fill: "var(--muted)" }} />
            <Bar
              dataKey="value" isAnimationActive={!reduce} animationDuration={600}
              shape={(p: { x?: number; y?: number; width?: number; height?: number; payload?: BarDatum }) => (
                <rect x={p.x} y={p.y} width={p.width} height={Math.max(p.height ?? 0, 2)} rx={4} className={p.payload?.highlight ? "bar-today" : "bar"} />
              )}
            />
          </RBarChart>
        </ResponsiveContainer>
      </div>
      <table className="sr-only">
        <caption>{caption}</caption>
        <thead><tr><th scope="col">{columnLabel}</th><th scope="col">{valueLabel}</th></tr></thead>
        <tbody>{data.map((d) => <tr key={d.key}><th scope="row">{d.key}</th><td>{d.text}</td></tr>)}</tbody>
      </table>
    </div>
  );
}
