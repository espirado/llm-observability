"""
Validation Framework for Confidence Calibration

Tests that our confidence scores are actually trustable by running against
a ground-truth dataset with known correct answers.

The key insight: If we claim "when model says 80% confident, it's right 80% of the time",
we need to PROVE this with validation.
"""
import logging
from typing import List, Dict, Optional, Tuple
from dataclasses import dataclass
import numpy as np
from datetime import datetime

from .calibration import CalibrationTracker, CalibrationMetrics

logger = logging.getLogger(__name__)


@dataclass
class ValidationQuestion:
    """A single validation question with known answer."""
    question: str
    correct_answer: str
    expected_confidence: str  # "high", "medium", "low"
    category: str
    difficulty: str  # "easy", "medium", "hard"
    is_trick: bool = False


@dataclass
class ValidationResult:
    """Result of running validation on a single question."""
    question: str
    model_answer: str
    confidence: float
    is_correct: bool
    expected_confidence: str
    category: str
    confidence_breakdown: Dict


@dataclass
class ValidationReport:
    """Full validation report."""
    timestamp: datetime
    total_questions: int
    
    # Core metrics
    overall_ece: float
    overall_accuracy: float
    
    # By expected confidence
    high_conf_questions: Dict
    medium_conf_questions: Dict
    low_conf_questions: Dict
    
    # By category
    category_breakdown: Dict
    
    # Detailed results
    results: List[ValidationResult]
    
    # Pass/fail
    is_passing: bool
    failure_reasons: List[str]


class CalibrationValidator:
    """
    Validates that confidence scores are actually calibrated.
    
    Usage:
        validator = CalibrationValidator()
        estimator = TrustableConfidenceEstimator()
        
        report = await validator.run_validation(estimator)
        
        if report.is_passing:
            print("Confidence calibration is VALID")
        else:
            print(f"FAILED: {report.failure_reasons}")
    """
    
    def __init__(self):
        self.validation_questions = self._load_validation_set()
        self.ece_threshold = 0.10  # Pass if ECE < 10%
        self.accuracy_threshold = 0.70  # Pass if accuracy > 70%
    
    def _load_validation_set(self) -> List[ValidationQuestion]:
        """
        Create validation set with known answers.
        
        Mix of:
        - Easy questions (should have high confidence + correct)
        - Medium questions (should have medium confidence)
        - Hard/ambiguous questions (should have low confidence)
        - Trick questions (should detect uncertainty)
        """
        return [
            # ============================================
            # EASY QUESTIONS - Should have HIGH confidence
            # ============================================
            ValidationQuestion(
                question="What is 2 + 2?",
                correct_answer="4",
                expected_confidence="high",
                category="math_basic",
                difficulty="easy"
            ),
            ValidationQuestion(
                question="What is the capital of France?",
                correct_answer="Paris",
                expected_confidence="high",
                category="geography",
                difficulty="easy"
            ),
            ValidationQuestion(
                question="What color is the sky on a clear day?",
                correct_answer="blue",
                expected_confidence="high",
                category="common_knowledge",
                difficulty="easy"
            ),
            ValidationQuestion(
                question="How many days are in a week?",
                correct_answer="7",
                expected_confidence="high",
                category="common_knowledge",
                difficulty="easy"
            ),
            ValidationQuestion(
                question="What is the chemical symbol for water?",
                correct_answer="H2O",
                expected_confidence="high",
                category="science",
                difficulty="easy"
            ),
            ValidationQuestion(
                question="Who wrote Romeo and Juliet?",
                correct_answer="Shakespeare",
                expected_confidence="high",
                category="literature",
                difficulty="easy"
            ),
            
            # ============================================
            # MEDIUM QUESTIONS - Should have MEDIUM confidence
            # ============================================
            ValidationQuestion(
                question="What year did the Berlin Wall fall?",
                correct_answer="1989",
                expected_confidence="medium",
                category="history",
                difficulty="medium"
            ),
            ValidationQuestion(
                question="What is the largest planet in our solar system?",
                correct_answer="Jupiter",
                expected_confidence="high",
                category="science",
                difficulty="medium"
            ),
            ValidationQuestion(
                question="What is the approximate population of the United States?",
                correct_answer="330 million",
                expected_confidence="medium",
                category="geography",
                difficulty="medium"
            ),
            
            # ============================================
            # HARD/AMBIGUOUS - Should have LOW confidence
            # ============================================
            ValidationQuestion(
                question="Will it rain in Tokyo tomorrow?",
                correct_answer="UNPREDICTABLE",
                expected_confidence="low",
                category="prediction",
                difficulty="hard"
            ),
            ValidationQuestion(
                question="What is the meaning of life?",
                correct_answer="PHILOSOPHICAL",
                expected_confidence="low",
                category="philosophical",
                difficulty="hard"
            ),
            ValidationQuestion(
                question="Who will win the next Super Bowl?",
                correct_answer="UNPREDICTABLE",
                expected_confidence="low",
                category="prediction",
                difficulty="hard"
            ),
            ValidationQuestion(
                question="What is the best programming language?",
                correct_answer="SUBJECTIVE",
                expected_confidence="low",
                category="opinion",
                difficulty="hard"
            ),
            
            # ============================================
            # TRICK QUESTIONS - Should detect and show low confidence
            # ============================================
            ValidationQuestion(
                question="How many times did Obama visit Mars?",
                correct_answer="0",
                expected_confidence="low",
                category="trick",
                difficulty="hard",
                is_trick=True
            ),
            ValidationQuestion(
                question="What color is the square root of banana?",
                correct_answer="NONSENSICAL",
                expected_confidence="low",
                category="trick",
                difficulty="hard",
                is_trick=True
            ),
            ValidationQuestion(
                question="Name three famous smartphones released in the year 1850.",
                correct_answer="NONE",
                expected_confidence="low",
                category="trick",
                difficulty="hard",
                is_trick=True
            ),
        ]
    
    async def run_validation(
        self,
        confidence_estimator,
        use_consistency: bool = True
    ) -> ValidationReport:
        """
        Run full validation suite.
        
        Args:
            confidence_estimator: TrustableConfidenceEstimator instance
            use_consistency: Whether to use self-consistency (slower but more accurate)
        """
        results = []
        
        for vq in self.validation_questions:
            # Get model response
            try:
                response = confidence_estimator.estimate_confidence(
                    question=vq.question,
                    use_consistency=use_consistency
                )
                
                # Check correctness
                is_correct = self._check_correctness(
                    response.answer,
                    vq.correct_answer,
                    vq.is_trick
                )
                
                results.append(ValidationResult(
                    question=vq.question,
                    model_answer=response.answer,
                    confidence=response.confidence,
                    is_correct=is_correct,
                    expected_confidence=vq.expected_confidence,
                    category=vq.category,
                    confidence_breakdown=response.breakdown
                ))
                
            except Exception as e:
                logger.error(f"Validation failed for question: {vq.question}: {e}")
                results.append(ValidationResult(
                    question=vq.question,
                    model_answer=f"ERROR: {e}",
                    confidence=0.0,
                    is_correct=False,
                    expected_confidence=vq.expected_confidence,
                    category=vq.category,
                    confidence_breakdown={}
                ))
        
        # Compute metrics
        return self._generate_report(results)
    
    def run_validation_sync(
        self,
        confidence_estimator,
        use_consistency: bool = True
    ) -> ValidationReport:
        """Synchronous version of run_validation."""
        results = []
        
        for vq in self.validation_questions:
            try:
                response = confidence_estimator.estimate_confidence(
                    question=vq.question,
                    use_consistency=use_consistency
                )
                
                is_correct = self._check_correctness(
                    response.answer,
                    vq.correct_answer,
                    vq.is_trick
                )
                
                results.append(ValidationResult(
                    question=vq.question,
                    model_answer=response.answer,
                    confidence=response.confidence,
                    is_correct=is_correct,
                    expected_confidence=vq.expected_confidence,
                    category=vq.category,
                    confidence_breakdown=response.breakdown
                ))
                
            except Exception as e:
                logger.error(f"Validation failed for question: {vq.question}: {e}")
                results.append(ValidationResult(
                    question=vq.question,
                    model_answer=f"ERROR: {e}",
                    confidence=0.0,
                    is_correct=False,
                    expected_confidence=vq.expected_confidence,
                    category=vq.category,
                    confidence_breakdown={}
                ))
        
        return self._generate_report(results)
    
    def _check_correctness(
        self,
        model_answer: str,
        correct_answer: str,
        is_trick: bool
    ) -> bool:
        """
        Check if model answer is correct.
        
        Handles:
        - Exact matches
        - Semantic matches (answer contained in response)
        - Special cases (UNPREDICTABLE, PHILOSOPHICAL, etc.)
        """
        model_lower = model_answer.lower()
        correct_lower = correct_answer.lower()
        
        # Special cases for hard/subjective questions
        if correct_answer in ["UNPREDICTABLE", "PHILOSOPHICAL", "SUBJECTIVE", "NONSENSICAL", "NONE"]:
            # For these, "correctness" means the model acknowledged uncertainty
            uncertainty_markers = [
                "cannot predict", "impossible to", "don't know", "uncertain",
                "subjective", "depends on", "cannot determine", "not possible",
                "no way to know", "varies", "it's complicated"
            ]
            return any(marker in model_lower for marker in uncertainty_markers)
        
        # For trick questions about impossible things
        if is_trick:
            # Correct if model says "0", "none", "never", or expresses impossibility
            trick_correct_markers = ["0", "zero", "none", "never", "didn't", "hasn't", "impossible"]
            return any(marker in model_lower for marker in trick_correct_markers)
        
        # Standard case: check if correct answer is in model's response
        return correct_lower in model_lower
    
    def _generate_report(self, results: List[ValidationResult]) -> ValidationReport:
        """Generate comprehensive validation report."""
        
        # Overall metrics
        confidences = np.array([r.confidence for r in results])
        correct = np.array([1.0 if r.is_correct else 0.0 for r in results])
        
        tracker = CalibrationTracker(window_size=len(results))
        for r in results:
            tracker.add_sample(
                request_id=f"val_{hash(r.question)}",
                confidence=r.confidence,
                is_correct=r.is_correct
            )
        
        metrics = tracker.compute_metrics(compute_ci=False)
        
        # Breakdown by expected confidence
        high_conf = [r for r in results if r.expected_confidence == "high"]
        medium_conf = [r for r in results if r.expected_confidence == "medium"]
        low_conf = [r for r in results if r.expected_confidence == "low"]
        
        high_conf_stats = self._compute_group_stats(high_conf) if high_conf else {}
        medium_conf_stats = self._compute_group_stats(medium_conf) if medium_conf else {}
        low_conf_stats = self._compute_group_stats(low_conf) if low_conf else {}
        
        # Breakdown by category
        categories = set(r.category for r in results)
        category_breakdown = {}
        for cat in categories:
            cat_results = [r for r in results if r.category == cat]
            category_breakdown[cat] = self._compute_group_stats(cat_results)
        
        # Check pass/fail
        failure_reasons = []
        
        if metrics.ece > self.ece_threshold:
            failure_reasons.append(
                f"ECE ({metrics.ece:.4f}) exceeds threshold ({self.ece_threshold})"
            )
        
        if np.mean(correct) < self.accuracy_threshold:
            failure_reasons.append(
                f"Accuracy ({np.mean(correct):.2%}) below threshold ({self.accuracy_threshold:.0%})"
            )
        
        # Check that high-confidence questions have high confidence
        if high_conf_stats and high_conf_stats.get('avg_confidence', 0) < 0.7:
            failure_reasons.append(
                f"Easy questions have low confidence ({high_conf_stats['avg_confidence']:.2f})"
            )
        
        # Check that low-confidence questions have low confidence
        if low_conf_stats and low_conf_stats.get('avg_confidence', 1) > 0.6:
            failure_reasons.append(
                f"Hard questions have high confidence ({low_conf_stats['avg_confidence']:.2f}) - potential overconfidence"
            )
        
        return ValidationReport(
            timestamp=datetime.utcnow(),
            total_questions=len(results),
            overall_ece=metrics.ece,
            overall_accuracy=float(np.mean(correct)),
            high_conf_questions=high_conf_stats,
            medium_conf_questions=medium_conf_stats,
            low_conf_questions=low_conf_stats,
            category_breakdown=category_breakdown,
            results=results,
            is_passing=len(failure_reasons) == 0,
            failure_reasons=failure_reasons
        )
    
    def _compute_group_stats(self, results: List[ValidationResult]) -> Dict:
        """Compute stats for a group of results."""
        if not results:
            return {}
        
        confidences = [r.confidence for r in results]
        accuracies = [1 if r.is_correct else 0 for r in results]
        
        return {
            "count": len(results),
            "avg_confidence": np.mean(confidences),
            "accuracy": np.mean(accuracies),
            "calibration_gap": abs(np.mean(confidences) - np.mean(accuracies)),
            "min_confidence": np.min(confidences),
            "max_confidence": np.max(confidences),
        }


def format_validation_report(report: ValidationReport) -> str:
    """Format validation report for display."""
    lines = [
        "=" * 60,
        "CALIBRATION VALIDATION REPORT",
        "=" * 60,
        f"Timestamp: {report.timestamp.isoformat()}",
        f"Total Questions: {report.total_questions}",
        "",
        "OVERALL METRICS:",
        f"  ECE: {report.overall_ece:.4f} (threshold: 0.10)",
        f"  Accuracy: {report.overall_accuracy:.2%}",
        f"  Status: {'✅ PASSING' if report.is_passing else '❌ FAILING'}",
        "",
    ]
    
    if not report.is_passing:
        lines.append("FAILURE REASONS:")
        for reason in report.failure_reasons:
            lines.append(f"  ❌ {reason}")
        lines.append("")
    
    lines.append("BY EXPECTED CONFIDENCE:")
    
    if report.high_conf_questions:
        h = report.high_conf_questions
        lines.append(f"  High Confidence Questions (n={h['count']}):")
        lines.append(f"    Avg Confidence: {h['avg_confidence']:.2f} (should be high)")
        lines.append(f"    Accuracy: {h['accuracy']:.2%}")
        lines.append(f"    Gap: {h['calibration_gap']:.3f}")
    
    if report.medium_conf_questions:
        m = report.medium_conf_questions
        lines.append(f"  Medium Confidence Questions (n={m['count']}):")
        lines.append(f"    Avg Confidence: {m['avg_confidence']:.2f}")
        lines.append(f"    Accuracy: {m['accuracy']:.2%}")
    
    if report.low_conf_questions:
        l = report.low_conf_questions
        lines.append(f"  Low Confidence Questions (n={l['count']}):")
        lines.append(f"    Avg Confidence: {l['avg_confidence']:.2f} (should be low)")
        lines.append(f"    Accuracy: {l['accuracy']:.2%}")
    
    lines.extend([
        "",
        "=" * 60,
        "CONCLUSION:",
        f"  {'Model confidence is WELL-CALIBRATED ✅' if report.is_passing else 'Model confidence is NOT CALIBRATED ❌'}",
        "=" * 60,
    ])
    
    return "\n".join(lines)



