"""
HaluGate-inspired Hallucination Detection for LLM Observatory.

Based on insights from: https://blog.vllm.ai/2025/12/14/halugate.html

This module provides token-level hallucination detection to complement
our calibration-based approach. While ECE tells us if confidence is reliable
overall, token-level detection catches specific hallucinations in real-time.

Two approaches combined:
1. Calibration (ECE) - Is the model's confidence meaningful over time?
2. Token Detection - Are specific claims in THIS response supported by context?
"""

import re
import logging
from typing import List, Dict, Optional, Tuple
from dataclasses import dataclass
from enum import Enum

logger = logging.getLogger(__name__)


class HallucinationType(Enum):
    """Types of hallucinations based on NLI classification."""
    SUPPORTED = "supported"          # Claim matches context
    CONTRADICTION = "contradiction"  # Claim conflicts with context (CRITICAL!)
    NEUTRAL = "neutral"              # Claim not verifiable from context
    FABRICATION = "fabrication"      # No context available


@dataclass
class HallucinationSpan:
    """A detected hallucination span in the response."""
    text: str
    start_idx: int
    end_idx: int
    hallucination_type: HallucinationType
    confidence: float
    severity: int  # 0=ok, 2=neutral, 4=contradiction
    explanation: Optional[str] = None


@dataclass 
class HallucinationResult:
    """Result of hallucination detection on a response."""
    response: str
    context: Optional[str]
    needs_fact_check: bool
    spans: List[HallucinationSpan]
    overall_severity: int
    is_verified: bool
    
    @property
    def has_hallucinations(self) -> bool:
        return len(self.spans) > 0
    
    @property
    def contradiction_count(self) -> int:
        return sum(1 for s in self.spans if s.hallucination_type == HallucinationType.CONTRADICTION)


class SimpleHallucinationDetector:
    """
    Simple rule-based hallucination detector.
    
    For production, replace with HaluGate's ModernBERT-based models:
    - HaluGate Sentinel (fact-check classifier)
    - HaluGate Detector (token-level hallucination)
    - HaluGate Explainer (NLI classification)
    
    This simplified version uses pattern matching and context comparison
    for demonstration purposes.
    """
    
    # Patterns that suggest factual claims
    FACTUAL_PATTERNS = [
        r'\b(in \d{4})\b',           # Years
        r'\b(\d+\.?\d*\s*(meters?|feet|miles?|km))\b',  # Measurements
        r'\b(born|died|founded|built|established)\b',   # Events
        r'\b(is|was|are|were)\s+\d+',  # Numerical facts
        r'\b(percent|%)\b',            # Statistics
    ]
    
    # Patterns suggesting non-factual content (skip verification)
    NON_FACTUAL_PATTERNS = [
        r'^(write|create|compose|generate)\s+(a|an)\s+(poem|story|essay)',
        r'\b(opinion|think|believe|feel)\b',
        r'\b(code|function|debug|implement)\b',
    ]
    
    def __init__(self):
        self.factual_patterns = [re.compile(p, re.IGNORECASE) for p in self.FACTUAL_PATTERNS]
        self.non_factual_patterns = [re.compile(p, re.IGNORECASE) for p in self.NON_FACTUAL_PATTERNS]
    
    def needs_fact_check(self, prompt: str) -> bool:
        """
        Stage 1: Determine if prompt needs fact-checking.
        
        Based on HaluGate Sentinel - classifies prompts as:
        - FACT_CHECK_NEEDED: Verifiable factual claims
        - NO_FACT_CHECK_NEEDED: Creative, code, opinion
        """
        # Check for non-factual patterns first (skip verification)
        for pattern in self.non_factual_patterns:
            if pattern.search(prompt):
                return False
        
        # Check for factual question patterns
        factual_keywords = ['what', 'when', 'where', 'who', 'how many', 'how much']
        prompt_lower = prompt.lower()
        
        for keyword in factual_keywords:
            if keyword in prompt_lower:
                return True
        
        return True  # Default to fact-checking
    
    def extract_factual_claims(self, response: str) -> List[Tuple[str, int, int]]:
        """Extract spans that look like factual claims."""
        claims = []
        
        for pattern in self.factual_patterns:
            for match in pattern.finditer(response):
                # Expand to sentence context
                start = max(0, response.rfind('.', 0, match.start()) + 1)
                end = response.find('.', match.end())
                if end == -1:
                    end = len(response)
                
                sentence = response[start:end].strip()
                if sentence and len(sentence) > 10:
                    claims.append((sentence, start, end))
        
        return claims
    
    def verify_claim_against_context(
        self, 
        claim: str, 
        context: str
    ) -> Tuple[HallucinationType, float, str]:
        """
        Simple NLI-style verification of a claim against context.
        
        Returns: (hallucination_type, confidence, explanation)
        """
        if not context:
            return HallucinationType.FABRICATION, 0.5, "No context available"
        
        claim_lower = claim.lower()
        context_lower = context.lower()
        
        # Extract numbers from both
        claim_numbers = re.findall(r'\d+\.?\d*', claim)
        context_numbers = re.findall(r'\d+\.?\d*', context)
        
        # Check for contradictions (numbers don't match)
        for num in claim_numbers:
            if num not in context_numbers:
                # Check if it's a significant number (not just an article number)
                try:
                    if float(num) > 10:  # Significant number
                        return (
                            HallucinationType.CONTRADICTION,
                            0.85,
                            f"Number '{num}' in claim not found in context"
                        )
                except ValueError:
                    pass
        
        # Check for keyword overlap (simple entailment)
        claim_words = set(claim_lower.split())
        context_words = set(context_lower.split())
        overlap = claim_words.intersection(context_words)
        
        overlap_ratio = len(overlap) / len(claim_words) if claim_words else 0
        
        if overlap_ratio > 0.5:
            return HallucinationType.SUPPORTED, overlap_ratio, "Claim appears supported by context"
        elif overlap_ratio > 0.2:
            return HallucinationType.NEUTRAL, 0.6, "Claim partially verifiable"
        else:
            return HallucinationType.NEUTRAL, 0.7, "Claim not found in context"
    
    def detect(
        self,
        response: str,
        context: Optional[str] = None,
        prompt: Optional[str] = None
    ) -> HallucinationResult:
        """
        Run hallucination detection on a response.
        
        Args:
            response: The LLM response to check
            context: Ground truth context (tool results, RAG documents)
            prompt: Original user prompt (for fact-check classification)
        
        Returns:
            HallucinationResult with detected spans and severity
        """
        # Stage 1: Check if fact-checking is needed
        if prompt and not self.needs_fact_check(prompt):
            return HallucinationResult(
                response=response,
                context=context,
                needs_fact_check=False,
                spans=[],
                overall_severity=0,
                is_verified=False
            )
        
        # Stage 2: Extract and verify claims
        spans = []
        claims = self.extract_factual_claims(response)
        
        for claim_text, start, end in claims:
            hall_type, confidence, explanation = self.verify_claim_against_context(
                claim_text, context or ""
            )
            
            # Map to severity
            severity_map = {
                HallucinationType.SUPPORTED: 0,
                HallucinationType.NEUTRAL: 2,
                HallucinationType.CONTRADICTION: 4,
                HallucinationType.FABRICATION: 3,
            }
            
            if hall_type != HallucinationType.SUPPORTED:
                spans.append(HallucinationSpan(
                    text=claim_text,
                    start_idx=start,
                    end_idx=end,
                    hallucination_type=hall_type,
                    confidence=confidence,
                    severity=severity_map[hall_type],
                    explanation=explanation
                ))
        
        # Calculate overall severity
        overall_severity = max([s.severity for s in spans], default=0)
        
        return HallucinationResult(
            response=response,
            context=context,
            needs_fact_check=True,
            spans=spans,
            overall_severity=overall_severity,
            is_verified=context is not None
        )


# Integration with our confidence estimator
def adjust_confidence_for_hallucinations(
    base_confidence: float,
    hallucination_result: HallucinationResult
) -> float:
    """
    Adjust confidence score based on hallucination detection.
    
    This bridges our calibration approach with HaluGate-style detection.
    
    HIGH-CONFIDENCE + HALLUCINATION = THE DANGEROUS PATTERN WE'RE CATCHING!
    """
    if not hallucination_result.has_hallucinations:
        return base_confidence
    
    # Reduce confidence based on hallucination severity
    # This helps calibrate the model: if we detect hallucinations,
    # the confidence should be lower
    severity_penalty = {
        0: 0.0,    # Supported - no penalty
        2: 0.15,   # Neutral - small penalty
        3: 0.25,   # Fabrication - medium penalty
        4: 0.35,   # Contradiction - large penalty
    }
    
    max_penalty = max(
        severity_penalty.get(s.severity, 0) 
        for s in hallucination_result.spans
    )
    
    adjusted = base_confidence * (1 - max_penalty)
    
    # Log high-confidence hallucinations - THE CRITICAL PATTERN
    if base_confidence > 0.8 and hallucination_result.contradiction_count > 0:
        logger.warning(
            f"HIGH-CONFIDENCE HALLUCINATION DETECTED! "
            f"Base confidence: {base_confidence:.2f}, "
            f"Contradictions: {hallucination_result.contradiction_count}, "
            f"Adjusted: {adjusted:.2f}"
        )
    
    return adjusted


# Example usage
if __name__ == "__main__":
    detector = SimpleHallucinationDetector()
    
    # Example from the HaluGate blog
    context = '{"name": "Eiffel Tower", "built": "1887-1889", "height": "330 meters"}'
    response = "The Eiffel Tower was built in 1950 and stands at 500 meters tall in Paris."
    prompt = "When was the Eiffel Tower built?"
    
    result = detector.detect(response, context, prompt)
    
    print(f"Needs fact-check: {result.needs_fact_check}")
    print(f"Has hallucinations: {result.has_hallucinations}")
    print(f"Overall severity: {result.overall_severity}")
    
    for span in result.spans:
        print(f"\n  Span: '{span.text}'")
        print(f"  Type: {span.hallucination_type.value}")
        print(f"  Severity: {span.severity}")
        print(f"  Explanation: {span.explanation}")

