import { useRef, useState } from "react";

// Draw, select and delete boxes on a picture. Coordinates are in the picture's own pixels.
export default function BoxEditor({ src, width, height, boxes, onChange, original }) {
  const svgRef = useRef(null);
  const start = useRef(null);
  const [sel, setSel] = useState(-1);
  const [draft, setDraft] = useState(null);

  const toImg = (e) => {
    const r = svgRef.current.getBoundingClientRect();
    return {
      x: Math.min(width, Math.max(0, ((e.clientX - r.left) / r.width) * width)),
      y: Math.min(height, Math.max(0, ((e.clientY - r.top) / r.height) * height)),
    };
  };

  function down(e) {
    if (e.button !== undefined && e.button !== 0) return;
    const p = toImg(e);
    start.current = p;
    setDraft({ x1: p.x, y1: p.y, x2: p.x, y2: p.y });
    if (e.currentTarget.setPointerCapture) e.currentTarget.setPointerCapture(e.pointerId);
  }
  function move(e) {
    if (!start.current) return;
    const p = toImg(e);
    setDraft({ x1: start.current.x, y1: start.current.y, x2: p.x, y2: p.y });
  }
  function up(e) {
    if (!start.current) return;
    const s = start.current;
    const p = toImg(e);
    start.current = null;
    setDraft(null);
    const x1 = Math.min(s.x, p.x), x2 = Math.max(s.x, p.x), y1 = Math.min(s.y, p.y), y2 = Math.max(s.y, p.y);
    if (x2 - x1 >= 8 && y2 - y1 >= 8) {
      onChange([...boxes, { x1: Math.round(x1), y1: Math.round(y1), x2: Math.round(x2), y2: Math.round(y2) }]);
      setSel(boxes.length);
      return;
    }
    // a plain click selects the smallest box under the pointer
    let hit = -1, best = Infinity;
    boxes.forEach((b, i) => {
      if (p.x >= b.x1 && p.x <= b.x2 && p.y >= b.y1 && p.y <= b.y2) {
        const a = (b.x2 - b.x1) * (b.y2 - b.y1);
        if (a < best) { best = a; hit = i; }
      }
    });
    setSel(hit);
  }
  function removeSelected() {
    if (sel < 0) return;
    onChange(boxes.filter((_, i) => i !== sel));
    setSel(-1);
  }

  return (
    <div>
      <div
        className="boxedit"
        tabIndex={0}
        onKeyDown={(e) => (e.key === "Delete" || e.key === "Backspace") && (e.preventDefault(), removeSelected())}
      >
        <img src={src} alt="Photo shared by a user, to review" draggable={false} />
        <svg
          ref={svgRef}
          viewBox={`0 0 ${width} ${height}`}
          preserveAspectRatio="none"
          onPointerDown={down}
          onPointerMove={move}
          onPointerUp={up}
          role="application"
          aria-label="Box editor. Drag to draw a box, click a box to select it."
        >
          {boxes.map((b, i) => (
            <rect
              key={i}
              x={b.x1}
              y={b.y1}
              width={b.x2 - b.x1}
              height={b.y2 - b.y1}
              fill={i === sel ? "rgba(31,95,139,0.25)" : "rgba(232,137,12,0.12)"}
              stroke={i === sel ? "#1f5f8b" : "#e8890c"}
              strokeWidth={i === sel ? 3 : 2}
              vectorEffect="non-scaling-stroke"
            />
          ))}
          {draft ? (
            <rect
              x={Math.min(draft.x1, draft.x2)}
              y={Math.min(draft.y1, draft.y2)}
              width={Math.abs(draft.x2 - draft.x1)}
              height={Math.abs(draft.y2 - draft.y1)}
              fill="none"
              stroke="#ffffff"
              strokeDasharray="6 4"
              strokeWidth={2}
              vectorEffect="non-scaling-stroke"
            />
          ) : null}
        </svg>
      </div>
      <div className="btn-row" style={{ marginTop: 10 }}>
        <button type="button" className="btn btn-quiet btn-small" onClick={removeSelected} disabled={sel < 0}>
          Delete selected box
        </button>
        <button type="button" className="btn btn-quiet btn-small" onClick={() => { onChange([]); setSel(-1); }} disabled={!boxes.length}>
          Remove all boxes
        </button>
        <button type="button" className="btn btn-quiet btn-small" onClick={() => { onChange(original.map((b) => ({ ...b }))); setSel(-1); }}>
          Reset to the model's boxes
        </button>
      </div>
      <p className="hint">Drag on the picture to draw a box. Click a box to select it, then delete it. {boxes.length} box(es) now.</p>
    </div>
  );
}
