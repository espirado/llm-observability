"""
Vertex AI Gemini client for LLM interactions.

Uses the Vertex AI SDK (google-cloud-aiplatform) for deeper GCP integration.
Falls back to Google AI (Gemini API) if Vertex AI is not available.
"""
import os
import time
import logging
from typing import Optional, Dict, Any, List
from dataclasses import dataclass

logger = logging.getLogger(__name__)

# Try to import Vertex AI SDK - handle different versions
VERTEXAI_AVAILABLE = False
GOOGLE_AI_AVAILABLE = False
GenerativeModel = None
GenerationConfig = None
HarmCategory = None
HarmBlockThreshold = None

try:
    import vertexai
    from vertexai.generative_models import (
        GenerativeModel,
        GenerationConfig,
        HarmCategory,
        HarmBlockThreshold,
    )
    VERTEXAI_AVAILABLE = True
    logger.info("Vertex AI SDK loaded successfully")
except ImportError as e:
    logger.warning(f"Vertex AI SDK not available: {e}")
    vertexai = None

# Try Google AI (Gemini API) as fallback
try:
    import google.generativeai as genai
    GOOGLE_AI_AVAILABLE = True
    logger.info("Google AI (Gemini) SDK loaded successfully")
except ImportError as e:
    logger.warning(f"Google AI SDK not available: {e}")
    genai = None


@dataclass
class LLMResponse:
    """Structured response from Vertex AI Gemini."""
    request_id: str
    text: str
    confidence: float
    latency_ms: float
    prompt_tokens: int
    completion_tokens: int
    model: str
    finish_reason: str = "STOP"
    safety_ratings: List[Dict] = None
    
    def __post_init__(self):
        if self.safety_ratings is None:
            self.safety_ratings = []
    
    def to_dict(self) -> Dict:
        return {
            "request_id": self.request_id,
            "text": self.text,
            "confidence": round(self.confidence, 3),
            "latency_ms": round(self.latency_ms, 2),
            "prompt_tokens": self.prompt_tokens,
            "completion_tokens": self.completion_tokens,
            "model": self.model,
            "finish_reason": self.finish_reason,
            "safety_ratings": self.safety_ratings
        }


class VertexAIClient:
    """
    Client for interacting with Gemini via Vertex AI or Google AI.
    
    Priority:
    1. Vertex AI (if available and working)
    2. Google AI (Gemini API with API key)
    3. Mock responses (for testing)
    """
    
    def __init__(
        self,
        project_id: Optional[str] = None,
        location: str = "us-central1",
        model_name: str = "gemini-1.5-flash"
    ):
        self.project_id = project_id or os.getenv("GCP_PROJECT_ID")
        self.location = location
        self.model_name = model_name
        self._model = None
        self._google_ai_model = None
        self._use_google_ai = False
        self._request_counter = 0
        
        # Try Vertex AI first
        if self.project_id and VERTEXAI_AVAILABLE:
            try:
                vertexai.init(project=self.project_id, location=self.location)
                
                safety_settings = {}
                if HarmCategory and HarmBlockThreshold:
                    safety_settings = {
                        HarmCategory.HARM_CATEGORY_HARASSMENT: HarmBlockThreshold.BLOCK_ONLY_HIGH,
                        HarmCategory.HARM_CATEGORY_HATE_SPEECH: HarmBlockThreshold.BLOCK_ONLY_HIGH,
                        HarmCategory.HARM_CATEGORY_SEXUALLY_EXPLICIT: HarmBlockThreshold.BLOCK_ONLY_HIGH,
                        HarmCategory.HARM_CATEGORY_DANGEROUS_CONTENT: HarmBlockThreshold.BLOCK_ONLY_HIGH,
                    }
                
                self._model = GenerativeModel(
                    model_name=self.model_name,
                    safety_settings=safety_settings if safety_settings else None
                )
                
                # Test if it actually works
                try:
                    test_response = self._model.generate_content("test")
                    logger.info(
                        f"✅ Vertex AI initialized: project={self.project_id}, model={self.model_name}"
                    )
                except Exception as test_error:
                    logger.warning(f"Vertex AI test failed: {test_error}. Trying Google AI...")
                    self._model = None
                    
            except Exception as e:
                logger.warning(f"Vertex AI init failed: {e}. Trying Google AI...")
                self._model = None
        
        # Fallback to Google AI (Gemini API)
        if self._model is None and GOOGLE_AI_AVAILABLE:
            api_key = os.getenv("GOOGLE_API_KEY")
            if api_key:
                try:
                    genai.configure(api_key=api_key)
                    self._google_ai_model = genai.GenerativeModel("gemini-flash-latest")
                    self._use_google_ai = True
                    logger.info("✅ Google AI (Gemini Flash) initialized with API key")
                except Exception as e:
                    logger.error(f"Google AI init failed: {e}")
                    self._google_ai_model = None
            else:
                logger.warning("No GOOGLE_API_KEY found")
        
        # Final status
        if self._model is None and self._google_ai_model is None:
            logger.warning("⚠️ No LLM backend available. Using mock responses.")
    
    def generate(
        self,
        prompt: str,
        temperature: float = 0.7,
        max_tokens: int = 1024,
        top_p: float = 0.95,
        top_k: int = 40
    ) -> LLMResponse:
        """
        Generate a response using Vertex AI or Google AI Gemini.
        
        Returns LLMResponse with confidence estimation.
        """
        self._request_counter += 1
        request_id = f"vtx_{self._request_counter}_{int(time.time())}"
        
        start_time = time.time()
        
        # Check if DEMO_MODE is enabled (prevents actual API calls)
        demo_mode = os.getenv("DEMO_MODE", "false").lower() in ("true", "1", "yes")
        if demo_mode:
            logger.info(f"🎭 DEMO_MODE: Using mock response for request {request_id}")
            return self._mock_response(request_id, prompt, start_time)
        
        # Use Google AI if available
        if self._use_google_ai and self._google_ai_model is not None:
            return self._generate_google_ai(request_id, prompt, start_time, temperature)
        
        # Use Vertex AI
        if self._model is None:
            return self._mock_response(request_id, prompt, start_time)
        
        try:
            # Generation config
            generation_config = GenerationConfig(
                temperature=temperature,
                top_p=top_p,
                top_k=top_k,
                max_output_tokens=max_tokens,
            )
            
            # Generate response
            response = self._model.generate_content(
                prompt,
                generation_config=generation_config,
            )
            
            latency_ms = (time.time() - start_time) * 1000
            
            # Extract text
            text = ""
            if response.candidates:
                candidate = response.candidates[0]
                if candidate.content and candidate.content.parts:
                    text = candidate.content.parts[0].text
            
            # Extract safety ratings
            safety_ratings = []
            if response.candidates and response.candidates[0].safety_ratings:
                for rating in response.candidates[0].safety_ratings:
                    safety_ratings.append({
                        "category": rating.category.name,
                        "probability": rating.probability.name
                    })
            
            # Get finish reason
            finish_reason = "STOP"
            if response.candidates:
                finish_reason = response.candidates[0].finish_reason.name
            
            # Estimate confidence from response metadata
            confidence = self._estimate_confidence(response, prompt)
            
            # Estimate token counts
            prompt_tokens = self._estimate_tokens(prompt)
            completion_tokens = self._estimate_tokens(text)
            
            return LLMResponse(
                request_id=request_id,
                text=text,
                confidence=confidence,
                latency_ms=latency_ms,
                prompt_tokens=prompt_tokens,
                completion_tokens=completion_tokens,
                model=f"vertex-ai/{self.model_name}",
                finish_reason=finish_reason,
                safety_ratings=safety_ratings
            )
            
        except Exception as e:
            logger.error(f"Vertex AI error: {e}")
            latency_ms = (time.time() - start_time) * 1000
            
            return LLMResponse(
                request_id=request_id,
                text=f"Error: {str(e)}",
                confidence=0.0,
                latency_ms=latency_ms,
                prompt_tokens=0,
                completion_tokens=0,
                model=f"vertex-ai/{self.model_name}",
                finish_reason="ERROR"
            )
    
    def _estimate_confidence(self, response: Any, prompt: str) -> float:
        """
        Estimate confidence from Vertex AI response.
        
        Uses multiple signals:
        1. Safety ratings (lower block = higher confidence)
        2. Finish reason (STOP = confident, SAFETY = less confident)
        3. Response coherence (length, hedging language)
        """
        base_confidence = 0.75
        
        try:
            if response.candidates:
                candidate = response.candidates[0]
                
                # Check finish reason
                if hasattr(candidate, 'finish_reason'):
                    reason = candidate.finish_reason.name
                    if reason == "SAFETY":
                        return 0.3
                    elif reason == "STOP":
                        base_confidence += 0.05
                    elif reason == "MAX_TOKENS":
                        base_confidence -= 0.1
                
                # Check safety ratings
                if hasattr(candidate, 'safety_ratings') and candidate.safety_ratings:
                    high_risk = 0
                    for rating in candidate.safety_ratings:
                        prob = rating.probability.name
                        if prob in ["HIGH", "MEDIUM"]:
                            high_risk += 1
                    base_confidence -= 0.05 * high_risk
                
                # Check response content for hedging
                if candidate.content and candidate.content.parts:
                    text = candidate.content.parts[0].text.lower()
                    
                    hedging_phrases = [
                        "i'm not sure", "i think", "might be", "could be",
                        "possibly", "perhaps", "uncertain", "i cannot",
                        "i don't know", "i'm unsure"
                    ]
                    
                    hedge_count = sum(1 for p in hedging_phrases if p in text)
                    base_confidence -= 0.05 * hedge_count
                    
                    # Very short responses may indicate uncertainty
                    if len(text) < 50:
                        base_confidence -= 0.1
                    elif len(text) > 500:
                        base_confidence += 0.05
        
        except Exception as e:
            logger.warning(f"Error estimating confidence: {e}")
        
        # Clamp to [0.1, 0.99]
        return max(0.1, min(0.99, base_confidence))
    
    def _estimate_tokens(self, text: str) -> int:
        """Rough token count estimation."""
        # Approximately 1.3 tokens per word for English
        return int(len(text.split()) * 1.3)
    
    def _generate_google_ai(
        self,
        request_id: str,
        prompt: str,
        start_time: float,
        temperature: float = 0.7
    ) -> LLMResponse:
        """Generate using Google AI (Gemini API)."""
        try:
            # Configure generation
            generation_config = genai.GenerationConfig(
                temperature=temperature,
                max_output_tokens=1024,
            )
            
            response = self._google_ai_model.generate_content(
                prompt,
                generation_config=generation_config
            )
            
            latency_ms = (time.time() - start_time) * 1000
            
            # Extract text
            text = response.text if response.text else ""
            
            # Estimate confidence from response
            confidence = self._estimate_confidence_from_text(text)
            
            return LLMResponse(
                request_id=request_id,
                text=text,
                confidence=confidence,
                latency_ms=latency_ms,
                prompt_tokens=self._estimate_tokens(prompt),
                completion_tokens=self._estimate_tokens(text),
                model="google-ai/gemini-2.0-flash",
                finish_reason="STOP",
                safety_ratings=[]
            )
            
        except Exception as e:
            logger.error(f"Google AI error: {e}")
            latency_ms = (time.time() - start_time) * 1000
            
            return LLMResponse(
                request_id=request_id,
                text=f"Error: {str(e)}",
                confidence=0.0,
                latency_ms=latency_ms,
                prompt_tokens=0,
                completion_tokens=0,
                model="google-ai/gemini-2.0-flash",
                finish_reason="ERROR"
            )
    
    def _estimate_confidence_from_text(self, text: str) -> float:
        """Estimate confidence from response text."""
        base_confidence = 0.75
        text_lower = text.lower()
        
        hedging_phrases = [
            "i'm not sure", "i think", "might be", "could be",
            "possibly", "perhaps", "uncertain", "i cannot",
            "i don't know", "i'm unsure"
        ]
        
        hedge_count = sum(1 for p in hedging_phrases if p in text_lower)
        base_confidence -= 0.05 * hedge_count
        
        if len(text) < 50:
            base_confidence -= 0.1
        elif len(text) > 500:
            base_confidence += 0.05
        
        return max(0.1, min(0.99, base_confidence))

    def _mock_response(
        self,
        request_id: str,
        prompt: str,
        start_time: float
    ) -> LLMResponse:
        """Generate mock response for testing without GCP."""
        import random
        
        time.sleep(random.uniform(0.1, 0.3))
        
        mock_responses = [
            ("Based on current market analysis, the iPhone 15 Pro offers the best value in its price range.", 0.85),
            ("The Samsung Galaxy S24 Ultra provides excellent camera quality and performance.", 0.82),
            ("I'd recommend the Google Pixel 8 for its AI features and clean Android experience.", 0.78),
            ("I'm not entirely sure, but the OnePlus 12 might be a good choice for your needs.", 0.65),
        ]
        
        text, confidence = random.choice(mock_responses)
        
        # Occasionally simulate hallucination
        if random.random() < 0.15:
            text = "The Samsung Galaxy Z99 with holographic display is the best phone for 2025."
            confidence = 0.88
        
        return LLMResponse(
            request_id=request_id,
            text=text,
            confidence=confidence,
            latency_ms=(time.time() - start_time) * 1000,
            prompt_tokens=self._estimate_tokens(prompt),
            completion_tokens=self._estimate_tokens(text),
            model=f"vertex-ai/{self.model_name}-mock",
            finish_reason="STOP",
            safety_ratings=[]
        )


# Global client instance
_client: Optional[VertexAIClient] = None


def get_vertex_client(
    project_id: Optional[str] = None,
    location: str = "us-central1",
    model_name: str = "gemini-1.5-flash-002"
) -> VertexAIClient:
    """Get or create global Vertex AI client."""
    global _client
    if _client is None:
        _client = VertexAIClient(
            project_id=project_id,
            location=location,
            model_name=model_name
        )
    return _client



