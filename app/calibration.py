"""
Enhanced Calibration Tracking with Statistical Rigor

This module implements Expected Calibration Error (ECE) computation
for monitoring LLM prediction reliability with bootstrap confidence intervals.

Key insight: When a model says 80% confident, it should be correct 80% of the time.
High-confidence failures (confident but wrong) are the most dangerous.

Research basis:
- Guo et al. (2017): "On Calibration of Modern Neural Networks"
- Niculescu-Mizil & Caruana (2005): "Predicting Good Probabilities With Supervised Learning"
"""
import numpy as np
from dataclasses import dataclass, field
from typing import List, Dict, Optional, Tuple
from collections import deque
from datetime import datetime
import time
import logging

logger = logging.getLogger(__name__)


@dataclass
class CalibrationSample:
    """A single calibration data point."""
    request_id: str
    confidence: float          # Model's stated/computed confidence [0, 1]
    is_correct: bool           # Was the response actually correct?
    timestamp: float = field(default_factory=time.time)
    domain: str = "general"
    question: str = ""
    answer: str = ""
    confidence_breakdown: Dict = field(default_factory=dict)


@dataclass
class CalibrationBin:
    """A single bin in the reliability diagram."""
    bin_idx: int
    confidence_low: float
    confidence_high: float
    mean_confidence: float
    accuracy: float
    count: int
    gap: float                 # |mean_confidence - accuracy|


@dataclass
class CalibrationMetrics:
    """Computed calibration metrics with statistical rigor."""
    ece: float                          # Expected Calibration Error
    mce: float                          # Maximum Calibration Error
    brier_score: float                  # Overall accuracy + calibration
    n_samples: int
    bins: List[CalibrationBin]
    high_confidence_failures: int       # Confident (>0.8) but wrong
    
    # Enhanced metrics
    avg_confidence: float
    avg_accuracy: float
    ece_confidence_interval: Optional[Tuple[float, float]] = None  # Bootstrap CI
    
    # Reliability diagram data
    reliability_data: Dict = field(default_factory=dict)
    
    timestamp: float = field(default_factory=time.time)
    
    def to_dict(self) -> Dict:
        """Convert to dictionary for API response."""
        return {
            "ece": round(self.ece, 4),
            "mce": round(self.mce, 4),
            "brier_score": round(self.brier_score, 4),
            "n_samples": self.n_samples,
            "high_confidence_failures": self.high_confidence_failures,
            "avg_confidence": round(self.avg_confidence, 4),
            "avg_accuracy": round(self.avg_accuracy, 4),
            "timestamp": self.timestamp,
            "status": self._get_status(),
            "ece_confidence_interval": {
                "lower": round(self.ece_confidence_interval[0], 4),
                "upper": round(self.ece_confidence_interval[1], 4)
            } if self.ece_confidence_interval else None,
            "bins": [
                {
                    "bin_idx": b.bin_idx,
                    "confidence_range": f"{b.confidence_low:.2f}-{b.confidence_high:.2f}",
                    "mean_confidence": round(b.mean_confidence, 3),
                    "accuracy": round(b.accuracy, 3),
                    "count": b.count,
                    "gap": round(b.gap, 3)
                }
                for b in self.bins if b.count > 0
            ],
            "reliability_data": self.reliability_data
        }
    
    def _get_status(self) -> str:
        """Get calibration health status."""
        if self.ece < 0.05:
            return "healthy"
        elif self.ece < 0.10:
            return "good"
        elif self.ece < 0.15:
            return "warning"
        else:
            return "critical"


class CalibrationTracker:
    """
    Enhanced calibration tracker with statistical rigor.
    
    Features:
    - ECE, MCE, Brier score computation
    - Bootstrap confidence intervals
    - Reliability diagram data generation
    - Per-domain breakdown
    - High-confidence failure tracking
    
    Usage:
        tracker = CalibrationTracker(window_size=1000)
        
        # After each LLM response with feedback
        tracker.add_sample(
            request_id="abc123",
            confidence=0.85,
            is_correct=True
        )
        
        # Get current metrics
        metrics = tracker.compute_metrics()
        print(f"ECE: {metrics.ece:.4f}")
        print(f"95% CI: [{metrics.ece_confidence_interval[0]:.4f}, {metrics.ece_confidence_interval[1]:.4f}]")
    """
    
    def __init__(
        self,
        window_size: int = 1000,
        n_bins: int = 10,
        bootstrap_iterations: int = 1000
    ):
        self.window_size = window_size
        self.n_bins = n_bins
        self.bootstrap_iterations = bootstrap_iterations
        self.samples: deque = deque(maxlen=window_size)
        self._last_metrics: Optional[CalibrationMetrics] = None
    
    def add_sample(
        self,
        request_id: str,
        confidence: float,
        is_correct: bool,
        domain: str = "general",
        question: str = "",
        answer: str = "",
        confidence_breakdown: Dict = None
    ) -> None:
        """Add a new calibration sample."""
        # Clamp confidence to [0, 1]
        confidence = max(0.0, min(1.0, confidence))
        
        sample = CalibrationSample(
            request_id=request_id,
            confidence=confidence,
            is_correct=is_correct,
            domain=domain,
            question=question,
            answer=answer,
            confidence_breakdown=confidence_breakdown or {}
        )
        self.samples.append(sample)
        
        # Log high-confidence failures (the dangerous ones!)
        if confidence > 0.8 and not is_correct:
            logger.warning(
                f"HIGH-CONFIDENCE FAILURE: request={request_id}, "
                f"confidence={confidence:.2f}, correct=False"
            )
    
    def compute_metrics(self, compute_ci: bool = True) -> CalibrationMetrics:
        """
        Compute full calibration metrics suite.
        
        Args:
            compute_ci: Whether to compute bootstrap confidence intervals (slower)
        """
        if len(self.samples) < 10:
            # Not enough data
            return self._empty_metrics()
        
        # Extract arrays
        confidences = np.array([s.confidence for s in self.samples])
        correct = np.array([1.0 if s.is_correct else 0.0 for s in self.samples])
        
        # Compute core metrics
        ece = self._compute_ece(confidences, correct)
        mce = self._compute_mce(confidences, correct)
        brier = self._compute_brier(confidences, correct)
        
        # Per-bin analysis
        bins = self._bin_analysis(confidences, correct)
        
        # Reliability diagram data
        reliability_data = self._reliability_diagram_data(confidences, correct)
        
        # Count high-confidence failures
        high_conf_failures = int(np.sum((confidences > 0.8) & (correct == 0)))
        
        # Bootstrap confidence intervals
        ece_ci = None
        if compute_ci and len(self.samples) >= 30:
            ece_ci = self._bootstrap_ci(confidences, correct, metric='ece')
        
        metrics = CalibrationMetrics(
            ece=ece,
            mce=mce,
            brier_score=brier,
            n_samples=len(self.samples),
            bins=bins,
            high_confidence_failures=high_conf_failures,
            avg_confidence=float(np.mean(confidences)),
            avg_accuracy=float(np.mean(correct)),
            ece_confidence_interval=ece_ci,
            reliability_data=reliability_data
        )
        
        self._last_metrics = metrics
        return metrics
    
    def _compute_ece(self, confidences: np.ndarray, correct: np.ndarray) -> float:
        """
        Expected Calibration Error
        
        ECE = Σ (|B_m| / n) * |acc(B_m) - conf(B_m)|
        
        Where:
        - B_m is bin m
        - |B_m| is number of samples in bin m
        - n is total samples
        - acc(B_m) is accuracy in bin m
        - conf(B_m) is average confidence in bin m
        
        Perfect calibration = ECE of 0
        """
        bin_boundaries = np.linspace(0, 1, self.n_bins + 1)
        bin_indices = np.digitize(confidences, bin_boundaries) - 1
        bin_indices = np.clip(bin_indices, 0, self.n_bins - 1)
        
        ece = 0.0
        
        for bin_idx in range(self.n_bins):
            in_bin = (bin_indices == bin_idx)
            
            if not in_bin.any():
                continue
            
            bin_confidences = confidences[in_bin]
            bin_correct = correct[in_bin]
            
            bin_size = len(bin_confidences)
            bin_accuracy = np.mean(bin_correct)
            bin_confidence = np.mean(bin_confidences)
            
            # Weighted calibration gap
            ece += (bin_size / len(confidences)) * abs(bin_accuracy - bin_confidence)
        
        return float(ece)
    
    def _compute_mce(self, confidences: np.ndarray, correct: np.ndarray) -> float:
        """
        Maximum Calibration Error
        
        MCE = max_m |acc(B_m) - conf(B_m)|
        
        The worst calibration gap across all bins
        """
        bin_boundaries = np.linspace(0, 1, self.n_bins + 1)
        bin_indices = np.digitize(confidences, bin_boundaries) - 1
        bin_indices = np.clip(bin_indices, 0, self.n_bins - 1)
        
        max_error = 0.0
        
        for bin_idx in range(self.n_bins):
            in_bin = (bin_indices == bin_idx)
            
            if not in_bin.any():
                continue
            
            bin_accuracy = np.mean(correct[in_bin])
            bin_confidence = np.mean(confidences[in_bin])
            
            gap = abs(bin_accuracy - bin_confidence)
            max_error = max(max_error, gap)
        
        return float(max_error)
    
    def _compute_brier(self, confidences: np.ndarray, correct: np.ndarray) -> float:
        """
        Brier Score = (1/n) * Σ(confidence - correct)^2
        
        Mean squared error between confidence and correctness
        Lower is better (0 = perfect)
        """
        return float(np.mean((confidences - correct) ** 2))
    
    def _bin_analysis(self, confidences: np.ndarray, correct: np.ndarray) -> List[CalibrationBin]:
        """Per-bin breakdown for dashboard display."""
        bin_boundaries = np.linspace(0, 1, self.n_bins + 1)
        bin_indices = np.digitize(confidences, bin_boundaries) - 1
        bin_indices = np.clip(bin_indices, 0, self.n_bins - 1)
        
        bins_data = []
        
        for bin_idx in range(self.n_bins):
            low = bin_boundaries[bin_idx]
            high = bin_boundaries[bin_idx + 1]
            
            in_bin = (bin_indices == bin_idx)
            
            if in_bin.any():
                bin_confidences = confidences[in_bin]
                bin_correct = correct[in_bin]
                
                mean_conf = float(np.mean(bin_confidences))
                accuracy = float(np.mean(bin_correct))
                count = int(np.sum(in_bin))
                gap = abs(mean_conf - accuracy)
            else:
                mean_conf = 0.0
                accuracy = 0.0
                count = 0
                gap = 0.0
            
            bins_data.append(CalibrationBin(
                bin_idx=bin_idx,
                confidence_low=low,
                confidence_high=high,
                mean_confidence=mean_conf,
                accuracy=accuracy,
                count=count,
                gap=gap
            ))
        
        return bins_data
    
    def _reliability_diagram_data(self, confidences: np.ndarray, correct: np.ndarray) -> Dict:
        """
        Generate data for reliability diagram visualization.
        
        X-axis: Confidence
        Y-axis: Accuracy
        Perfect calibration = diagonal line
        """
        bin_boundaries = np.linspace(0, 1, self.n_bins + 1)
        bin_centers = (bin_boundaries[:-1] + bin_boundaries[1:]) / 2
        bin_indices = np.digitize(confidences, bin_boundaries) - 1
        bin_indices = np.clip(bin_indices, 0, self.n_bins - 1)
        
        x_points = []  # Mean confidence per bin
        y_points = []  # Accuracy per bin
        sizes = []     # Sample count per bin
        gaps = []      # Calibration gap per bin
        
        for bin_idx in range(self.n_bins):
            in_bin = (bin_indices == bin_idx)
            
            if not in_bin.any():
                continue
            
            mean_conf = float(np.mean(confidences[in_bin]))
            accuracy = float(np.mean(correct[in_bin]))
            count = int(np.sum(in_bin))
            
            x_points.append(mean_conf)
            y_points.append(accuracy)
            sizes.append(count)
            gaps.append(abs(mean_conf - accuracy))
        
        return {
            "confidence": x_points,
            "accuracy": y_points,
            "sample_sizes": sizes,
            "gaps": gaps,
            "perfect_calibration_line": {
                "x": [0, 1],
                "y": [0, 1]
            },
            "ece": self._compute_ece(confidences, correct)
        }
    
    def _bootstrap_ci(
        self,
        confidences: np.ndarray,
        correct: np.ndarray,
        metric: str = 'ece',
        alpha: float = 0.05
    ) -> Tuple[float, float]:
        """
        Bootstrap confidence intervals for metrics.
        
        Shows uncertainty in calibration estimates.
        
        Args:
            confidences: Confidence scores
            correct: Correctness labels
            metric: 'ece' or 'brier'
            alpha: Significance level (0.05 = 95% CI)
            
        Returns:
            (lower, upper) bounds of CI
        """
        n_samples = len(confidences)
        bootstrap_estimates = []
        
        for _ in range(self.bootstrap_iterations):
            # Bootstrap sample
            indices = np.random.choice(n_samples, size=n_samples, replace=True)
            conf_sample = confidences[indices]
            correct_sample = correct[indices]
            
            # Compute metric
            if metric == 'ece':
                estimate = self._compute_ece(conf_sample, correct_sample)
            elif metric == 'brier':
                estimate = self._compute_brier(conf_sample, correct_sample)
            else:
                raise ValueError(f"Unknown metric: {metric}")
            
            bootstrap_estimates.append(estimate)
        
        # Compute CI
        lower = np.percentile(bootstrap_estimates, 100 * (alpha / 2))
        upper = np.percentile(bootstrap_estimates, 100 * (1 - alpha / 2))
        
        return (float(lower), float(upper))
    
    def get_domain_breakdown(self) -> Dict[str, CalibrationMetrics]:
        """Get calibration metrics broken down by domain."""
        domain_samples: Dict[str, List] = {}
        
        for sample in self.samples:
            if sample.domain not in domain_samples:
                domain_samples[sample.domain] = []
            domain_samples[sample.domain].append(sample)
        
        results = {}
        for domain, samples in domain_samples.items():
            if len(samples) < 10:
                continue
            
            confidences = np.array([s.confidence for s in samples])
            correct = np.array([1.0 if s.is_correct else 0.0 for s in samples])
            
            results[domain] = CalibrationMetrics(
                ece=self._compute_ece(confidences, correct),
                mce=self._compute_mce(confidences, correct),
                brier_score=self._compute_brier(confidences, correct),
                n_samples=len(samples),
                bins=self._bin_analysis(confidences, correct),
                high_confidence_failures=int(np.sum((confidences > 0.8) & (correct == 0))),
                avg_confidence=float(np.mean(confidences)),
                avg_accuracy=float(np.mean(correct)),
                reliability_data=self._reliability_diagram_data(confidences, correct)
            )
        
        return results
    
    def get_status(self) -> Dict:
        """Get current calibration status for health checks."""
        if len(self.samples) < 10:
            return {
                "status": "insufficient_data",
                "message": f"Need at least 10 samples, have {len(self.samples)}",
                "ece": None
            }
        
        metrics = self.compute_metrics(compute_ci=False)
        return {
            "status": metrics._get_status(),
            "ece": metrics.ece,
            "mce": metrics.mce,
            "brier_score": metrics.brier_score,
            "n_samples": metrics.n_samples,
            "high_confidence_failures": metrics.high_confidence_failures,
            "avg_confidence": metrics.avg_confidence,
            "avg_accuracy": metrics.avg_accuracy,
            "message": self._get_status_message(metrics)
        }
    
    def _get_status_message(self, metrics: CalibrationMetrics) -> str:
        """Generate human-readable status message."""
        if metrics.ece < 0.05:
            return "Excellent: Model is well-calibrated. Confidence scores are reliable."
        elif metrics.ece < 0.10:
            return "Good: Model calibration is acceptable. Minor confidence-accuracy gaps."
        elif metrics.ece < 0.15:
            return "Warning: Calibration drift detected. Monitor closely and consider recalibration."
        else:
            return "CRITICAL: Model is miscalibrated! Predictions unreliable. Immediate action required."
    
    def _empty_metrics(self) -> CalibrationMetrics:
        """Return empty metrics when insufficient data."""
        return CalibrationMetrics(
            ece=0.0,
            mce=0.0,
            brier_score=0.0,
            n_samples=len(self.samples),
            bins=[],
            high_confidence_failures=0,
            avg_confidence=0.0,
            avg_accuracy=0.0,
            reliability_data={}
        )
    
    def get_recent_high_confidence_failures(self, limit: int = 10) -> List[CalibrationSample]:
        """Get recent high-confidence failures for investigation."""
        failures = [
            s for s in self.samples
            if s.confidence > 0.8 and not s.is_correct
        ]
        return sorted(failures, key=lambda x: x.timestamp, reverse=True)[:limit]


# Global tracker instance
_tracker: Optional[CalibrationTracker] = None


def get_tracker(window_size: int = 1000, n_bins: int = 10) -> CalibrationTracker:
    """Get or create global calibration tracker."""
    global _tracker
    if _tracker is None:
        _tracker = CalibrationTracker(window_size=window_size, n_bins=n_bins)
    return _tracker
