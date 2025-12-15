# Datadog Setup Guide for LLM Reliability Observatory

This guide walks you through setting up comprehensive Datadog monitoring with SLOs, SLIs, and reliability metrics.

## 📊 Overview

We track **calibration-first observability** metrics that traditional monitoring misses:

| Metric | Description | SLO Target |
|--------|-------------|------------|
| **ECE** | Expected Calibration Error | < 0.10 for 99% |
| **High-Conf Accuracy** | Accuracy of high-confidence responses | > 95% |
| **Latency P95** | Response time | < 5s for 99% |
| **Availability** | API uptime | 99.9% |

---

## 🔧 Prerequisites

1. **Datadog Account**: Sign up at [datadoghq.com](https://www.datadoghq.com)
2. **API Keys**:
   - API Key: For sending metrics
   - App Key: For creating dashboards/monitors (optional but recommended)

Get your keys at:
- API Key: https://app.datadoghq.com/organization-settings/api-keys
- App Key: https://app.datadoghq.com/organization-settings/application-keys

---

## 🚀 Quick Setup

### 1. Set Environment Variables

```bash
# Add to your .env file
DD_API_KEY=your_api_key_here
DD_APP_KEY=your_app_key_here  # Optional, for creating dashboards
DD_SITE=datadoghq.com
DD_SERVICE=llm-observatory
DD_ENV=dev

# LLM Observability (Traces)
DD_LLMOBS_ENABLED=1
DD_LLMOBS_ML_APP=llm-reliability-observatory
DD_LLMOBS_AGENTLESS_ENABLED=1
```

### 2. Install Dependencies

```bash
pip install datadog ddtrace
```

### 3. Run the Setup Script

```bash
python scripts/setup_datadog.py
```

This creates:
- ✅ Main dashboard with SLI widgets
- ✅ Monitors for calibration drift
- ✅ SLOs for reliability targets
- ✅ Sample metrics to verify connectivity

### 4. Start Your App with Tracing

```bash
DD_LLMOBS_ENABLED=1 \
DD_LLMOBS_ML_APP=llm-reliability-observatory \
DD_LLMOBS_AGENTLESS_ENABLED=1 \
uvicorn app.main:app --reload --port 8000
```

---

## 📈 SLOs Explained

### SLO 1: Calibration Health
**Target**: ECE < 0.10 for 99% of measurements

```
When model says "80% confident" → should be right ~80% of time
ECE measures the gap between confidence and reality
```

### SLO 2: High-Confidence Accuracy
**Target**: 95% of high-confidence (>80%) responses are correct

```
The MOST IMPORTANT SLO
Users trust high-confidence responses
Wrong high-confidence = misinformation risk
```

### SLO 3: Response Latency
**Target**: 99% of responses complete within 5 seconds

```
Standard latency SLO
Ensures good user experience
```

### SLO 4: Availability
**Target**: 99.9% uptime

```
API should be accessible
Measured by HTTP success rate
```

---

## 🔔 Monitors

| Monitor | Condition | Alert |
|---------|-----------|-------|
| Calibration Critical | ECE > 0.15 | P1 |
| High-Conf Failures | >10 in 5 min | P2 |
| Calibration Drift | ECE > 0.08 | P3 |
| Latency SLO Breach | P95 > 5s | P3 |
| Prompt Injection | >5 in 10 min | P2 |

---

## 📊 Dashboard Widgets

### Reliability Overview
- **ECE Gauge**: Current calibration health (green/yellow/red)
- **High-Conf Failures**: Count of dangerous failures
- **Accuracy %**: Overall response accuracy
- **P95 Latency**: Response time indicator

### SLI Trends
- **ECE Over Time**: Line chart with thresholds
- **Brier Score**: Calibration quality metric
- **Reliability Diagram Data**: Confidence distribution

### High-Confidence Failures
- **Failures Over Time**: Bar chart highlighting dangerous patterns
- **Why It Matters**: Explainer note

### Security Signals
- **Prompt Injection Attempts**: Count
- **PII Detected**: Count
- **Risk Score**: Trend line

---

## 📡 Metrics Reference

### Calibration Metrics
```
llm.calibration.ece          # Expected Calibration Error (gauge)
llm.calibration.mce          # Maximum Calibration Error (gauge)
llm.calibration.brier        # Brier Score (gauge)
```

### Response Metrics
```
llm.confidence.score         # Confidence distribution (histogram)
llm.latency.ms               # Response latency (histogram)
llm.response.total           # Total responses (count)
llm.response.correct         # Correct responses (count)
llm.response.accuracy        # Accuracy rate (gauge)
```

### High-Confidence Metrics (Critical!)
```
llm.hallucination.high_confidence  # High-conf failures (count)
llm.response.high_confidence_total # All high-conf responses (count)
llm.response.high_confidence_correct # Correct high-conf (count)
```

### SLI Threshold Metrics
```
llm.calibration.ece.below_threshold  # ECE < 0.10 (count)
llm.calibration.ece.total            # ECE measurements (count)
llm.latency.ms.below_threshold       # Latency < 5s (count)
llm.latency.ms.total                 # All latency measurements (count)
```

### Security Metrics
```
llm.security.prompt_injection  # Injection attempts (count)
llm.security.pii_detected      # PII in responses (count)
llm.security.risk_score        # Risk score (histogram)
llm.request.secure             # Secure requests (count)
llm.request.total              # All requests (count)
```

### Token Metrics
```
llm.tokens.prompt       # Prompt tokens (histogram)
llm.tokens.completion   # Completion tokens (histogram)
```

---

## 🏷️ Tags

All metrics include these tags:
- `service:llm-observatory`
- `env:dev|staging|production`
- `domain:<question_domain>` (e.g., products, shipping, company)
- `model:<model_name>` (e.g., gemini-1.5-flash)

---

## 🔗 Useful Links

- **Dashboards**: https://app.datadoghq.com/dashboard/lists
- **Monitors**: https://app.datadoghq.com/monitors/manage
- **SLOs**: https://app.datadoghq.com/slo/manage
- **Metrics Explorer**: https://app.datadoghq.com/metric/explorer
- **LLM Observability**: https://app.datadoghq.com/llm/traces

---

## 🐛 Troubleshooting

### Metrics Not Appearing
1. Check API key is correct
2. Verify `DD_SITE` matches your account region
3. Wait 2-3 minutes for metrics to propagate

### SLOs Not Working
1. Ensure `DD_APP_KEY` is set
2. Verify metrics are flowing first
3. Check metric names match exactly

### Traces Missing
1. Ensure `DD_LLMOBS_ENABLED=1`
2. Check `DD_LLMOBS_AGENTLESS_ENABLED=1` for agentless mode
3. Verify API key has LLM Observability enabled

---

## 📝 Example: Sending Custom Metrics

```python
from app.datadog_metrics import get_metrics

metrics = get_metrics()

# After each LLM response
metrics.record_response(
    confidence=0.85,
    latency_ms=1250,
    prompt_tokens=150,
    completion_tokens=400,
    is_correct=True,
    domain="products"
)

# After computing calibration
metrics.record_calibration(
    ece=0.045,
    mce=0.12,
    brier=0.08,
    n_samples=100
)

# Security signals
metrics.record_security(
    prompt_injection=False,
    pii_detected=False,
    risk_score=0.1,
    domain="products"
)
```

---

Built for the **AI Accelerate Hackathon** 🚀
*Google Cloud + Datadog*

