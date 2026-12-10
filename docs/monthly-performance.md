# Monthly Performance data contract

The Analytics → Monthly Performance view is scoped to the 10K Takes main account. It reuses `followers.csv` and `metrics.csv` already loaded by the Hub. It makes no external platform requests.

The older `history.csv` is weekly and cannot establish most calendar-month boundaries, so it is excluded from monthly calculations. Only months with a calculable stored value, plus the current month, appear in the picker. The selected months persist in the URL query string.

Follower change is the difference between snapshots recorded on the preceding month's last date and the selected month's last date. For the current month it uses the latest recorded snapshot. The CSVs have dates, not collection times, so these values are labeled partial: exact day-end coverage cannot be verified. A missing boundary remains unavailable.

Monthly impressions require `impressions_daily` or `impressions_total` observations. Existing `views_7d` and `views_total` represent views, not necessarily impressions, and are never relabeled as impressions. Monthly engagements require `engagements_daily` or `engagements_total` observations. `engagements_7d` rolling windows are not summed. Cumulative counters are subtracted only when both calendar-boundary observations exist and the counter has not reset. A reset or missing boundary produces an unavailable value.

As of December 9, 2026, the checked-in main-account data ends on December 2. November 2026 has five platform follower changes, but X/Twitter lacks a month-end boundary. Exact monthly impressions and engagements are unavailable with the current stored data. The dashboard displays these gaps rather than fabricating totals. Adding timestamped daily increments or explicit day-end snapshots would enable full monthly reporting.
