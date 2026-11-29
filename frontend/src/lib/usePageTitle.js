import { useEffect } from "react";

export function usePageTitle(title) {
  useEffect(() => {
    document.title = title ? `${title} | RoadSight AI` : "RoadSight AI";
  }, [title]);
}
