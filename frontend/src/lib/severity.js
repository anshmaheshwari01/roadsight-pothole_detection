// Tier cut-offs are provisional: they only decide colours and labels, not the score itself.
export const TIER_LIMITS = { mediumFrom: 0.45, highFrom: 0.6 };
export const tierOf = (s) => (s >= TIER_LIMITS.highFrom ? "high" : s >= TIER_LIMITS.mediumFrom ? "medium" : "low");
export const TIER_LABEL = { low: "Low", medium: "Medium", high: "High" };
export const TIER_COLOR = { low: "#2f7d4f", medium: "#9a6a12", high: "#b3261e" };

export const STATUSES = ["detected", "pending-review", "verified", "assigned", "repaired", "rejected"];
export const STATUS_LABEL = {
  detected: "Detected",
  "pending-review": "Pending review",
  verified: "Verified",
  assigned: "Assigned",
  repaired: "Repaired",
  rejected: "Rejected",
};

export const fmtTime = (iso) => (iso ? new Date(iso).toLocaleString() : "never");
export const fmtNum = (n, d = 2) => (n === null || n === undefined || Number.isNaN(Number(n)) ? "none" : Number(n).toFixed(d));
export const hasGps = (r) => r.lat !== null && r.lat !== undefined && r.lon !== null && r.lon !== undefined;
