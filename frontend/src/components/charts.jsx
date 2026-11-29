// Plain HTML bars. No chart library, so nothing to load and nothing that can look unfinished.
export function BarList({ items }) {
  const max = Math.max(1, ...items.map((i) => i.value));
  return (
    <div>
      {items.map((i) => (
        <div className="barrow" key={i.label}>
          <div>{i.label}</div>
          <div className="bartrack" aria-hidden="true">
            <div className="barfill" style={{ width: `${(100 * i.value) / max}%` }} />
          </div>
          <div className="barcount">{i.value}</div>
        </div>
      ))}
    </div>
  );
}

export function Columns({ items, labelEvery = 1 }) {
  const max = Math.max(1, ...items.map((i) => i.value));
  return (
    <div className="cols" role="img" aria-label={items.map((i) => `${i.title || i.label}: ${i.value}`).join(", ")}>
      {items.map((i, idx) => (
        <div className="col" key={i.label + idx} title={`${i.title || i.label}: ${i.value}`}>
          <div className="val">{i.value || ""}</div>
          <div className="bar" style={{ height: `${(100 * i.value) / max}%` }} />
          <div className="lab">{idx % labelEvery === 0 ? i.label : "\u00a0"}</div>
        </div>
      ))}
    </div>
  );
}
