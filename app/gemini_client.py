"""
Gemini/Vertex AI client for LLM interactions.

Wraps Google's Generative AI SDK with telemetry hooks.
"""
import os
import time
import logging
from typing import Optional, Dict, Any
from dataclasses import dataclass

logger = logging.getLogger(__name__)

# Try to import Google AI SDK
try:
    import google.generativeai as genai
    GENAI_AVAILABLE = True
except ImportError:
    GENAI_AVAILABLE = False
    logger.warning("google-generativeai not installed. Using mock responses.")


@dataclass
class LLMResponse:
    """Structured response from LLM."""
    request_id: str
    text: str
    confidence: float          # Estimated confidence [0, 1]
    latency_ms: float
    prompt_tokens: int
    completion_tokens: int
    model: str
    finish_reason: str = "stop"
    
    def to_dict(self) -> Dict:
        return {
            "request_id": self.request_id,
            "text": self.text,
            "confidence": round(self.confidence, 3),
            "latency_ms": round(self.latency_ms, 2),
            "prompt_tokens": self.prompt_tokens,
            "completion_tokens": self.completion_tokens,
            "model": self.model,
            "finish_reason": self.finish_reason
        }


class GeminiClient:
    """
    Client for interacting with Google Gemini models.
    
    Provides:
    - Text generation with confidence estimation
    - Automatic token counting
    - Latency tracking
    """
    
    def __init__(
        self,
        model_name: str = "gemini-1.5-flash",
        api_key: Optional[str] = None
    ):
        self.model_name = model_name
        self._model = None
        self._request_counter = 0
        
        if GENAI_AVAILABLE:
            api_key = api_key or os.getenv("GOOGLE_API_KEY")
            if api_key:
                genai.configure(api_key=api_key)
                self._model = genai.GenerativeModel(model_name)
                logger.info(f"Initialized Gemini client with model: {model_name}")
            else:
                logger.warning("No GOOGLE_API_KEY found. Using mock responses.")
    
    def generate(
        self,
        prompt: str,
        temperature: float = 0.7,
        max_tokens: int = 1024
    ) -> LLMResponse:
        """
        Generate a response from Gemini.
        
        Returns LLMResponse with estimated confidence.
        """
        self._request_counter += 1
        request_id = f"req_{self._request_counter}_{int(time.time())}"
        
        start_time = time.time()
        
        if self._model is None:
            # Mock response for testing without API key
            return self._mock_response(request_id, prompt, start_time)
        
        try:
            # Generate response
            response = self._model.generate_content(
                prompt,
                generation_config={
                    "temperature": temperature,
                    "max_output_tokens": max_tokens,
                }
            )
            
            latency_ms = (time.time() - start_time) * 1000
            
            # Extract text
            text = response.text if response.text else ""
            
            # Estimate confidence (Gemini doesn't expose logprobs directly)
            confidence = self._estimate_confidence(response, prompt)
            
            # Estimate token counts (actual counts may require separate API call)
            prompt_tokens = len(prompt.split()) * 1.3  # Rough estimate
            completion_tokens = len(text.split()) * 1.3
            
            return LLMResponse(
                request_id=request_id,
                text=text,
                confidence=confidence,
                latency_ms=latency_ms,
                prompt_tokens=int(prompt_tokens),
                completion_tokens=int(completion_tokens),
                model=self.model_name,
                finish_reason="stop"
            )
            
        except Exception as e:
            logger.error(f"Gemini API error: {e}")
            latency_ms = (time.time() - start_time) * 1000
            
            return LLMResponse(
                request_id=request_id,
                text=f"Error: {str(e)}",
                confidence=0.0,
                latency_ms=latency_ms,
                prompt_tokens=0,
                completion_tokens=0,
                model=self.model_name,
                finish_reason="error"
            )
    
    def _estimate_confidence(self, response: Any, prompt: str) -> float:
        """
        Estimate confidence from response.
        
        Since Gemini doesn't expose token probabilities directly,
        we use heuristics based on:
        - Safety ratings (lower block = higher confidence)
        - Response length (very short responses may indicate uncertainty)
        - Hedging language detection
        
        In production, you might use:
        - Self-consistency (multiple generations)
        - Calibrated confidence from fine-tuning
        """
        base_confidence = 0.75  # Default moderate confidence
        
        # Check safety ratings if available
        try:
            if hasattr(response, 'candidates') and response.candidates:
                candidate = response.candidates[0]
                
                # If finish_reason is SAFETY, lower confidence
                if hasattr(candidate, 'finish_reason'):
                    if str(candidate.finish_reason) == "SAFETY":
                        return 0.3
                
                # Check safety ratings
                if hasattr(candidate, 'safety_ratings'):
                    high_risk_count = sum(
                        1 for r in candidate.safety_ratings
                        if hasattr(r, 'probability') and 
                        str(r.probability) in ['HIGH', 'MEDIUM']
                    )
                    if high_risk_count > 0:
                        base_confidence -= 0.1 * high_risk_count
        except Exception:
            pass
        
        # Check for hedging language
        text = response.text.lower() if response.text else ""
        hedging_phrases = [
            "i'm not sure", "i think", "might be", "could be",
            "possibly", "perhaps", "uncertain", "don't know",
            "i cannot", "i can't"
        ]
        hedge_count = sum(1 for phrase in hedging_phrases if phrase in text)
        base_confidence -= 0.05 * hedge_count
        
        # Very short responses may indicate uncertainty
        if len(text) < 50:
            base_confidence -= 0.1
        
        # Clamp to [0.1, 0.99]
        return max(0.1, min(0.99, base_confidence))
    
    def _mock_response(
        self,
        request_id: str,
        prompt: str,
        start_time: float
    ) -> LLMResponse:
        """Generate mock response for testing."""
        import random
        
        # Simulate some latency
        time.sleep(random.uniform(0.1, 0.3))
        
        mock_responses = [
            ("Based on current market trends, I recommend the iPhone 15 Pro.", 0.85),
            ("The Samsung Galaxy S24 Ultra offers excellent value.", 0.82),
            ("I'm not entirely sure, but the Pixel 8 might be a good choice.", 0.65),
            ("The best option would be the OnePlus 12 for your needs.", 0.78),
        ]
        
        text, confidence = random.choice(mock_responses)
        
        # Occasionally simulate a hallucination (wrong but confident)
        if random.random() < 0.15:
            text = "The Samsung Galaxy Z99 is the best phone in 2025."
            confidence = 0.88  # High confidence but wrong!
        
        return LLMResponse(
            request_id=request_id,
            text=text,
            confidence=confidence,
            latency_ms=(time.time() - start_time) * 1000,
            prompt_tokens=len(prompt.split()),
            completion_tokens=len(text.split()),
            model=f"{self.model_name}-mock",
            finish_reason="stop"
        )


# Global client instance
_client: Optional[GeminiClient] = None


def get_gemini_client(model_name: str = "gemini-1.5-flash") -> GeminiClient:
    """Get or create global Gemini client."""
    global _client
    if _client is None:
        _client = GeminiClient(model_name=model_name)
    return _client



