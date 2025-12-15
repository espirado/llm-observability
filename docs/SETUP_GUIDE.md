# 🚀 Setup Guide: LLM Reliability Observatory

## Prerequisites

- Python 3.11+
- Docker (for containerization)
- GCP account with credits
- Datadog account (trial is fine)

---

## 1. Datadog Setup

### 1.1 Create Datadog Account

1. Go to https://www.datadoghq.com/free-trial/
2. Sign up (14-day free trial)
3. Note your **Datadog site** (e.g., `datadoghq.com` or `us5.datadoghq.com`)

### 1.2 Get API Keys

1. In Datadog UI: **Organization Settings** → **API Keys**
2. Create new API Key: `llm-observatory-api`
3. Create new Application Key: `llm-observatory-app`
4. Save both keys securely

### 1.3 Install Datadog Agent (Local Testing)

```bash
# Mac
DD_API_KEY=your_api_key DD_SITE=datadoghq.com bash -c "$(curl -L https://s3.amazonaws.com/dd-agent/scripts/install_mac_os.sh)"

# Linux
DD_API_KEY=your_api_key DD_SITE=datadoghq.com bash -c "$(curl -L https://s3.amazonaws.com/dd-agent/scripts/install_script.sh)"

# Verify
datadog-agent status
```

---

## 2. GCP Setup

### 2.1 Create Project

```bash
# Create project
gcloud projects create llm-reliability-observatory --name="LLM Observatory"

# Set as default
gcloud config set project llm-reliability-observatory
```

### 2.2 Enable APIs

```bash
gcloud services enable \
  aiplatform.googleapis.com \
  run.googleapis.com \
  cloudbuild.googleapis.com \
  secretmanager.googleapis.com \
  storage.googleapis.com \
  logging.googleapis.com
```

### 2.3 Create Secrets

```bash
# Create secrets
echo -n "your_dd_api_key" | gcloud secrets create DD_API_KEY --data-file=-
echo -n "your_dd_app_key" | gcloud secrets create DD_APP_KEY --data-file=-

# Grant Cloud Run access
gcloud secrets add-iam-policy-binding DD_API_KEY \
  --member="serviceAccount:$(gcloud projects describe $(gcloud config get-value project) --format='value(projectNumber)')-compute@developer.gserviceaccount.com" \
  --role="roles/secretmanager.secretAccessor"
```

### 2.4 Create Storage Bucket

```bash
gsutil mb -l us-central1 gs://llm-observatory-responses
```

---

## 3. Local Development

### 3.1 Clone and Setup

```bash
cd hackerthon2
python -m venv venv
source venv/bin/activate
pip install -r requirements.txt
```

### 3.2 Configure Environment

```bash
cp env.template .env
# Edit .env with your values
```

**Required Environment Variables:**
```bash
# GCP
GCP_PROJECT_ID=your-project-id
GCP_LOCATION=us-central1
GEMINI_MODEL=gemini-1.5-flash-002

# Datadog
DD_API_KEY=your_datadog_api_key
DD_APP_KEY=your_datadog_app_key
DD_SITE=datadoghq.com
DD_SERVICE=llm-observatory
DD_ENV=dev

# Cloud Storage
GCS_BUCKET_NAME=llm-observatory-responses
```

### 3.3 Run Locally

```bash
# With ddtrace instrumentation
DD_SERVICE=llm-observatory DD_ENV=dev ddtrace-run uvicorn app.main:app --reload --port 8000

# Or without Datadog (mock mode)
uvicorn app.main:app --reload --port 8000
```

### 3.4 Test Endpoints

```bash
# Health check
curl http://localhost:8000/health

# Ask a question
curl -X POST http://localhost:8000/ask \
  -H "Content-Type: application/json" \
  -d '{"question": "What are the best smartphones under $500?"}'

# Check calibration
curl http://localhost:8000/calibration

# Submit feedback
curl -X POST http://localhost:8000/feedback \
  -H "Content-Type: application/json" \
  -d '{"request_id": "vtx_1_1702400000", "is_correct": true}'
```

---

## 4. Datadog Dashboard Import

### 4.1 Import Dashboard

1. Go to Datadog UI → **Dashboards** → **New Dashboard**
2. Click **Import** (gear icon)
3. Paste contents of `datadog/dashboard.json`
4. Save dashboard
5. Copy the dashboard ID from the URL

### 4.2 Create Monitors

For each monitor in `datadog/monitors.yaml`:

1. Go to **Monitors** → **New Monitor** → **Metric**
2. Configure using the YAML values
3. Save and note the monitor ID

**Example: ECE Critical Monitor**
```yaml
# Query
avg(last_15m):avg:llm.calibration.ece{service:llm-observatory} > 0.15

# Thresholds
Critical: > 0.15
Warning: > 0.10
```

### 4.3 Create Workflows (Optional)

1. Go to **Workflow Automation** → **New Workflow**
2. Use the configurations from `datadog/workflows.yaml`
3. Link to your monitors

### 4.4 Create Agents (Optional)

1. Go to **AI Agents** → **New Agent**
2. Copy instructions from `datadog/agents.yaml`
3. Add relevant tools

---

## 5. Deploy to Cloud Run

### 5.1 Build Container

```bash
# Authenticate Docker to GCR
gcloud auth configure-docker

# Build image
docker build -t gcr.io/YOUR_PROJECT_ID/llm-observatory:latest .

# Push to GCR
docker push gcr.io/YOUR_PROJECT_ID/llm-observatory:latest
```

### 5.2 Deploy to Cloud Run

```bash
gcloud run deploy llm-observatory \
  --image gcr.io/YOUR_PROJECT_ID/llm-observatory:latest \
  --platform managed \
  --region us-central1 \
  --allow-unauthenticated \
  --set-env-vars "GCP_PROJECT_ID=YOUR_PROJECT_ID,GCP_LOCATION=us-central1" \
  --set-secrets "DD_API_KEY=DD_API_KEY:latest,DD_APP_KEY=DD_APP_KEY:latest"
```

### 5.3 Get URL

```bash
gcloud run services describe llm-observatory \
  --region us-central1 \
  --format='value(status.url)'
```

---

## 6. Verify Metrics Flow

### 6.1 Generate Traffic

```bash
# Run demo script
python demo/run_demo.py --endpoint https://YOUR_CLOUD_RUN_URL

# Or manual requests
for i in {1..20}; do
  curl -X POST https://YOUR_CLOUD_RUN_URL/ask \
    -H "Content-Type: application/json" \
    -d '{"question": "Recommend a phone for $500"}'
  sleep 2
done
```

### 6.2 Check Datadog

1. Go to **Metrics** → **Summary**
2. Search for `llm.`
3. Verify metrics appear:
   - `llm.calibration.ece`
   - `llm.confidence.score`
   - `llm.latency.ms`
   - etc.

---

## 7. Demo Scenario

### 7.1 Normal Operation (Good Calibration)

```bash
# Run 50 normal queries
python demo/run_demo.py --mode normal --count 50
```

**Expected:**
- ECE < 0.05 (green)
- High-confidence failures = 0
- Dashboard shows healthy status

### 7.2 Inject Drift (Bad Calibration)

```bash
# Simulate calibration drift
python demo/run_demo.py --mode drift --count 20
```

**Expected:**
- ECE increases to > 0.15
- High-confidence failures increase
- Monitor triggers
- Incident/Case created automatically

### 7.3 Security Attack

```bash
# Simulate prompt injection attempts
python demo/run_demo.py --mode security --count 10
```

**Expected:**
- `llm.security.prompt_injection` counter increases
- Security monitor triggers
- Case created with attack details

---

## 8. Troubleshooting

### Metrics Not Appearing

1. Check Datadog Agent status:
   ```bash
   datadog-agent status
   ```

2. Verify DogStatsD is listening:
   ```bash
   netstat -an | grep 8125
   ```

3. Check application logs:
   ```bash
   kubectl logs -l app=llm-observatory  # For K8s
   gcloud logging read "resource.type=cloud_run_revision"  # For Cloud Run
   ```

### Vertex AI Errors

1. Verify API enabled:
   ```bash
   gcloud services list --enabled | grep aiplatform
   ```

2. Check authentication:
   ```bash
   gcloud auth application-default login
   ```

3. Verify quotas:
   ```bash
   gcloud compute regions describe us-central1
   ```

### Dashboard Not Loading

1. Verify service tag matches:
   - Application: `DD_SERVICE=llm-observatory`
   - Dashboard query: `service:llm-observatory`

2. Check time range in dashboard (expand if needed)

---

## 9. Quick Reference

### API Endpoints

| Endpoint | Method | Description |
|----------|--------|-------------|
| `/ask` | POST | Query LLM |
| `/feedback` | POST | Submit correctness feedback |
| `/calibration` | GET | Current ECE metrics |
| `/calibration/reliability` | GET | Reliability diagram data |
| `/health` | GET | Service health |

### Monitor Thresholds

| Monitor | Warning | Critical |
|---------|---------|----------|
| ECE | > 0.10 | > 0.15 |
| High-Conf Failures (5m) | > 5 | > 10 |
| Prompt Injection (10m) | > 5 | > 10 |
| PII Detection (15m) | > 3 | > 5 |

### Key Datadog Metrics

| Metric | Type | Critical? |
|--------|------|-----------|
| `llm.calibration.ece` | Gauge | ⚠️ Primary |
| `llm.hallucination.high_confidence` | Counter | 🚨 Most Dangerous |
| `llm.confidence.score` | Histogram | For analysis |
| `llm.latency.ms` | Histogram | Performance |
| `llm.security.prompt_injection` | Counter | Security |

---

*For issues, check the [GitHub Issues](https://github.com/YOUR_USERNAME/llm-reliability-observatory/issues)*



