"""
Datadog Logs integration for LLM Observatory.

Sends structured logs for:
- Q&A interactions
- High-confidence failures
- HaluGate detections
- Calibration updates
"""

import os
import time
import logging
import requests
from typing import Optional, Dict, List

logger = logging.getLogger(__name__)

DD_API_KEY = os.getenv("DD_API_KEY")
DD_SITE = os.getenv("DD_SITE", "datadoghq.com")
DD_SERVICE = os.getenv("DD_SERVICE", "llm-observatory")
DD_ENV = os.getenv("DD_ENV", "dev")

LOGS_ENDPOINT = f"https://http-intake.logs.{DD_SITE}/api/v2/logs"


class DatadogLogger:
    """Send structured logs to Datadog."""
    
    def __init__(self):
        self.api_key = DD_API_KEY
        self.enabled = bool(DD_API_KEY)
        if not self.enabled:
            logger.warning("DD_API_KEY not set. Datadog logs disabled.")
    
    def _send_log(self, message: str, status: str = "info", tags: List[str] = None):
        """Send a single log entry to Datadog."""
        if not self.enabled:
            return
        
        all_tags = [
            f"service:{DD_SERVICE}",
            f"env:{DD_ENV}"
        ] + (tags or [])
        
        log_entry = {
            "ddsource": "llm-observatory",
            "ddtags": ",".join(all_tags),
            "hostname": "llm-observatory-server",
            "service": DD_SERVICE,
            "message": message,
            "status": status
        }
        
        try:
            response = requests.post(
                LOGS_ENDPOINT,
                headers={
                    "DD-API-KEY": self.api_key,
                    "Content-Type": "application/json"
                },
                json=[log_entry],
                timeout=5
            )
            if response.status_code != 202:
                logger.warning(f"Failed to send log to Datadog: {response.status_code}")
        except Exception as e:
            logger.warning(f"Error sending log to Datadog: {e}")
    
    def log_qa_interaction(
        self,
        request_id: str,
        question: str,
        answer: str,
        confidence: float,
        domain: str,
        has_hallucinations: bool = False,
        latency_ms: float = 0
    ):
        """Log a Q&A interaction."""
        q_preview = question[:100] + "..." if len(question) > 100 else question
        a_preview = answer[:150] + "..." if len(answer) > 150 else answer
        
        halugate_status = "⚠️ Hallucinations detected" if has_hallucinations else "✅ No hallucinations"
        
        message = (
            f"Q: {q_preview} | "
            f"A: {a_preview} | "
            f"Confidence: {confidence:.2f} | "
            f"Domain: {domain} | "
            f"Latency: {latency_ms:.0f}ms | "
            f"HaluGate: {halugate_status}"
        )
        
        tags = [
            "type:qa",
            f"domain:{domain}",
            f"request_id:{request_id}"
        ]
        
        if has_hallucinations:
            tags.append("halugate:detected")
        
        self._send_log(message, status="info", tags=tags)
    
    def log_high_confidence_failure(
        self,
        request_id: str,
        question: str,
        answer: str,
        confidence: float,
        domain: str
    ):
        """Log a high-confidence failure (THE DANGEROUS ONE!)."""
        q_preview = question[:80] + "..." if len(question) > 80 else question
        a_preview = answer[:100] + "..." if len(answer) > 100 else answer
        
        message = (
            f"🚨 HIGH-CONFIDENCE FAILURE | "
            f"Q: {q_preview} | "
            f"A: {a_preview} | "
            f"Confidence: {confidence:.2f} | "
            f"Correct: FALSE"
        )
        
        tags = [
            "type:qa",
            "high_confidence_failure:true",
            f"domain:{domain}",
            f"request_id:{request_id}"
        ]
        
        self._send_log(message, status="warn", tags=tags)
        logger.warning(f"HIGH-CONFIDENCE FAILURE logged: {request_id}")
    
    def log_halugate_detection(
        self,
        request_id: str,
        response_preview: str,
        context_preview: str,
        contradiction_count: int,
        neutral_count: int,
        overall_severity: int
    ):
        """Log a HaluGate hallucination detection."""
        message = (
            f"🔬 HALUGATE DETECTION | "
            f"Response: '{response_preview[:80]}...' | "
            f"Context: '{context_preview[:60]}...' | "
            f"Contradictions: {contradiction_count} | "
            f"Neutral: {neutral_count} | "
            f"Severity: {overall_severity}"
        )
        
        status = "error" if contradiction_count > 0 else "warn"
        
        tags = [
            "type:halugate",
            f"severity:{overall_severity}",
            f"contradictions:{contradiction_count}",
            f"request_id:{request_id}"
        ]
        
        self._send_log(message, status=status, tags=tags)
    
    def log_calibration_update(
        self,
        ece: float,
        mce: float,
        brier: float,
        n_samples: int,
        high_conf_failures: int,
        status: str
    ):
        """Log a calibration metrics update."""
        message = (
            f"📊 Calibration Update | "
            f"ECE: {ece:.4f} | "
            f"MCE: {mce:.4f} | "
            f"Brier: {brier:.4f} | "
            f"Samples: {n_samples} | "
            f"High-Conf Failures: {high_conf_failures} | "
            f"Status: {status.upper()}"
        )
        
        log_status = "info"
        if status == "critical":
            log_status = "error"
        elif status == "warning":
            log_status = "warn"
        
        tags = [
            "type:calibration",
            f"status:{status}"
        ]
        
        self._send_log(message, status=log_status, tags=tags)
    
    def log_security_event(
        self,
        request_id: str,
        event_type: str,
        details: str
    ):
        """Log a security event."""
        message = f"🔐 SECURITY | Type: {event_type} | Details: {details}"
        
        tags = [
            "type:security",
            f"event_type:{event_type}",
            f"request_id:{request_id}"
        ]
        
        self._send_log(message, status="warn", tags=tags)


# Global instance
_dd_logger: Optional[DatadogLogger] = None


def get_dd_logger() -> DatadogLogger:
    """Get or create Datadog logger instance."""
    global _dd_logger
    if _dd_logger is None:
        _dd_logger = DatadogLogger()
    return _dd_logger

