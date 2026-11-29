import { useEffect, useRef, useState } from "react";
import { drawHeat } from "../lib/heat.js";

// A heatmap drawn in the browser from a picture and its detections (used for photo checks, where nothing is stored).
export default function HeatPicture({ src, dets, refW, refH, scheme, mode, opacity }) {
  const ref = useRef(null);
  const [failed, setFailed] = useState(false);
  useEffect(() => {
    let alive = true;
    setFailed(false);
    const img = new Image();
    img.onload = () => {
      if (alive && ref.current && !drawHeat(ref.current, img, dets, refW, refH, { scheme, mode, opacity })) setFailed(true);
    };
    img.onerror = () => alive && setFailed(true);
    img.src = src;
    return () => {
      alive = false;
    };
  }, [src, dets, refW, refH, scheme, mode, opacity]);
  return failed ? (
    <p className="muted">This browser cannot draw the heatmap.</p>
  ) : (
    <canvas ref={ref} role="img" aria-label="Heatmap of the detections" />
  );
}
