"""Bounded interval lookup for ambiguous trip identities across file/API sources."""

from bisect import bisect_left, bisect_right

from app.modules.auth.service import aware


def intervals_overlap(start, end, other_start, other_end):
    start, end = aware(start), aware(end or start)
    other_start, other_end = aware(other_start), aware(other_end or other_start)
    if start == end:
        return start == other_start == other_end or other_start < start < other_end
    if other_start == other_end:
        return start < other_start < end
    return start < other_end and other_start < end


class IntervalIndex:
    """Sorted starts and prefix-max ends avoid scanning the full history per row."""

    def __init__(self, intervals):
        self.rows = sorted((aware(a), aware(b or a), key) for a, b, key in intervals)
        self.starts = [a for a, _, _ in self.rows]
        self.maximum_ends = []
        for _, end, _ in self.rows:
            self.maximum_ends.append(max(end, self.maximum_ends[-1]) if self.maximum_ends else end)

    def has_overlap(self, start, end, *, excluding_key):
        start, end = aware(start), aware(end or start)
        low = bisect_left(self.maximum_ends, start)
        high = bisect_right(self.starts, end)
        for index in range(low, high):
            a, b, key = self.rows[index]
            if key != excluding_key and intervals_overlap(start, end, a, b):
                return True
        return False
