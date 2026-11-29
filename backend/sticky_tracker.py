"""A small, transparent alternative to ByteTrack for our live feed.

Why: ByteTrack assumes 25-30 pictures a second with tiny motion between them. Our live feed gets
about 3 pictures a second over a phone network, so a box can shift a lot between pictures. ByteTrack's
ID-matching then either loses track of real potholes (never confirms them) or, if loosened, merges two
separate nearby potholes into one. This replaces it with simple, frame-to-frame box matching that we can
see and tune directly: no hidden state, no ID churn.

Matching rule (v2): two boxes in consecutive pictures are the same pothole if EITHER they overlap enough
(IoU >= match_iou) OR their centres are close relative to their own size (this is the part added after
real phone testing: a small, far-away pothole's box only has to drift a few pixels before IoU-only
matching call it "new", because a few pixels is a much bigger fraction of a small box than of a large
one near the camera; matching by centre distance scaled to box size treats near and far potholes fairly).

Rule for counting: once a candidate has been matched in CONFIRM_STREAK consecutive pictures it is counted
once. A short gap (one missed picture) does not reset the streak, only missing it for MAX_MISSED pictures
in a row does.

update() always returns one result per input box, IN THE SAME ORDER the boxes were given - so calling
code can safely pair each result with that box's own confidence score, colour, etc. by position.
"""
import math
from itertools import count


def box_iou(a, b):
    ix1, iy1 = max(a[0], b[0]), max(a[1], b[1])
    ix2, iy2 = min(a[2], b[2]), min(a[3], b[3])
    inter = max(0.0, ix2 - ix1) * max(0.0, iy2 - iy1)
    union = (a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - inter
    return inter / union if union > 0 else 0.0


def center_dist_norm(a, b):
    """Distance between the two boxes' centres, divided by their average diagonal length.
    0 = same centre. Around 1.0 or more usually means two genuinely different objects."""
    ax, ay = (a[0] + a[2]) / 2, (a[1] + a[3]) / 2
    bx, by = (b[0] + b[2]) / 2, (b[1] + b[3]) / 2
    dist = math.hypot(ax - bx, ay - by)
    diag_a = math.hypot(a[2] - a[0], a[3] - a[1])
    diag_b = math.hypot(b[2] - b[0], b[3] - b[1])
    avg_diag = max((diag_a + diag_b) / 2, 1e-6)
    return dist / avg_diag


class StickyTracker:
    def __init__(self, match_iou=0.2, center_thresh=0.6, confirm_streak=2, max_missed=4):
        self.match_iou = match_iou
        self.center_thresh = center_thresh
        self.confirm_streak = confirm_streak
        self.max_missed = max_missed
        self.candidates = {}        # id -> {"box": [...], "streak": int, "missed": int, "confirmed": bool}
        self._ids = count(1)
        self.confirmed_count = 0

    def _is_match(self, box, cand_box):
        return box_iou(box, cand_box) >= self.match_iou or center_dist_norm(box, cand_box) <= self.center_thresh

    def update(self, boxes):
        """boxes: list of [x1, y1, x2, y2] for this picture.
        Returns a list the SAME LENGTH and ORDER as boxes: (candidate_id, box, just_confirmed) per box."""
        pairs = []
        for bi, b in enumerate(boxes):
            for ci, c in self.candidates.items():
                if self._is_match(b, c["box"]):
                    pairs.append((box_iou(b, c["box"]), bi, ci))
        pairs.sort(key=lambda p: -p[0])

        box_to_cand = {}            # box index -> candidate id, exactly one of each
        used_c = set()
        for _, bi, ci in pairs:
            if bi in box_to_cand or ci in used_c:
                continue
            box_to_cand[bi] = ci
            used_c.add(ci)

        for bi, ci in box_to_cand.items():
            c = self.candidates[ci]
            c["box"] = boxes[bi]
            c["streak"] += 1
            c["missed"] = 0

        for bi in range(len(boxes)):
            if bi not in box_to_cand:
                cid = next(self._ids)
                self.candidates[cid] = {"box": boxes[bi], "streak": 1, "missed": 0, "confirmed": False}
                box_to_cand[bi] = cid

        touched = set(box_to_cand.values())
        for ci in list(self.candidates.keys()):
            if ci not in touched:
                self.candidates[ci]["missed"] += 1
                if self.candidates[ci]["missed"] > self.max_missed:
                    del self.candidates[ci]

        out = []
        for bi in range(len(boxes)):               # <-- output strictly follows input order
            ci = box_to_cand[bi]
            c = self.candidates[ci]
            just_confirmed = False
            if not c["confirmed"] and c["streak"] >= self.confirm_streak:
                c["confirmed"] = True
                just_confirmed = True
                self.confirmed_count += 1
            out.append((ci, boxes[bi], just_confirmed))
        return out
