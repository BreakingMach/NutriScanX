import { useState } from "react";
import { Pie, PieChart, Tooltip } from "recharts";
import "./widgets.css";

const macros = [
  { key: "protein", name: "Protein", fill: "#21765a", factor: 4 },
  { key: "carbs", name: "Carbs", fill: "#efa745", factor: 4 },
  { key: "fat", name: "Fat", fill: "#9881cc", factor: 9 },
];

export default function Chart({
  values,
}: {
  values: Record<string, number | null>;
}) {
  const [active, setActive] = useState("");
  const rows = macros.map((m) => ({
    ...m,
    grams: values[m.key],
    energy: (values[m.key] ?? 0) * m.factor,
    opacity: active && active !== m.key ? 0.35 : 1,
  }));
  const total = rows.reduce((sum, r) => sum + r.energy, 0);
  const known = rows.every((r) => r.grams != null) && total > 0;
  const fraction = (energy: number) =>
    known ? Math.round((100 * energy) / total) + "%" : "—";
  return (
    <div className="nl-chart-wrap">
      <div className="nl-chart">
        <div className="nl-ring">
          {known && (
            <PieChart
              width={166}
              height={166}
              margin={{ left: 0, top: 0, right: 0, bottom: 0 }}
            >
              <Pie
                data={rows.filter((r) => r.energy > 0)}
                dataKey="energy"
                startAngle={90}
                endAngle={-270}
                innerRadius={64}
                outerRadius={82}
                paddingAngle={2}
                cornerRadius={3}
                stroke="none"
                isAnimationActive={false}
              />
              <Tooltip
                allowEscapeViewBox={{ x: true, y: true }}
                isAnimationActive={false}
                formatter={(value) => fraction(Number(value))}
                contentStyle={{
                  background: "var(--panel)",
                  border: "1px solid var(--line)",
                  borderRadius: 10,
                }}
                itemStyle={{ color: "var(--ink)", fontSize: 13 }}
              />
            </PieChart>
          )}
          <div className="nl-center">
            <strong>
              {values.calories == null ? "—" : Math.round(values.calories)}
            </strong>
            <span>kcal</span>
          </div>
        </div>
        <div
          className="nl-legend"
          aria-label="Macronutrients and share of energy"
        >
          {rows.map((r) => (
            <div
              key={r.key}
              onMouseEnter={() => setActive(r.key)}
              onMouseLeave={() => setActive("")}
            >
              <i style={{ background: r.fill }} />
              <span>{r.name}</span>
              <strong>
                {r.grams == null ? "Unknown" : +r.grams.toFixed(1) + " g"}
              </strong>
              <span>{fraction(r.energy)}</span>
            </div>
          ))}
          {!known && <small>Distribution unavailable</small>}
        </div>
      </div>
    </div>
  );
}
