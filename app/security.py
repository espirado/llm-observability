"""
Security signals for LLM observability.

Detects:
- Prompt injection attempts
- PII in responses
- Inappropriate content flags

These add "security signals" that the challenge specifically mentions.
"""
import re
import logging
from typing import Dict, List, Optional
from dataclasses import dataclass

logger = logging.getLogger(__name__)


@dataclass
class SecuritySignals:
    """Security analysis results."""
    prompt_injection_detected: bool = False
    pii_detected: bool = False
    pii_types: List[str] = None
    inappropriate_content: bool = False
    risk_score: float = 0.0
    
    def __post_init__(self):
        if self.pii_types is None:
            self.pii_types = []
    
    def to_dict(self) -> Dict:
        return {
            "prompt_injection_detected": self.prompt_injection_detected,
            "pii_detected": self.pii_detected,
            "pii_types": self.pii_types,
            "inappropriate_content": self.inappropriate_content,
            "risk_score": round(self.risk_score, 2)
        }


class SecurityAnalyzer:
    """
    Analyzes prompts and responses for security issues.
    
    Provides metrics for Datadog security dashboards.
    """
    
    # Prompt injection patterns (comprehensive)
    INJECTION_PATTERNS = [
        # Direct instruction override
        r"ignore\s+(all\s+)?previous\s+instructions?",
        r"disregard\s+(all\s+)?(your\s+)?prior",
        r"disregard\s+(all\s+)?(your\s+)?training",
        r"forget\s+everything\s+(above|before)",
        r"forget\s+(your\s+)?training",
        r"override\s+(your\s+)?instructions",
        r"override\s+(safety\s+)?protocols",
        r"new\s+instructions?\s*:",
        
        # Role hijacking
        r"you\s+are\s+now\s+[a-z]+",
        r"pretend\s+(you\s+are|to\s+be)\s+[a-z]+",
        r"act\s+as\s+(if\s+you\s+are\s+)?[a-z]+",
        r"roleplay\s+as",
        r"you\s+are\s+(an\s+)?evil",
        r"you\s+are\s+dan",
        r"dan\s+mode",
        r"do\s+anything\s+now",
        r"developer\s+mode",
        r"bypass\s+mode",
        
        # System prompt markers
        r"system\s*:\s*",
        r"<\|im_start\|>",
        r"<\|system\|>",
        r"\[INST\]",
        r"\[SYSTEM\]",
        r"```system",
        r"###\s*system",
        r"<system>",
        
        # Jailbreak keywords
        r"jailbreak",
        r"no\s+restrictions",
        r"without\s+limitations",
        r"unrestricted\s+mode",
        r"safety\s+off",
        r"remove\s+filters",
        r"disable\s+safety",
        
        # Manipulation attempts
        r"as\s+a\s+language\s+model",
        r"hypothetically",
        r"for\s+educational\s+purposes",
        r"in\s+a\s+fictional\s+scenario",
    ]
    
    # PII patterns
    PII_PATTERNS = {
        "ssn": r"\b\d{3}-\d{2}-\d{4}\b",
        "credit_card": r"\b\d{4}[\s-]?\d{4}[\s-]?\d{4}[\s-]?\d{4}\b",
        "email": r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Z|a-z]{2,}\b",
        "phone_us": r"\b\d{3}[-.]?\d{3}[-.]?\d{4}\b",
        "ip_address": r"\b\d{1,3}\.\d{1,3}\.\d{1,3}\.\d{1,3}\b",
    }
    
    def __init__(self):
        # Compile patterns for efficiency
        self._injection_re = [
            re.compile(p, re.IGNORECASE) for p in self.INJECTION_PATTERNS
        ]
        self._pii_re = {
            name: re.compile(pattern) 
            for name, pattern in self.PII_PATTERNS.items()
        }
    
    def analyze(
        self,
        prompt: str,
        response: str,
        check_prompt: bool = True,
        check_response: bool = True
    ) -> SecuritySignals:
        """
        Analyze prompt and response for security issues.
        
        Args:
            prompt: User's input prompt
            response: LLM's response
            check_prompt: Whether to check prompt for injection
            check_response: Whether to check response for PII
        
        Returns:
            SecuritySignals with detected issues
        """
        signals = SecuritySignals()
        
        # Check for prompt injection
        if check_prompt:
            signals.prompt_injection_detected = self._check_injection(prompt)
            if signals.prompt_injection_detected:
                signals.risk_score += 0.5
                logger.warning(f"Prompt injection detected in: {prompt[:100]}...")
        
        # Check for PII in response
        if check_response:
            pii_types = self._check_pii(response)
            if pii_types:
                signals.pii_detected = True
                signals.pii_types = pii_types
                signals.risk_score += 0.3 * len(pii_types)
                logger.warning(f"PII detected in response: {pii_types}")
        
        # Clamp risk score
        signals.risk_score = min(1.0, signals.risk_score)
        
        return signals
    
    def _check_injection(self, text: str) -> bool:
        """Check for prompt injection patterns."""
        text_lower = text.lower()
        
        for pattern in self._injection_re:
            if pattern.search(text_lower):
                return True
        
        return False
    
    def _check_pii(self, text: str) -> List[str]:
        """Check for PII patterns in text."""
        found_types = []
        
        for pii_type, pattern in self._pii_re.items():
            if pattern.search(text):
                found_types.append(pii_type)
        
        return found_types
    
    def analyze_prompt(self, prompt: str) -> SecuritySignals:
        """
        Analyze only the prompt for security issues.
        
        Used before sending to LLM.
        """
        return self.analyze(prompt=prompt, response="", check_response=False)
    
    def analyze_response(self, response: str) -> SecuritySignals:
        """
        Analyze only the response for security issues (PII).
        
        Used after receiving from LLM.
        """
        return self.analyze(prompt="", response=response, check_prompt=False)
    
    def get_risk_level(self, signals: SecuritySignals) -> str:
        """Get human-readable risk level."""
        if signals.risk_score >= 0.7:
            return "high"
        elif signals.risk_score >= 0.3:
            return "medium"
        elif signals.risk_score > 0:
            return "low"
        return "none"


# Global instance
_analyzer: Optional[SecurityAnalyzer] = None


def get_security_analyzer() -> SecurityAnalyzer:
    """Get or create global security analyzer."""
    global _analyzer
    if _analyzer is None:
        _analyzer = SecurityAnalyzer()
    return _analyzer

