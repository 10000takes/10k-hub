# X account Overview import

The X API integration provides follower snapshots and sampled post counter changes, but no account-wide daily activity feed. For account-wide monthly activity, export **Analytics → Overview → Download CSV** while signed in to `@10K_Takes`. This is a manual import of the account's own data; the 100-post estimates remain separate.

The export does not identify the account or say when it was captured. Confirm the signed-in account and choose the last fully completed date before importing. Preview first:

```sh
python3 scripts/import_x_account_overview.py /path/to/account_overview_analytics.csv --account '10K Takes' --through YYYY-MM-DD
```

Then add `--apply`. The command updates `metrics.csv` only, rejects conflicting stored values, and is safe to repeat with the same export. Commit the resulting `metrics.csv` change to publish it. Do not use a day that was still in progress when the export was downloaded, even if the import is run later.

X's **Impressions** column supplies the Hub's consolidated **Views** metric and the native **Impressions** metric. These are two labels for the same X count, not two additive counts. X **Engagements** supplies the Hub's engagement total. The export's **Video views** and **Media views** columns are different measures and are not added. Daily new follows and unfollows are not imported because follower growth comes from stored follower snapshots. X does not specify the export's reporting timezone, so cross-platform calendar boundaries may differ.

The December 30, 2026 export was captured that afternoon. Only December 1–29 were imported: **5,359,723 X impressions/views** and **60,578 X engagements**. December 30 was excluded as an incomplete day. The export contains 30 unique dates; its December 30 values can be replaced with a fresh export captured after that day ended.
