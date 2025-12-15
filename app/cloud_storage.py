"""
Cloud Storage integration for response logging.

Stores LLM request/response data for:
- Audit trail
- Compliance
- Model retraining data collection

This adds another GCP service for deeper integration.
"""
import os
import json
import logging
from datetime import datetime
from typing import Dict, Any, Optional

logger = logging.getLogger(__name__)

# Try to import Cloud Storage
try:
    from google.cloud import storage
    GCS_AVAILABLE = True
except ImportError:
    GCS_AVAILABLE = False
    logger.warning("google-cloud-storage not installed. Response logging disabled.")


class CloudStorageLogger:
    """
    Logs LLM responses to Cloud Storage for audit trail.
    
    Structure:
    gs://bucket-name/
      └── responses/
          └── 2025/12/11/
              └── vtx_123_1702329600.json
    """
    
    def __init__(
        self,
        bucket_name: Optional[str] = None,
        project_id: Optional[str] = None
    ):
        self.bucket_name = bucket_name or os.getenv("GCS_BUCKET_NAME", "llm-observatory-responses")
        self.project_id = project_id or os.getenv("GCP_PROJECT_ID")
        self._client = None
        self._bucket = None
        self._initialized = False
        
        if GCS_AVAILABLE and self.project_id:
            try:
                self._client = storage.Client(project=self.project_id)
                self._bucket = self._client.bucket(self.bucket_name)
                self._initialized = True
                logger.info(f"Cloud Storage logger initialized: gs://{self.bucket_name}")
            except Exception as e:
                logger.warning(f"Failed to initialize Cloud Storage: {e}")
        else:
            logger.warning("Cloud Storage logging disabled (missing credentials or SDK)")
    
    def log_response(
        self,
        request_id: str,
        question: str,
        answer: str,
        confidence: float,
        confidence_breakdown: Optional[Dict] = None,
        calibration_ece: Optional[float] = None,
        is_correct: Optional[bool] = None,
        domain: str = "general",
        latency_ms: float = 0.0,
        model: str = "unknown",
        security: Optional[Dict] = None,
        metadata: Optional[Dict] = None
    ) -> Optional[str]:
        """
        Log an LLM response to Cloud Storage.
        
        Returns the GCS URI if successful, None otherwise.
        """
        if not self._initialized:
            logger.debug("Cloud Storage not initialized, skipping log")
            return None
        
        try:
            # Create blob path with date partitioning
            now = datetime.utcnow()
            blob_path = f"responses/{now.strftime('%Y/%m/%d')}/{request_id}.json"
            
            # Build log entry
            log_entry = {
                "request_id": request_id,
                "timestamp": now.isoformat() + "Z",
                "question": question,
                "answer": answer,
                "confidence": confidence,
                "confidence_breakdown": confidence_breakdown or {},
                "domain": domain,
                "model": model,
                "latency_ms": latency_ms,
                "calibration": {
                    "ece": calibration_ece,
                    "is_correct": is_correct
                },
                "security": security or {},
                "metadata": metadata or {}
            }
            
            # Upload to GCS
            blob = self._bucket.blob(blob_path)
            blob.upload_from_string(
                json.dumps(log_entry, indent=2, default=str),
                content_type="application/json"
            )
            
            gcs_uri = f"gs://{self.bucket_name}/{blob_path}"
            logger.debug(f"Logged response to {gcs_uri}")
            
            return gcs_uri
            
        except Exception as e:
            logger.error(f"Failed to log response to Cloud Storage: {e}")
            return None
    
    def log_feedback(
        self,
        request_id: str,
        is_correct: bool,
        feedback_type: str = "binary",
        notes: Optional[str] = None
    ) -> Optional[str]:
        """
        Log feedback for a previous response.
        
        This creates a separate file linked to the original response.
        """
        if not self._initialized:
            return None
        
        try:
            now = datetime.utcnow()
            blob_path = f"feedback/{now.strftime('%Y/%m/%d')}/{request_id}_feedback.json"
            
            feedback_entry = {
                "request_id": request_id,
                "timestamp": now.isoformat() + "Z",
                "is_correct": is_correct,
                "feedback_type": feedback_type,
                "notes": notes
            }
            
            blob = self._bucket.blob(blob_path)
            blob.upload_from_string(
                json.dumps(feedback_entry, indent=2),
                content_type="application/json"
            )
            
            return f"gs://{self.bucket_name}/{blob_path}"
            
        except Exception as e:
            logger.error(f"Failed to log feedback: {e}")
            return None
    
    def log_calibration_snapshot(
        self,
        ece: float,
        mce: float,
        brier_score: float,
        n_samples: int,
        bins: list,
        high_confidence_failures: int
    ) -> Optional[str]:
        """
        Log a calibration snapshot for historical tracking.
        """
        if not self._initialized:
            return None
        
        try:
            now = datetime.utcnow()
            blob_path = f"calibration/{now.strftime('%Y/%m/%d/%H%M%S')}_snapshot.json"
            
            snapshot = {
                "timestamp": now.isoformat() + "Z",
                "metrics": {
                    "ece": ece,
                    "mce": mce,
                    "brier_score": brier_score,
                    "n_samples": n_samples,
                    "high_confidence_failures": high_confidence_failures
                },
                "bins": bins
            }
            
            blob = self._bucket.blob(blob_path)
            blob.upload_from_string(
                json.dumps(snapshot, indent=2),
                content_type="application/json"
            )
            
            return f"gs://{self.bucket_name}/{blob_path}"
            
        except Exception as e:
            logger.error(f"Failed to log calibration snapshot: {e}")
            return None


# Global instance
_logger: Optional[CloudStorageLogger] = None


def get_storage_logger() -> CloudStorageLogger:
    """Get or create global Cloud Storage logger."""
    global _logger
    if _logger is None:
        _logger = CloudStorageLogger()
    return _logger

