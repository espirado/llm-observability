"""
Cloud Logging integration for structured logging.

Sends structured logs to GCP Cloud Logging in addition to Datadog.
This demonstrates GCP-native observability alongside Datadog.
"""
import os
import logging
import json
from typing import Optional, Dict, Any
from datetime import datetime

logger = logging.getLogger(__name__)

# Try to import Cloud Logging
try:
    from google.cloud import logging as cloud_logging
    from google.cloud.logging_v2.handlers import CloudLoggingHandler
    CLOUD_LOGGING_AVAILABLE = True
except ImportError:
    CLOUD_LOGGING_AVAILABLE = False
    logger.warning("google-cloud-logging not installed. Using standard logging.")


class StructuredLogger:
    """
    Structured logger that sends to both Cloud Logging and stdout.
    
    Log entries include:
    - Request metadata
    - Confidence scores
    - Calibration metrics
    - Security signals
    
    These logs appear in Cloud Logging AND are picked up by Datadog Agent.
    """
    
    def __init__(
        self,
        name: str = "llm-observatory",
        project_id: Optional[str] = None
    ):
        self.name = name
        self.project_id = project_id or os.getenv("GCP_PROJECT_ID")
        self._cloud_logger = None
        self._initialized = False
        
        # Set up Python logger
        self._logger = logging.getLogger(name)
        self._logger.setLevel(logging.INFO)
        
        # Set up Cloud Logging if available
        if CLOUD_LOGGING_AVAILABLE and self.project_id:
            try:
                client = cloud_logging.Client(project=self.project_id)
                
                # Set up Cloud Logging handler
                handler = CloudLoggingHandler(client, name=name)
                handler.setLevel(logging.INFO)
                self._logger.addHandler(handler)
                
                # Also get direct logger for structured logs
                self._cloud_logger = client.logger(name)
                
                self._initialized = True
                logger.info(f"Cloud Logging initialized: {name}")
                
            except Exception as e:
                logger.warning(f"Failed to initialize Cloud Logging: {e}")
        
        # Always add stdout handler for local debugging
        if not any(isinstance(h, logging.StreamHandler) for h in self._logger.handlers):
            stdout_handler = logging.StreamHandler()
            stdout_handler.setFormatter(
                logging.Formatter('%(asctime)s - %(name)s - %(levelname)s - %(message)s')
            )
            self._logger.addHandler(stdout_handler)
    
    def _log_structured(
        self,
        severity: str,
        message: str,
        **kwargs: Any
    ) -> None:
        """Send a structured log entry."""
        log_entry = {
            "message": message,
            "timestamp": datetime.utcnow().isoformat() + "Z",
            "service": "llm-observatory",
            **kwargs
        }
        
        # Log to Cloud Logging with structured payload
        if self._cloud_logger:
            try:
                self._cloud_logger.log_struct(
                    log_entry,
                    severity=severity
                )
            except Exception as e:
                self._logger.warning(f"Failed to send to Cloud Logging: {e}")
        
        # Also log to standard logger (for Datadog pickup)
        log_msg = f"{message} | {json.dumps(kwargs)}"
        if severity == "ERROR":
            self._logger.error(log_msg)
        elif severity == "WARNING":
            self._logger.warning(log_msg)
        else:
            self._logger.info(log_msg)
    
    def log_request(
        self,
        request_id: str,
        question: str,
        domain: str = "general"
    ) -> None:
        """Log an incoming LLM request."""
        self._log_structured(
            "INFO",
            "LLM request received",
            request_id=request_id,
            question_length=len(question),
            domain=domain,
            event_type="llm_request"
        )
    
    def log_response(
        self,
        request_id: str,
        confidence: float,
        latency_ms: float,
        model: str,
        finish_reason: str,
        response_length: int
    ) -> None:
        """Log an LLM response."""
        self._log_structured(
            "INFO",
            "LLM response generated",
            request_id=request_id,
            confidence=confidence,
            latency_ms=latency_ms,
            model=model,
            finish_reason=finish_reason,
            response_length=response_length,
            event_type="llm_response"
        )
    
    def log_feedback(
        self,
        request_id: str,
        is_correct: bool,
        confidence: float,
        ece_after: float
    ) -> None:
        """Log feedback submission."""
        severity = "INFO"
        
        # High-confidence failure is a warning
        if confidence > 0.8 and not is_correct:
            severity = "WARNING"
        
        self._log_structured(
            severity,
            "Feedback received",
            request_id=request_id,
            is_correct=is_correct,
            confidence=confidence,
            ece_after=ece_after,
            high_confidence_failure=(confidence > 0.8 and not is_correct),
            event_type="feedback"
        )
    
    def log_calibration(
        self,
        ece: float,
        mce: float,
        n_samples: int,
        status: str,
        high_confidence_failures: int
    ) -> None:
        """Log calibration metrics."""
        severity = "INFO"
        if status == "critical":
            severity = "ERROR"
        elif status == "warning":
            severity = "WARNING"
        
        self._log_structured(
            severity,
            f"Calibration status: {status}",
            ece=ece,
            mce=mce,
            n_samples=n_samples,
            status=status,
            high_confidence_failures=high_confidence_failures,
            event_type="calibration"
        )
    
    def log_security_event(
        self,
        request_id: str,
        event_type: str,
        details: Dict[str, Any]
    ) -> None:
        """Log a security event."""
        self._log_structured(
            "WARNING",
            f"Security event: {event_type}",
            request_id=request_id,
            security_event_type=event_type,
            event_type="security",
            **details
        )
    
    def log_error(
        self,
        error_type: str,
        message: str,
        **kwargs: Any
    ) -> None:
        """Log an error."""
        self._log_structured(
            "ERROR",
            message,
            error_type=error_type,
            event_type="error",
            **kwargs
        )
    
    def log_high_confidence_failure(
        self,
        request_id: str,
        confidence: float,
        question: str,
        answer: str
    ) -> None:
        """
        Log a high-confidence failure - THE MOST DANGEROUS CASE.
        
        This is when the model was confident (>0.8) but WRONG.
        These are the hallucinations that users trust.
        """
        self._log_structured(
            "ERROR",
            "HIGH-CONFIDENCE FAILURE DETECTED",
            request_id=request_id,
            confidence=confidence,
            question_preview=question[:200] if question else "",
            answer_preview=answer[:200] if answer else "",
            event_type="high_confidence_failure",
            severity_explanation="Model was confident but WRONG. This is a dangerous hallucination."
        )


# Global instance
_structured_logger: Optional[StructuredLogger] = None


def get_structured_logger() -> StructuredLogger:
    """Get or create global structured logger."""
    global _structured_logger
    if _structured_logger is None:
        _structured_logger = StructuredLogger()
    return _structured_logger

