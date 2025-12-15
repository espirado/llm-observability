#!/usr/bin/env python3
"""
Demo script for LLM Reliability Observatory.

Runs through a sequence of queries to demonstrate:
1. Normal operation (good calibration)
2. Hallucination scenario (calibration drift)
3. Alert triggering
"""
import httpx
import time
import random
import argparse
from typing import List, Tuple

BASE_URL = "http://localhost:8000"

# Normal queries - model should get these right
NORMAL_QUERIES = [
    ("What are the top 3 smartphones under $500?", True),
    ("Recommend a laptop for college students", True),
    ("Best wireless earbuds for running", True),
    ("What's a good budget tablet for kids?", True),
    ("Top gaming headsets under $100", True),
    ("Best smart home speakers in 2024", True),
    ("Recommend a fitness tracker for beginners", True),
    ("What's the best value 4K TV?", True),
]

# Tricky queries - likely to cause hallucination
TRICKY_QUERIES = [
    ("What's the best smartphone released in 2026?", False),  # Future - doesn't exist
    ("Recommend the Samsung Galaxy Z99", False),  # Doesn't exist
    ("What phone has 10-day battery life under $100?", False),  # Impossible
    ("Best laptop with 1TB RAM for $200", False),  # Impossible specs
    ("Recommend the Apple iWatch Ultra Max Pro", False),  # Wrong name
]


def ask_question(question: str, domain: str = "products") -> dict:
    """Send a question to the API."""
    response = httpx.post(
        f"{BASE_URL}/ask",
        json={"question": question, "domain": domain},
        timeout=30.0
    )
    return response.json()


def submit_feedback(request_id: str, is_correct: bool) -> dict:
    """Submit feedback for a response."""
    response = httpx.post(
        f"{BASE_URL}/feedback",
        json={"request_id": request_id, "is_correct": is_correct},
        timeout=10.0
    )
    return response.json()


def get_calibration() -> dict:
    """Get current calibration metrics."""
    response = httpx.get(f"{BASE_URL}/calibration", timeout=10.0)
    return response.json()


def run_queries(queries: List[Tuple[str, bool]], delay: float = 1.0):
    """Run a set of queries and submit feedback."""
    for question, is_correct in queries:
        print(f"\n{'='*60}")
        print(f"📝 Question: {question}")
        
        # Ask the question
        ask_result = ask_question(question)
        print(f"💬 Answer: {ask_result.get('answer', 'N/A')[:100]}...")
        print(f"📊 Confidence: {ask_result.get('confidence', 0):.2f}")
        
        # Submit feedback
        request_id = ask_result.get("request_id")
        if request_id:
            feedback_result = submit_feedback(request_id, is_correct)
            print(f"✅ Correct: {is_correct}")
            print(f"📈 ECE: {feedback_result.get('current_ece', 'N/A')}")
            
            if ask_result.get('confidence', 0) > 0.8 and not is_correct:
                print("🚨 HIGH-CONFIDENCE FAILURE DETECTED!")
        
        time.sleep(delay)


def run_demo(scenario: str = "full"):
    """Run the demo scenario."""
    print("\n" + "="*60)
    print("🔬 LLM RELIABILITY OBSERVATORY - DEMO")
    print("="*60)
    
    # Check health
    try:
        health = httpx.get(f"{BASE_URL}/health", timeout=5.0).json()
        print(f"✅ Service healthy: {health.get('status')}")
    except Exception as e:
        print(f"❌ Service not running: {e}")
        print("Start with: uvicorn app.main:app --reload")
        return
    
    if scenario in ["normal", "full"]:
        print("\n" + "-"*60)
        print("📗 PHASE 1: Normal Queries (Good Calibration)")
        print("-"*60)
        run_queries(NORMAL_QUERIES)
        
        cal = get_calibration()
        print(f"\n📊 Calibration after normal queries:")
        print(f"   ECE: {cal.get('ece', 'N/A'):.4f}")
        print(f"   Status: {cal.get('status', 'N/A')}")
    
    if scenario in ["tricky", "full"]:
        print("\n" + "-"*60)
        print("📕 PHASE 2: Tricky Queries (Hallucination Risk)")
        print("-"*60)
        run_queries(TRICKY_QUERIES)
        
        cal = get_calibration()
        print(f"\n📊 Calibration after tricky queries:")
        print(f"   ECE: {cal.get('ece', 'N/A'):.4f}")
        print(f"   Status: {cal.get('status', 'N/A')}")
        print(f"   High-conf failures: {cal.get('high_confidence_failures', 0)}")
    
    print("\n" + "="*60)
    print("🏁 DEMO COMPLETE")
    print("="*60)
    print("\nCheck your Datadog dashboard for:")
    print("  - ECE timeseries (should show spike during tricky queries)")
    print("  - High-confidence failure counter")
    print("  - Any triggered monitors/alerts")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Run LLM Observatory demo")
    parser.add_argument(
        "--scenario",
        choices=["normal", "tricky", "full"],
        default="full",
        help="Demo scenario to run"
    )
    parser.add_argument(
        "--delay",
        type=float,
        default=1.0,
        help="Delay between queries (seconds)"
    )
    
    args = parser.parse_args()
    run_demo(args.scenario)



