import { Bar, BarChart as RBarChart, ResponsiveContainer, XAxis } from "recharts";

export interface BarDatum { key: string; axis: string; value: number | null; highlight?: boolean; text: string }

/** Bar chart. A null value is unknown and gets no bar. A hidden table repeats the numbers for screen readers. */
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
              shape={(p: { x?: number; y?: number; width?: number; height?: number; payload?: BarDatum }) => {
                if (!p.payload || p.payload.value === null) return <g />;
                const y = p.y ?? 0, h = p.height ?? 0; // a day with more returns than sales has a negative height
                return (
                  <rect x={p.x} y={Math.min(y, y + h)} width={p.width} height={Math.max(Math.abs(h), 2)} rx={4} className={p.payload.highlight ? "bar-today" : "bar"}>
                    <title>{`${p.payload.key}: ${p.payload.text}`}</title>
                  </rect>
                );
              }}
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
