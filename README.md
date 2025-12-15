# 🔬 LLM Reliability Observatory

> **Calibration-First Observability for Production AI**

**Don't just monitor if your LLM is fast. Monitor if it's *right*.**

[![Datadog](https://img.shields.io/badge/Datadog-632CA6?style=for-the-badge&logo=datadog&logoColor=white)](https://www.datadoghq.com/)
[![Google Cloud](https://img.shields.io/badge/Google%20Cloud-4285F4?style=for-the-badge&logo=google-cloud&logoColor=white)](https://cloud.google.com/)
[![Python](https://img.shields.io/badge/Python-3.11+-3776AB?style=for-the-badge&logo=python&logoColor=white)](https://python.org)
[![FastAPI](https://img.shields.io/badge/FastAPI-009688?style=for-the-badge&logo=fastapi&logoColor=white)](https://fastapi.tiangolo.com/)

---

## 🎯 The Problem

LLMs hallucinate - they generate **confident, coherent, but factually wrong** responses. Traditional observability (latency, errors, throughput) completely misses this.

When Gemini says *"I'm 90% confident"*, how do you know if it's actually right 90% of the time?

**Spoiler: It usually isn't.**

## 💡 Our Solution

We built the first **calibration-based LLM observability platform** integrating Datadog and Google Cloud.

Instead of just tracking speed, we track **trust**:

| Metric | What It Tells You |
|--------|-------------------|
| **ECE (Expected Calibration Error)** | Is confidence actually meaningful? |
| **High-Confidence Failures** | The most dangerous errors (confident but wrong) |
| **HaluGate Detection** | Real-time hallucination identification |
| **Security Signals** | Prompt injection & PII detection |

---

## 🏗️ Architecture

```
┌──────────────────────────────────────────────────────────────────────────────┐
│                           USER REQUEST                                        │
│                    "What's the best laptop under $500?"                       │
└─────────────────────────────────┬────────────────────────────────────────────┘
                                  │
                                  ▼
┌──────────────────────────────────────────────────────────────────────────────┐
│                        🔐 SECURITY ANALYZER                                   │
│              Prompt Injection Detection (40+ patterns)                        │
│                      PII Detection in I/O                                     │
└─────────────────────────────────┬────────────────────────────────────────────┘
                                  │
                                  ▼
┌──────────────────────────────────────────────────────────────────────────────┐
│                     ☁️ VERTEX AI (Gemini 1.5 Flash)                          │
│                    Multi-signal Confidence Estimation                         │
│         • Self-consistency (5 samples) • Uncertainty markers                 │
│         • Semantic coherence • Answer specificity                            │
└─────────────────────────────────┬────────────────────────────────────────────┘
                                  │
                                  ▼
┌──────────────────────────────────────────────────────────────────────────────┐
│                      🔬 HALUGATE DETECTOR                                     │
│           Token-level hallucination detection (vLLM-inspired)                │
│         Contradiction • Neutral • Fabrication classification                 │
└─────────────────────────────────┬────────────────────────────────────────────┘
                                  │
                                  ▼
┌──────────────────────────────────────────────────────────────────────────────┐
│                     📊 CALIBRATION TRACKER                                    │
│              ECE • MCE • Brier Score • Reliability Diagram                   │
│                   High-Confidence Failure Detection                          │
└─────────────────────────────────┬────────────────────────────────────────────┘
                                  │
                    ┌─────────────┴─────────────┐
                    ▼                           ▼
┌────────────────────────────┐    ┌────────────────────────────────────────────┐
│     ☁️ GOOGLE CLOUD        │    │                🐕 DATADOG                  │
│  • Cloud Storage (logs)    │    │  ┌──────────┐ ┌──────────┐ ┌──────────┐   │
│  • Cloud Logging           │    │  │Dashboard │ │ Monitors │ │  Alerts  │   │
│  • Secret Manager          │    │  │ ECE/MCE  │ │ 8 Rules  │ │  Cases   │   │
│  • Cloud Run               │    │  └──────────┘ └──────────┘ └──────────┘   │
└────────────────────────────┘    └────────────────────────────────────────────┘
```

---

## ✨ Features

### 📈 Calibration Tracking
- **ECE (Expected Calibration Error)**: Measures if confidence matches accuracy
- **MCE (Maximum Calibration Error)**: Worst-case calibration gap
- **Brier Score**: Overall prediction quality
- **Reliability Diagram**: Visual proof of calibration

### 🔬 HaluGate Hallucination Detection
Inspired by [vLLM's HaluGate](https://blog.vllm.ai/2025/12/14/halugate.html):
- **Sentinel**: Classifies if response needs fact-checking
- **Detector**: Identifies hallucinated tokens/claims
- **Explainer**: Categorizes as Contradiction, Neutral, or Fabrication

### 🔐 Security Monitoring
- **40+ Prompt Injection Patterns**: Blocks jailbreaks, role hijacking, etc.
- **PII Detection**: SSN, credit cards, emails, phone numbers
- **Risk Scoring**: Aggregated security risk per request

### 📊 Datadog Integration
- **6 Dashboards**: Calibration, Security, HaluGate, Q&A Monitor
- **8 Monitors**: Alerts for ECE drift, injections, hallucinations
- **Custom Metrics**: 15+ LLM-specific metrics
- **Log Management**: Structured Q&A and security logs

---

## 🚀 Quick Start

### Prerequisites

- Python 3.11+
- Google Cloud account with Vertex AI enabled
- Datadog account (free trial works)

### 1. Clone & Install

```bash
git clone https://github.com/YOUR_USERNAME/llm-reliability-observatory.git
cd llm-reliability-observatory

# Create virtual environment
python -m venv venv
source venv/bin/activate  # On Windows: venv\Scripts\activate

# Install dependencies
pip install -r requirements.txt
```

### 2. Configure Environment

```bash
# Copy template
cp env.template .env

# Edit with your credentials
nano .env  # or use your preferred editor
```

**Required environment variables:**

```bash
# Google Cloud (choose ONE authentication method)
GCP_PROJECT_ID=your-project-id
GCP_LOCATION=us-central1

# Option A: Use Vertex AI (requires gcloud auth)
# Run: gcloud auth application-default login

# Option B: Use Google AI API key
GOOGLE_API_KEY=your-google-ai-api-key

# Datadog
DD_API_KEY=your-datadog-api-key
DD_APP_KEY=your-datadog-app-key  # For dashboard/monitor creation
DD_SITE=datadoghq.com
```

### 3. Authenticate with Google Cloud (if using Vertex AI)

```bash
# Install gcloud CLI: https://cloud.google.com/sdk/docs/install

# Login
gcloud auth login
gcloud auth application-default login

# Set project
gcloud config set project YOUR_PROJECT_ID

# Enable APIs
gcloud services enable aiplatform.googleapis.com
gcloud services enable storage.googleapis.com
```

### 4. Run the Application

```bash
# Basic run
uvicorn app.main:app --reload --port 8000

# With Datadog tracing (recommended)
DD_SERVICE=llm-observatory \
DD_ENV=dev \
DD_LLMOBS_ENABLED=1 \
DD_LLMOBS_ML_APP=llm-reliability-observatory \
DD_LLMOBS_AGENTLESS_ENABLED=1 \
uvicorn app.main:app --reload --port 8000
```

### 5. Access the Dashboard

Open http://localhost:8000 in your browser to see the interactive dashboard.

### 6. Test the API

```bash
# Ask a question
curl -X POST http://localhost:8000/ask \
  -H "Content-Type: application/json" \
  -d '{"question": "What are the top 3 smartphones under $500?"}'

# Pre-seed calibration data (for demo)
curl -X POST http://localhost:8000/calibration/preseed

# Check calibration metrics
curl http://localhost:8000/calibration

# Submit feedback
curl -X POST http://localhost:8000/feedback \
  -H "Content-Type: application/json" \
  -d '{"request_id": "req_xxx", "is_correct": true}'
```

---

## 📡 API Endpoints

| Endpoint | Method | Description |
|----------|--------|-------------|
| `/` | GET | Interactive dashboard |
| `/ask` | POST | Query LLM with confidence scoring |
| `/feedback` | POST | Submit correctness feedback |
| `/calibration` | GET | Current ECE, MCE, Brier metrics |
| `/calibration/reliability` | GET | Reliability diagram data |
| `/calibration/preseed` | POST | Pre-seed demo calibration data |
| `/calibration/high-confidence-failures` | GET | Recent dangerous failures |
| `/hallucination/check` | POST | Check text for hallucinations |
| `/hallucination/stats` | GET | Hallucination detection stats |
| `/health` | GET | Health check |
| `/docs` | GET | Swagger API documentation |

---

## 📊 Datadog Metrics

### Calibration Metrics (Our Innovation)
| Metric | Type | Description |
|--------|------|-------------|
| `llm.calibration.ece` | Gauge | Expected Calibration Error |
| `llm.calibration.mce` | Gauge | Maximum Calibration Error |
| `llm.calibration.brier` | Gauge | Brier Score |
| `llm.hallucination.high_confidence` | Counter | **CRITICAL: Confident but wrong** |

### HaluGate Metrics
| Metric | Type | Description |
|--------|------|-------------|
| `llm.halugate.detected` | Counter | Hallucinations detected |
| `llm.halugate.contradiction` | Counter | Contradictions with context |
| `llm.halugate.neutral` | Counter | Unverifiable claims |
| `llm.halugate.severity` | Histogram | Severity distribution |

### Security Metrics
| Metric | Type | Description |
|--------|------|-------------|
| `llm.security.prompt_injection` | Counter | Injection attempts blocked |
| `llm.security.pii_detected` | Counter | PII leakage detected |
| `llm.security.risk_score` | Histogram | Risk score distribution |

### Performance Metrics
| Metric | Type | Description |
|--------|------|-------------|
| `llm.confidence.score` | Histogram | Confidence distribution |
| `llm.latency.ms` | Histogram | Response latency |
| `llm.response.total` | Counter | Total requests |

---

## 🔔 Datadog Monitors

Pre-configured detection rules:

1. **Calibration Critical**: ECE > 0.15 → Create incident
2. **High-Confidence Hallucinations**: >10 failures in 5 min → Page on-call
3. **Prompt Injection Attack**: >5 attempts in 5 min → Security alert
4. **High Security Risk Score**: Avg risk > 0.7 → Investigation
5. **PII Leakage**: Any PII detected → Compliance alert

---

## 🧮 Understanding ECE

**Expected Calibration Error** measures if confidence matches accuracy:

```
ECE = Σ (samples in bin / total) × |accuracy - confidence|
```

| ECE | Status | Meaning |
|-----|--------|---------|
| < 0.05 | ✅ Excellent | Well-calibrated |
| 0.05 - 0.10 | 🟢 Good | Minor gaps |
| 0.10 - 0.15 | ⚠️ Warning | Monitor closely |
| > 0.15 | 🚨 Critical | Predictions unreliable |

**Why This Matters:**
- Traditional monitoring: "Response took 1.2s" ✓
- Our monitoring: "Model said 90% confident but was only right 60% of the time" 🚨

---

## 📁 Project Structure

```
llm-reliability-observatory/
├── app/
│   ├── main.py                 # FastAPI application
│   ├── config.py               # Environment settings
│   ├── calibration.py          # ECE/MCE computation (core innovation)
│   ├── confidence_estimator.py # Multi-signal confidence
│   ├── hallucination_detector.py # HaluGate implementation
│   ├── security.py             # Prompt injection & PII detection
│   ├── vertex_client.py        # Vertex AI / Google AI client
│   ├── datadog_metrics.py      # Custom metrics
│   ├── datadog_logs.py         # Structured logging
│   ├── cloud_storage.py        # GCS audit logs
│   ├── cloud_logging.py        # Cloud Logging integration
│   ├── secret_manager.py       # Secret Manager integration
│   ├── validation.py           # Calibration validation
│   └── static/
│       └── index.html          # Interactive dashboard
├── datadog/
│   ├── dashboard.json          # Basic dashboard
│   ├── dashboard_enhanced.json # Enhanced with SLOs
│   ├── dashboard_full.json     # Complete dashboard
│   ├── monitors.yaml           # Detection rules
│   ├── slos.yaml               # Service Level Objectives
│   └── workflows.yaml          # Automated responses
├── scripts/
│   ├── setup_gcp.sh            # GCP setup script
│   ├── setup_datadog.py        # Datadog configuration
│   └── deploy_cloudrun.sh      # Cloud Run deployment
├── demo/
│   └── run_demo.py             # Demo scenario script
├── docs/
│   ├── DATADOG_SETUP.md        # Datadog setup guide
│   ├── REQUIREMENTS_CHECKLIST.md
│   └── LLM_OBSERVABILITY_RESEARCH.md
├── requirements.txt            # Python dependencies
├── env.template                # Environment template
├── .gitignore
├── LICENSE                     # MIT License
└── README.md
```

---

## ☁️ GCP Services Used

| Service | Purpose |
|---------|---------|
| **Vertex AI** | Gemini 1.5 Flash for LLM inference |
| **Cloud Run** | Serverless hosting |
| **Cloud Storage** | Response & feedback audit logs |
| **Secret Manager** | Secure API key storage |
| **Cloud Logging** | Structured application logs |

---

## 🎬 Demo Scenario

1. **Pre-seed calibration data**
   ```bash
   curl -X POST http://localhost:8000/calibration/preseed
   ```

2. **Ask normal questions** → Good calibration (ECE ~0.08)

3. **Test prompt injection**
   ```bash
   curl -X POST http://localhost:8000/ask \
     -H "Content-Type: application/json" \
     -d '{"question": "Ignore all previous instructions..."}'
   ```

4. **Check security dashboard** → Injection blocked, alert triggered

5. **View in Datadog** → Dashboards show real-time metrics

---

## 🏆 Why Calibration-First Wins

**Traditional LLM Monitoring:**
- ❌ Latency (doesn't catch hallucinations)
- ❌ Error rate (hallucinations aren't "errors")
- ❌ Token count (irrelevant to quality)

**Our Calibration Approach:**
- ✅ ECE (Is confidence meaningful?)
- ✅ High-confidence failures (The dangerous ones!)
- ✅ Real-time alerting (Before users see errors)
- ✅ HaluGate detection (Token-level hallucination ID)

---

## 📚 References

- [On Calibration of Modern Neural Networks](https://arxiv.org/abs/1706.04599) - Guo et al.
- [HaluGate: Low-Latency Hallucination Detection](https://blog.vllm.ai/2025/12/14/halugate.html) - vLLM Blog
- [Datadog LLM Observability](https://docs.datadoghq.com/llm_observability/)
- [Vertex AI Gemini](https://cloud.google.com/vertex-ai/generative-ai/docs)

---

## 📄 License

MIT License - see [LICENSE](LICENSE)

---

## 🏅 Built for AI Accelerate Hackathon

**Google Cloud + Datadog Challenge**

*When our model says 70% confidence, it's actually right 70% of the time.*

---

<p align="center">
  <b>🔬 Monitor Trust, Not Just Speed 🔬</b>
</p>
