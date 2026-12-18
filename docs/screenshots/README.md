# APIGuard UI Screenshots

This directory contains screenshots of the APIGuard React dashboard captured against an isolated local environment using synthetic API traffic.

## Screenshot Index

### 1. Overview Dashboard (`dashboard.png`)
![Overview Dashboard](dashboard.png)
- Displays user-scoped summary metrics (**Total API Logs**, **Total Anomalies**, **Anomaly Rate**, and **ML Model** training/loaded state).
- Visualizes **Anomalies by Hour (UTC)**, **Flag Distribution**, and **Top Flagged Endpoints**.

### 2. API Performance Analytics (`analytics.png`)
![API Performance Analytics](analytics.png)
- Shows time-range filtering (`1 Hour`, `24 Hours`, `7 Days`, `30 Days`), total requests, error rate, and **Avg / P95 / P99** latency metrics.
- Includes **Request & Anomaly Trend**, **Average Latency Trend (ms)**, **HTTP Status Distribution**, **Slowest Endpoints (by P95)**, and **Frequently Failing Endpoints**.

### 3. Detected Anomalies & Explainable Insights (`anomalies.png`)
![Detected Anomalies](anomalies.png)
- Lists detected anomalies ordered by anomaly score descending with HTTP method, endpoint, status code, and rule flags.
- Shows the **Anomaly Details** side drawer with anomaly ID, score, model version, detection flags, **Explainable Insights** feature contributions, request context, and one-click test case generation.

### 4. Real-Time Notification Center (`notifications.png`)
![Notification Center](notifications.png)
- Demonstrates the header notification bell with unread badge count and the **Notifications** / **Preferences** dropdown populated via real-time SSE events.
- Supports per-notification category labels, anomaly summaries, and **Mark all read**.

### 5. API Key Management & External Ingestion (`api-keys.png`)
![API Key Management](api-keys.png)
- Shows scoped `X-API-Key` generation, one-time key display with copy action, active key table with prefix/timestamps, and **Rotate** / **Revoke** controls.
- Provides ready-to-use **Python (`requests`)** and **JavaScript (`fetch`)** ingestion examples for `POST /api/v1/ingest/logs`.
