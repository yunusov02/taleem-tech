from datetime import date
from apps.types import WeekDays


def dates_in_range_for_weekdays(
    selected: list[WeekDays],
    start: date,
    end: date
) -> list[date]:
    if end < start:
        return []
    target_ints = {WEEKDAY_TO_INT[d] for d in selected}
    cursor = start
    out: list[date] = []
    while cursor <= end:
        if cursor.weekday() in target_ints:
            out.append(cursor)
        cursor += timedelta(days=1)
    return out




def dates_in_range_for_weekdays_fast(
    selected: list[WeekDays],
    start: date,
    end: date
) -> list[date]:
    if end < start or not selected:
        return []
    target_ints = sorted(WEEKDAY_TO_INT[d] for d in selected)
    start_wd = start.weekday()
    first_hits: list[date] = []
    # Compute first date for each selected weekday
    for wd in target_ints:
        delta_days = (wd - start_wd) % 7
        first_date = start + timedelta(days=delta_days)
        if first_date <= end:
            first_hits.append(first_date)
    # Merge k sorted arithmetic progressions using a heap
    import heapq
    heap = [(d, WEEKDAY_TO_INT[INT_TO_WEEKDAY[d.weekday()]]) for d in first_hits]  # store (date, weekday_int)
    heapq.heapify(heap)
    result: list[date] = []
    while heap:
        d, wd_int = heapq.heappop(heap)
        result.append(d)
        next_d = d + timedelta(days=7)
        if next_d <= end:
            heapq.heappush(heap, (next_d, wd_int))
    return result



def next_occurrences(
    selected: list[WeekDays],
    start: date,
    count: int
) -> list[date]:
    if count <= 0 or not selected:
        return []
    target_ints = sorted(WEEKDAY_TO_INT[d] for d in selected)
    start_wd = start.weekday()
    # precompute first hit for each selected weekday
    firsts = []
    for wd in target_ints:
        delta = (wd - start_wd) % 7
        firsts.append(start + timedelta(days=delta))
    import heapq
    heap = [(d, WEEKDAY_TO_INT[INT_TO_WEEKDAY[d.weekday()]]) for d in firsts]
    heapq.heapify(heap)
    out: list[date] = []
    while heap and len(out) < count:
        d, wd_int = heapq.heappop(heap)
        out.append(d)
        heapq.heappush(heap, (d + timedelta(days=7), wd_int))
    return out

