"""
Datadog metrics integration for LLM observability.

Sends custom metrics for:
- Calibration (ECE, MCE)
- Confidence scores
- Hallucination detection
- Latency
- Token usage

Supports both:
- DogStatsD (when Datadog Agent is available)
- HTTP API (for serverless like Cloud Run)
"""
import os
import logging
import time
import requests
from typing import Optional, Dict, List

# Try to import statsd, but it's optional for API-only mode
try:
    from datadog import initialize, statsd
    STATSD_AVAILABLE = True
except ImportError:
    STATSD_AVAILABLE = False
    statsd = None

logger = logging.getLogger(__name__)

# Metric names
METRIC_ECE = "llm.calibration.ece"
METRIC_MCE = "llm.calibration.mce"
METRIC_BRIER = "llm.calibration.brier"
METRIC_CONFIDENCE = "llm.confidence.score"
METRIC_LATENCY = "llm.latency.ms"
METRIC_TOKENS_PROMPT = "llm.tokens.prompt"
METRIC_TOKENS_COMPLETION = "llm.tokens.completion"
METRIC_HALLUCINATION = "llm.hallucination.detected"
METRIC_HIGH_CONF_FAILURE = "llm.hallucination.high_confidence"
METRIC_RESPONSE_CORRECT = "llm.response.correct"
METRIC_RESPONSE_TOTAL = "llm.response.total"
METRIC_RESPONSE_ERROR = "llm.response.error"
METRIC_RESPONSE_ACCURACY = "llm.response.accuracy"
METRIC_HIGH_CONF_CORRECT = "llm.response.high_confidence_correct"
METRIC_HIGH_CONF_TOTAL = "llm.response.high_confidence_total"

# SLI threshold metrics (for SLOs)
METRIC_ECE_BELOW_THRESHOLD = "llm.calibration.ece.below_threshold"
METRIC_ECE_TOTAL = "llm.calibration.ece.total"
METRIC_LATENCY_BELOW_THRESHOLD = "llm.latency.ms.below_threshold"
METRIC_LATENCY_TOTAL = "llm.latency.ms.total"
METRIC_REQUEST_SECURE = "llm.request.secure"
METRIC_REQUEST_TOTAL = "llm.request.total"

# Security metrics
METRIC_SECURITY_INJECTION = "llm.security.prompt_injection"
METRIC_SECURITY_PII = "llm.security.pii_detected"
METRIC_SECURITY_RISK = "llm.security.risk_score"

# HaluGate-style hallucination detection metrics
METRIC_HALUGATE_DETECTED = "llm.halugate.detected"
METRIC_HALUGATE_CONTRADICTION = "llm.halugate.contradiction"
METRIC_HALUGATE_NEUTRAL = "llm.halugate.neutral"
METRIC_HALUGATE_SEVERITY = "llm.halugate.severity"
METRIC_HALUGATE_FACT_CHECK_NEEDED = "llm.halugate.fact_check_needed"
METRIC_HALUGATE_CONFIDENCE_ADJUSTED = "llm.halugate.confidence_adjusted"


class DatadogMetrics:
    """
    Wrapper for sending LLM-specific metrics to Datadog.
    
    Usage:
        metrics = DatadogMetrics()
        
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
        metrics.record_calibration(ece=0.045, mce=0.12)
    """
    
    def __init__(
        self,
        api_key: Optional[str] = None,
        app_key: Optional[str] = None,
        service: Optional[str] = None,
        env: Optional[str] = None
    ):
        # Get values from environment/config if not provided
        self._api_key = api_key or os.getenv("DD_API_KEY")
        self._app_key = app_key or os.getenv("DD_APP_KEY")
        self._site = os.getenv("DD_SITE", "datadoghq.com")
        
        self.service = service or os.getenv("DD_SERVICE", "llm-observatory")
        self.env = env or os.getenv("DD_ENV", "dev")
        self._initialized = False
        self._use_api = False  # Use HTTP API instead of StatsD
        
        # Check if we should use API mode (for serverless like Cloud Run)
        use_api_mode = os.getenv("DD_API_MODE", "false").lower() in ("true", "1", "yes")
        
        if self._api_key:
            if use_api_mode or not STATSD_AVAILABLE:
                # Use HTTP API directly (for Cloud Run, Lambda, etc.)
                self._use_api = True
                self._initialized = True
                self._metric_buffer = []
                logger.info(
                    f"Datadog metrics (API mode): service={self.service}, "
                    f"env={self.env}, site={self._site}"
                )
            else:
                # Try to use DogStatsD
                try:
                    initialize(
                        api_key=self._api_key,
                        app_key=self._app_key,
                        statsd_host=os.getenv("DD_AGENT_HOST", "localhost"),
                        statsd_port=int(os.getenv("DD_DOGSTATSD_PORT", 8125))
                    )
                    self._initialized = True
                    logger.info(
                        f"Datadog metrics (StatsD): service={self.service}, "
                        f"env={self.env}, site={self._site}"
                    )
                except Exception as e:
                    logger.warning(f"StatsD failed, falling back to API mode: {e}")
                    self._use_api = True
                    self._initialized = True
                    self._metric_buffer = []
        else:
            logger.warning("No DD_API_KEY found. Metrics will be logged locally only.")
    
    def _get_base_tags(self) -> List[str]:
        """Get base tags for all metrics."""
        return [
            f"service:{self.service}",
            f"env:{self.env}"
        ]
    
    def record_response(
        self,
        confidence: float,
        latency_ms: float,
        prompt_tokens: int,
        completion_tokens: int,
        is_correct: Optional[bool] = None,
        domain: str = "general",
        model: str = "gemini-1.5-flash"
    ) -> None:
        """
        Record metrics for a single LLM response.
        
        Tracks all SLI-relevant metrics including:
        - Confidence distribution
        - Latency (for SLO: 99% < 5s)
        - High-confidence accuracy (for SLO: 95% of high-conf are correct)
        - Total requests
        """
        tags = self._get_base_tags() + [
            f"domain:{domain}",
            f"model:{model}"
        ]
        
        # ======================
        # Standard Metrics
        # ======================
        
        # Confidence histogram
        self._send_histogram(METRIC_CONFIDENCE, confidence, tags)
        
        # Latency histogram
        self._send_histogram(METRIC_LATENCY, latency_ms, tags)
        
        # Token histograms
        self._send_histogram(METRIC_TOKENS_PROMPT, prompt_tokens, tags)
        self._send_histogram(METRIC_TOKENS_COMPLETION, completion_tokens, tags)
        
        # Total responses
        self._send_increment(METRIC_RESPONSE_TOTAL, tags)
        self._send_increment(METRIC_REQUEST_TOTAL, tags)
        
        # ======================
        # SLI: Latency Threshold (for SLO)
        # ======================
        latency_threshold_tags = tags + ["threshold:5000"]
        self._send_increment(METRIC_LATENCY_TOTAL, latency_threshold_tags)
        if latency_ms < 5000:
            self._send_increment(METRIC_LATENCY_BELOW_THRESHOLD, latency_threshold_tags)
        
        # ======================
        # SLI: High-Confidence Accuracy (for SLO)
        # ======================
        is_high_confidence = confidence > 0.8
        
        if is_high_confidence:
            self._send_increment(METRIC_HIGH_CONF_TOTAL, tags)
        
        # Correctness (if feedback provided)
        if is_correct is not None:
            self._send_count(
                METRIC_RESPONSE_CORRECT,
                1 if is_correct else 0,
                tags + [f"correct:{is_correct}"]
            )
            
            # Track accuracy for gauges
            self._send_gauge(METRIC_RESPONSE_ACCURACY, 1.0 if is_correct else 0.0, tags)
            
            # High-confidence accuracy tracking for SLO
            if is_high_confidence:
                if is_correct:
                    self._send_increment(METRIC_HIGH_CONF_CORRECT, tags)
                else:
                    # HIGH-CONFIDENCE FAILURE - THE CRITICAL METRIC
                    self._send_increment(METRIC_HIGH_CONF_FAILURE, tags)
                    logger.warning(
                        f"HIGH-CONFIDENCE FAILURE: conf={confidence:.2f}, "
                        f"correct=False, domain={domain}"
                    )
            
            # Also track non-high-confidence failures
            if confidence <= 0.8 and not is_correct:
                logger.debug(
                    f"Low-confidence failure: conf={confidence:.2f}, domain={domain}"
                )
    
    def record_calibration(
        self,
        ece: float,
        mce: Optional[float] = None,
        brier: Optional[float] = None,
        n_samples: int = 0,
        high_conf_failures: int = 0
    ) -> None:
        """
        Record calibration metrics.
        
        Also tracks threshold-based SLI metrics for SLOs:
        - ECE < 0.10 threshold compliance
        - Service check status
        """
        tags = self._get_base_tags()
        
        # ======================
        # Standard Calibration Metrics
        # ======================
        
        # ECE - primary calibration metric
        self._send_gauge(METRIC_ECE, ece, tags)
        
        # MCE - maximum calibration error
        if mce is not None:
            self._send_gauge(METRIC_MCE, mce, tags)
        
        # Brier score
        if brier is not None:
            self._send_gauge(METRIC_BRIER, brier, tags)
        
        # ======================
        # SLI: ECE Threshold (for SLO)
        # ======================
        ece_threshold_tags = tags + ["threshold:0.10"]
        self._send_increment(METRIC_ECE_TOTAL, ece_threshold_tags)
        if ece < 0.10:
            self._send_increment(METRIC_ECE_BELOW_THRESHOLD, ece_threshold_tags)
        
        # ======================
        # Service Check
        # ======================
        status = self._determine_status(ece)
        self._send_service_check(
            "llm.calibration.status",
            status,
            message=f"ECE={ece:.4f}, samples={n_samples}"
        )
        
        mce_str = f"{mce:.4f}" if mce is not None else "N/A"
        logger.info(
            f"Calibration recorded: ECE={ece:.4f}, MCE={mce_str}, "
            f"status={status}, samples={n_samples}"
        )
    
    def record_hallucination(
        self,
        severity: str = "minor",  # minor, major, critical
        domain: str = "general",
        confidence: Optional[float] = None
    ) -> None:
        """
        Record a detected hallucination.
        """
        tags = self._get_base_tags() + [
            f"domain:{domain}",
            f"severity:{severity}"
        ]
        
        self._send_increment(METRIC_HALLUCINATION, tags)
        
        if confidence is not None and confidence > 0.8:
            self._send_increment(METRIC_HIGH_CONF_FAILURE, tags)
    
    def record_security(
        self,
        prompt_injection: bool = False,
        pii_detected: bool = False,
        pii_types: List[str] = None,
        risk_score: float = 0.0,
        domain: str = "general"
    ) -> None:
        """
        Record security signals.
        
        Tracks:
        - Prompt injection attempts
        - PII detection in responses
        - Security risk score
        - SLI: Secure request count (for SLO)
        """
        tags = self._get_base_tags() + [f"domain:{domain}"]
        
        # ======================
        # Security Incident Tracking
        # ======================
        
        has_security_incident = prompt_injection or pii_detected
        
        # Prompt injection attempt
        if prompt_injection:
            self._send_increment(METRIC_SECURITY_INJECTION, tags)
            logger.warning(f"Security: Prompt injection detected in {domain}")
        
        # PII in response
        if pii_detected:
            pii_tags = tags + [f"pii_type:{t}" for t in (pii_types or [])]
            self._send_increment(METRIC_SECURITY_PII, pii_tags)
            logger.warning(f"Security: PII detected - types: {pii_types}")
        
        # Overall risk score
        if risk_score > 0:
            self._send_histogram(METRIC_SECURITY_RISK, risk_score, tags)
        
        # ======================
        # SLI: Secure Requests (for SLO)
        # ======================
        if not has_security_incident:
            self._send_increment(METRIC_REQUEST_SECURE, tags)
    
    def record_halugate_detection(
        self,
        needs_fact_check: bool,
        has_hallucinations: bool,
        contradiction_count: int,
        neutral_count: int,
        overall_severity: int,
        confidence_adjusted: bool,
        original_confidence: float,
        adjusted_confidence: float,
        domain: str = "general"
    ) -> None:
        """
        Record HaluGate-style hallucination detection metrics.
        
        Based on: https://blog.vllm.ai/2025/12/14/halugate.html
        
        Tracks:
        - Fact-check classification rate
        - Contradiction vs neutral hallucinations
        - Severity distribution
        - Confidence adjustment impact
        """
        tags = self._get_base_tags() + [f"domain:{domain}"]
        
        # Track fact-check classification
        if needs_fact_check:
            self._send_increment(METRIC_HALUGATE_FACT_CHECK_NEEDED, tags)
        
        # Track detected hallucinations
        if has_hallucinations:
            self._send_increment(METRIC_HALUGATE_DETECTED, tags)
            
            # Track by type
            if contradiction_count > 0:
                self._send_count(
                    METRIC_HALUGATE_CONTRADICTION, 
                    contradiction_count, 
                    tags + ["type:contradiction"]
                )
            
            if neutral_count > 0:
                self._send_count(
                    METRIC_HALUGATE_NEUTRAL, 
                    neutral_count, 
                    tags + ["type:neutral"]
                )
            
            # Track severity
            self._send_histogram(METRIC_HALUGATE_SEVERITY, overall_severity, tags)
        
        # Track confidence adjustment
        if confidence_adjusted:
            self._send_increment(METRIC_HALUGATE_CONFIDENCE_ADJUSTED, tags)
            
            # Log the adjustment for visibility
            adjustment = original_confidence - adjusted_confidence
            logger.info(
                f"HaluGate: Confidence adjusted by {adjustment:.2f} "
                f"({original_confidence:.2f} → {adjusted_confidence:.2f}) "
                f"due to {contradiction_count} contradictions, {neutral_count} neutral"
            )
    
    def _determine_status(self, ece: float) -> int:
        """Determine service check status from ECE."""
        if ece < 0.05:
            return 0  # OK
        elif ece < 0.10:
            return 0  # OK (good)
        elif ece < 0.15:
            return 1  # WARNING
        else:
            return 2  # CRITICAL
    
    def _send_gauge(self, metric: str, value: float, tags: List[str]) -> None:
        """Send a gauge metric."""
        if self._initialized:
            if self._use_api:
                self._send_metric_api(metric, value, tags, metric_type=1)  # gauge
            elif statsd:
                statsd.gauge(metric, value, tags=tags)
        logger.debug(f"Gauge: {metric}={value}, tags={tags}")
    
    def _send_histogram(self, metric: str, value: float, tags: List[str]) -> None:
        """Send a histogram metric."""
        if self._initialized:
            if self._use_api:
                self._send_metric_api(metric, value, tags, metric_type=0)  # count as proxy
            elif statsd:
                statsd.histogram(metric, value, tags=tags)
        logger.debug(f"Histogram: {metric}={value}, tags={tags}")
    
    def _send_increment(self, metric: str, tags: List[str]) -> None:
        """Send a count increment."""
        if self._initialized:
            if self._use_api:
                self._send_metric_api(metric, 1, tags, metric_type=0)  # count
            elif statsd:
                statsd.increment(metric, tags=tags)
        logger.debug(f"Increment: {metric}, tags={tags}")
    
    def _send_count(self, metric: str, value: int, tags: List[str]) -> None:
        """Send a count metric."""
        if self._initialized:
            if self._use_api:
                self._send_metric_api(metric, value, tags, metric_type=0)  # count
            elif statsd:
                statsd.increment(metric, value=value, tags=tags)
        logger.debug(f"Count: {metric}={value}, tags={tags}")
    
    def _send_metric_api(self, metric: str, value: float, tags: List[str], metric_type: int = 0) -> None:
        """Send metric directly via Datadog HTTP API (for serverless)."""
        try:
            payload = {
                "series": [{
                    "metric": metric,
                    "type": metric_type,
                    "points": [{"timestamp": int(time.time()), "value": value}],
                    "tags": tags
                }]
            }
            
            response = requests.post(
                f"https://api.{self._site}/api/v2/series",
                headers={
                    "DD-API-KEY": self._api_key,
                    "Content-Type": "application/json"
                },
                json=payload,
                timeout=5
            )
            
            if response.status_code != 202:
                logger.warning(f"Metric API failed: {response.status_code}")
        except Exception as e:
            logger.warning(f"Failed to send metric via API: {e}")
    
    def _send_service_check(
        self,
        name: str,
        status: int,
        message: str = ""
    ) -> None:
        """Send a service check."""
        if self._initialized and not self._use_api:
            if statsd:
                statsd.service_check(name, status, message=message)
        
        status_names = {0: "OK", 1: "WARNING", 2: "CRITICAL", 3: "UNKNOWN"}
        logger.debug(f"Service check: {name}={status_names.get(status, 'UNKNOWN')}")


# Global instance
_metrics: Optional[DatadogMetrics] = None


def get_metrics() -> DatadogMetrics:
    """Get or create global Datadog metrics instance."""
    global _metrics
    if _metrics is None:
        _metrics = DatadogMetrics()
    return _metrics

