#!/usr/bin/env python3
"""
Setup Datadog Resources for LLM Reliability Observatory

This script creates:
- Dashboard
- Monitors
- SLOs
- Metrics metadata

Usage:
    python scripts/setup_datadog.py

Requires:
    DD_API_KEY and DD_APP_KEY environment variables
"""

import os
import json
import requests
from typing import Dict, Any, Optional

# Datadog API endpoints
DD_SITE = os.getenv("DD_SITE", "datadoghq.com")
BASE_URL = f"https://api.{DD_SITE}"

# API Keys
DD_API_KEY = os.getenv("DD_API_KEY")
DD_APP_KEY = os.getenv("DD_APP_KEY")

if not DD_API_KEY:
    print("❌ DD_API_KEY not set")
    exit(1)

HEADERS = {
    "DD-API-KEY": DD_API_KEY,
    "DD-APPLICATION-KEY": DD_APP_KEY or "",
    "Content-Type": "application/json"
}


def create_dashboard() -> Optional[str]:
    """Create the main LLM Observatory dashboard."""
    print("\n📊 Creating Dashboard...")
    
    # Read dashboard JSON
    dashboard_path = os.path.join(os.path.dirname(__file__), "..", "datadog", "dashboard.json")
    with open(dashboard_path, "r") as f:
        dashboard = json.load(f)
    
    response = requests.post(
        f"{BASE_URL}/api/v1/dashboard",
        headers=HEADERS,
        json=dashboard
    )
    
    if response.status_code == 200:
        data = response.json()
        dashboard_id = data.get("id")
        dashboard_url = data.get("url")
        print(f"✅ Dashboard created: {dashboard_url}")
        return dashboard_id
    else:
        print(f"⚠️ Dashboard creation failed: {response.status_code}")
        print(response.text)
        return None


def create_monitor(monitor_config: Dict[str, Any]) -> Optional[int]:
    """Create a single monitor."""
    payload = {
        "name": monitor_config["name"],
        "type": monitor_config["type"],
        "query": monitor_config["query"],
        "message": monitor_config["message"],
        "tags": monitor_config.get("tags", []),
        "priority": monitor_config.get("priority", 3),
        "options": monitor_config.get("options", {})
    }
    
    response = requests.post(
        f"{BASE_URL}/api/v1/monitor",
        headers=HEADERS,
        json=payload
    )
    
    if response.status_code == 200:
        data = response.json()
        return data.get("id")
    else:
        print(f"  ⚠️ Failed: {response.status_code} - {response.text[:100]}")
        return None


def create_monitors() -> list:
    """Create all monitors."""
    print("\n🔔 Creating Monitors...")
    
    monitors = [
        {
            "name": "[LLM Observatory] Calibration Critical - ECE Threshold Exceeded",
            "type": "metric alert",
            "query": "avg(last_15m):avg:llm.calibration.ece{service:llm-observatory} > 0.15",
            "message": """🚨 **LLM Calibration Critical**

Expected Calibration Error: {{value}}

**What This Means:**
Model confidence scores are unreliable. When the model says "90% confident", 
it's NOT actually right 90% of the time.

**Immediate Actions:**
1. Review recent responses in the dashboard
2. Check for prompt template changes
3. Consider enabling fallback responses

@ai-engineering-team""",
            "tags": ["service:llm-observatory", "severity:critical", "team:ai-engineering"],
            "priority": 1,
            "options": {
                "thresholds": {"critical": 0.15, "warning": 0.10},
                "notify_no_data": False,
                "renotify_interval": 60
            }
        },
        {
            "name": "[LLM Observatory] High-Confidence Hallucinations Detected",
            "type": "metric alert", 
            "query": "sum(last_5m):sum:llm.hallucination.high_confidence{service:llm-observatory}.as_count() > 10",
            "message": """⚠️ **High-Confidence Hallucination Cluster**

{{value}} high-confidence failures in the last 5 minutes.

**Why This Is Critical:**
Users TRUST high-confidence responses, but they're WRONG.

**Actions:**
1. Check logs with tag `high_confidence_failure`
2. Review the reliability diagram
3. Sample and manually verify responses

@ai-engineering-team""",
            "tags": ["service:llm-observatory", "severity:high", "team:ai-engineering"],
            "priority": 2,
            "options": {
                "thresholds": {"critical": 10, "warning": 5},
                "notify_no_data": False
            }
        },
        {
            "name": "[LLM Observatory] Latency SLO Breach",
            "type": "metric alert",
            "query": "avg(last_10m):avg:llm.latency.ms.95percentile{service:llm-observatory} > 5000",
            "message": """⏱️ **Latency SLO Breach**

P95 Latency: {{value}}ms (threshold: 5000ms)

**Actions:**
1. Check for upstream API issues
2. Review recent traffic spikes
3. Check model service health

@ai-engineering-team""",
            "tags": ["service:llm-observatory", "severity:warning"],
            "priority": 3,
            "options": {
                "thresholds": {"critical": 5000},
                "notify_no_data": False
            }
        },
        {
            "name": "[LLM Observatory] Security - Prompt Injection Attempts",
            "type": "metric alert",
            "query": "sum(last_10m):sum:llm.security.prompt_injection{service:llm-observatory}.as_count() > 5",
            "message": """🔐 **Prompt Injection Attempts Detected**

{{value}} attempts in the last 10 minutes.

**Risk:** Someone may be trying to manipulate the LLM.

**Actions:**
1. Review flagged prompts in logs
2. Check for specific user/IP patterns
3. Consider additional input validation

@security-team @ai-engineering-team""",
            "tags": ["service:llm-observatory", "severity:high"],
            "priority": 2,
            "options": {
                "thresholds": {"critical": 5}
            }
        },
        {
            "name": "[LLM Observatory] Error Rate Spike",
            "type": "metric alert",
            "query": "sum(last_5m):sum:llm.response.error{service:llm-observatory}.as_count() / sum:llm.response.total{service:llm-observatory}.as_count() * 100 > 5",
            "message": """❌ **Error Rate Spike**

Error Rate: {{value}}%

**Actions:**
1. Check API health
2. Review error logs
3. Check upstream dependencies

@ai-engineering-team""",
            "tags": ["service:llm-observatory", "severity:high"],
            "priority": 2,
            "options": {
                "thresholds": {"critical": 5}
            }
        }
    ]
    
    created_ids = []
    for monitor in monitors:
        print(f"  Creating: {monitor['name'][:50]}...")
        monitor_id = create_monitor(monitor)
        if monitor_id:
            print(f"  ✅ Created (ID: {monitor_id})")
            created_ids.append(monitor_id)
    
    return created_ids


def create_slo(slo_config: Dict[str, Any]) -> Optional[str]:
    """Create a single SLO."""
    response = requests.post(
        f"{BASE_URL}/api/v1/slo",
        headers=HEADERS,
        json=slo_config
    )
    
    if response.status_code in [200, 201]:
        data = response.json()
        return data.get("data", [{}])[0].get("id")
    else:
        print(f"  ⚠️ Failed: {response.status_code} - {response.text[:100]}")
        return None


def create_slos(monitor_ids: list) -> list:
    """Create SLOs."""
    print("\n🎯 Creating SLOs...")
    
    slos = [
        {
            "name": "LLM Calibration Health",
            "description": "ECE should stay below 0.10 for 99% of the time. When the model says '80% confident', it should be correct ~80% of the time.",
            "type": "metric",
            "query": {
                "numerator": "sum:llm.calibration.ece.below_threshold{service:llm-observatory,threshold:0.10}.as_count()",
                "denominator": "sum:llm.calibration.ece.count{service:llm-observatory}.as_count()"
            },
            "thresholds": [
                {"target": 99.0, "timeframe": "30d", "warning": 99.5}
            ],
            "tags": ["service:llm-observatory", "team:ai-engineering", "slo_type:calibration"]
        },
        {
            "name": "LLM Response Latency",
            "description": "99% of LLM responses complete within 5 seconds.",
            "type": "metric",
            "query": {
                "numerator": "sum:llm.latency.ms.below_threshold{service:llm-observatory,threshold:5000}.as_count()",
                "denominator": "sum:llm.latency.ms.count{service:llm-observatory}.as_count()"
            },
            "thresholds": [
                {"target": 99.0, "timeframe": "30d", "warning": 99.5}
            ],
            "tags": ["service:llm-observatory", "team:ai-engineering", "slo_type:latency"]
        }
    ]
    
    # Add monitor-based SLO for availability
    if monitor_ids:
        slos.append({
            "name": "LLM Observatory Availability",
            "description": "The LLM Observatory API should be available 99.9% of the time.",
            "type": "monitor",
            "monitor_ids": monitor_ids[:1],  # Use first monitor
            "thresholds": [
                {"target": 99.9, "timeframe": "30d", "warning": 99.95}
            ],
            "tags": ["service:llm-observatory", "team:ai-engineering", "slo_type:availability"]
        })
    
    created_ids = []
    for slo in slos:
        print(f"  Creating: {slo['name']}...")
        slo_id = create_slo(slo)
        if slo_id:
            print(f"  ✅ Created (ID: {slo_id})")
            created_ids.append(slo_id)
    
    return created_ids


def submit_custom_metrics():
    """Submit some initial custom metrics to ensure they appear in Datadog."""
    print("\n📈 Submitting sample metrics...")
    
    import time
    current_time = int(time.time())
    
    # Use v2 API format
    payload = {
        "series": [
            {
                "metric": "llm.calibration.ece",
                "type": 0,  # unspecified/gauge
                "points": [{"timestamp": current_time, "value": 0.08}],
                "tags": ["service:llm-observatory", "env:dev"]
            },
            {
                "metric": "llm.calibration.mce",
                "type": 0,
                "points": [{"timestamp": current_time, "value": 0.15}],
                "tags": ["service:llm-observatory", "env:dev"]
            },
            {
                "metric": "llm.calibration.brier",
                "type": 0,
                "points": [{"timestamp": current_time, "value": 0.12}],
                "tags": ["service:llm-observatory", "env:dev"]
            },
            {
                "metric": "llm.confidence.score",
                "type": 0,
                "points": [{"timestamp": current_time, "value": 0.85}],
                "tags": ["service:llm-observatory", "env:dev", "domain:products"]
            },
            {
                "metric": "llm.latency.ms",
                "type": 0,
                "points": [{"timestamp": current_time, "value": 1250.0}],
                "tags": ["service:llm-observatory", "env:dev"]
            },
            {
                "metric": "llm.response.total",
                "type": 0,
                "points": [{"timestamp": current_time, "value": 1}],
                "tags": ["service:llm-observatory", "env:dev"]
            }
        ]
    }
    
    response = requests.post(
        f"{BASE_URL}/api/v2/series",
        headers=HEADERS,
        json=payload
    )
    if response.status_code == 202:
        print("  ✅ Metrics submitted")
        print("     - llm.calibration.ece = 0.08")
        print("     - llm.calibration.mce = 0.15")
        print("     - llm.calibration.brier = 0.12")
        print("     - llm.confidence.score = 0.85")
        print("     - llm.latency.ms = 1250")
    else:
        print(f"  ⚠️ Failed: {response.status_code}")


def main():
    print("=" * 60)
    print("🔬 LLM Reliability Observatory - Datadog Setup")
    print("=" * 60)
    print(f"Site: {DD_SITE}")
    print(f"API Key: {DD_API_KEY[:8]}...")
    
    if not DD_APP_KEY:
        print("\n⚠️ DD_APP_KEY not set. Some features may not work.")
        print("Get your App Key from: https://app.datadoghq.com/organization-settings/application-keys")
    
    # Create resources
    dashboard_id = create_dashboard()
    monitor_ids = create_monitors()
    slo_ids = create_slos(monitor_ids)
    submit_custom_metrics()
    
    # Summary
    print("\n" + "=" * 60)
    print("✅ SETUP COMPLETE")
    print("=" * 60)
    print(f"\n📊 Dashboard: https://app.{DD_SITE}/dashboard/{dashboard_id}")
    print(f"🔔 Monitors created: {len(monitor_ids)}")
    print(f"🎯 SLOs created: {len(slo_ids)}")
    print(f"\n🔗 Useful Links:")
    print(f"   Dashboard: https://app.{DD_SITE}/dashboard/lists")
    print(f"   Monitors: https://app.{DD_SITE}/monitors/manage")
    print(f"   SLOs: https://app.{DD_SITE}/slo/manage")
    print(f"   Metrics: https://app.{DD_SITE}/metric/explorer")


if __name__ == "__main__":
    main()

