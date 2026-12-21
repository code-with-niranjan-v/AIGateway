import { dollars } from "../services/format";
export default function SpendChart({ daily }) {
  const max = Math.max(1, ...daily.map((d) => d.cost));
  const points = daily.map(({ cost, day }, i) => ({
    x: 102 + i * 18,
    y: 196 - (cost / max) * 174,
    day,
    cost,
  }));
  return (
    <svg
      role="img"
      aria-label="Daily spend in dollars over 30 days"
      className="chart"
      viewBox="0 0 658 235"
    >
      <defs>
        <linearGradient id="shade" x2="0" y2="1">
          <stop stopColor="#d8afff" stopOpacity=".6" />
          <stop offset="1" stopColor="#f9f4ff" stopOpacity=".4" />
        </linearGradient>
      </defs>
      {[0, 1, 2, 3, 4].map((n) => (
        <g key={n}>
          <text x={0} y={26 + n * 43.5}>
            {dollars(max * (1 - n / 4))}
          </text>
          <path d={"M102 " + (22 + n * 43.5) + "H624"} stroke="#eae6f1" />
        </g>
      ))}
      <path
        fill="url(#shade)"
        d={
          "M102 196 " +
          points.map((p) => "L" + p.x + " " + p.y).join(" ") +
          " L624 196Z"
        }
      />
      <polyline
        points={points.map((p) => p.x + "," + p.y).join(" ")}
        stroke="#7906ce"
        fill="none"
        strokeWidth="3"
        strokeLinejoin="round"
      />
      {points.map(({ x, y, day, cost }, i) => (
        <g key={day}>
          <circle cx={x} cy={y} r="5" fill="transparent">
            <title>{day + " · " + dollars(cost)}</title>
          </circle>
          {(i % 6 === 0 || i === 29) && (
            <text x={x} y="222" textAnchor="middle">
              {day.slice(5)}
            </text>
          )}
        </g>
      ))}
    </svg>
  );
}
