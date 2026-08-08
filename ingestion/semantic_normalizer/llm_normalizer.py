"""
LLM Semantic Normalizer.

Uses LM Studio (Qwen2.5-3B-Instruct-GGUF at http://127.0.0.1:1234)
to perform semantic normalization on records that cannot be fully
resolved by the rule engine.

Responsibilities:
- Medical terminology expansion
- Diagnosis normalization
- Medication standardization
- Physician note summarization
- Clinical summary generation
- Strict JSON-only output

Results are cached (LRU) by input hash to avoid redundant LLM calls.
"""

import hashlib
import json
import time
from collections import OrderedDict
from typing import Any, Dict, List, Optional

import requests

from ingestion.config.ingestion_config import (
    LM_STUDIO_BASE_URL,
    LM_STUDIO_MAX_TOKENS,
    LM_STUDIO_MODEL,
    LM_STUDIO_TEMPERATURE,
    LM_STUDIO_TIMEOUT,
    LLM_CACHE_MAX_SIZE,
)
from ingestion.pipeline_logging.pipeline_logger import get_pipeline_logger, log_event

logger = get_pipeline_logger("ingestion.semantic_normalizer")


# ---------------------------------------------------------------------------
# Prompt Templates
# ---------------------------------------------------------------------------

NORMALIZATION_SYSTEM_PROMPT = """You are a medical data normalization engine. Your ONLY job is to:
1. Expand all medical abbreviations to their full forms
2. Normalize diagnosis names to standard medical terminology
3. Normalize medication names to standard drug names
4. Standardize symptom descriptions
5. Generate a concise clinical summary from the available data
6. Merge semantically equivalent fields

You MUST return ONLY valid JSON. No markdown. No explanations. No extra text.
Return the patient record in the exact schema provided."""

NORMALIZATION_USER_PROMPT_TEMPLATE = """Normalize this partially processed patient record into the canonical schema.

CURRENT RECORD (partially normalized):
{record_json}

ISSUES TO FIX:
{issues}

REQUIRED OUTPUT SCHEMA:
{{
    "patient_id": "string",
    "patient_name": "string",
    "age": number_or_null,
    "gender": "Male|Female|Non-binary|Other|Unknown",
    "date_of_birth": "YYYY-MM-DD or null",
    "diagnosis": ["list of standardized diagnosis strings"],
    "symptoms": ["list of standardized symptom strings"],
    "medications": [
        {{"name": "standard drug name", "dosage": "dose", "frequency": "schedule", "route": "route"}}
    ],
    "allergies": ["list of allergen strings"],
    "laboratory_results": [
        {{"test_name": "standard test name", "value": "result", "unit": "unit", "reference_range": "range", "date": "YYYY-MM-DD", "status": "normal|abnormal|critical"}}
    ],
    "vital_signs": [
        {{"type": "vital type", "value": "measurement", "unit": "unit", "date": "YYYY-MM-DD or null"}}
    ],
    "physician_notes": ["list of cleaned, expanded note strings"],
    "clinical_summary": "A concise 2-3 sentence clinical summary of this patient",
    "treatment_plan": "Current treatment plan summary or empty string",
    "department": "department name",
    "encounter_history": [
        {{"date": "YYYY-MM-DD", "type": "encounter type", "department": "dept", "physician": "doctor name", "reason": "reason", "notes": "notes"}}
    ]
}}

RETURN ONLY THE JSON OBJECT. NO MARKDOWN. NO EXPLANATION."""


# ---------------------------------------------------------------------------
# LRU Cache
# ---------------------------------------------------------------------------

class LRUCache:
    """Simple LRU cache using OrderedDict."""

    def __init__(self, max_size: int = 500):
        self._cache: OrderedDict = OrderedDict()
        self._max_size = max_size
        self.hits = 0
        self.misses = 0

    def get(self, key: str) -> Optional[Dict]:
        if key in self._cache:
            self._cache.move_to_end(key)
            self.hits += 1
            return self._cache[key]
        self.misses += 1
        return None

    def put(self, key: str, value: Dict) -> None:
        if key in self._cache:
            self._cache.move_to_end(key)
        self._cache[key] = value
        if len(self._cache) > self._max_size:
            self._cache.popitem(last=False)

    @property
    def size(self) -> int:
        return len(self._cache)


# ---------------------------------------------------------------------------
# LLM Normalizer
# ---------------------------------------------------------------------------

class LLMNormalizer:
    """
    Semantic normalizer using LM Studio's OpenAI-compatible API.

    Sends partially normalized records to the LLM for semantic enrichment
    and returns strict JSON results.
    """

    def __init__(
        self,
        base_url: str = LM_STUDIO_BASE_URL,
        model: str = LM_STUDIO_MODEL,
        timeout: int = LM_STUDIO_TIMEOUT,
        max_tokens: int = LM_STUDIO_MAX_TOKENS,
        temperature: float = LM_STUDIO_TEMPERATURE,
        cache_max_size: int = LLM_CACHE_MAX_SIZE,
    ):
        self.base_url = base_url.rstrip("/")
        self.model = model
        self.timeout = timeout
        self.max_tokens = max_tokens
        self.temperature = temperature
        self._cache = LRUCache(max_size=cache_max_size)
        self._call_count = 0
        self._error_count = 0

    def _compute_cache_key(self, record: Dict[str, Any]) -> str:
        """Compute a hash key for caching based on clinical content."""
        # Only hash clinically relevant fields (not metadata)
        relevant = {
            k: v for k, v in record.items()
            if k not in ("metadata", "hospital_id", "hospital_name")
        }
        raw = json.dumps(relevant, sort_keys=True, default=str)
        return hashlib.sha256(raw.encode()).hexdigest()[:24]

    def _call_lm_studio(
        self,
        system_prompt: str,
        user_prompt: str,
    ) -> Optional[str]:
        """Make a chat completion request to LM Studio."""
        url = f"{self.base_url}/chat/completions"
        payload = {
            "model": self.model,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            "max_tokens": self.max_tokens,
            "temperature": self.temperature,
            "stream": False,
        }

        try:
            response = requests.post(
                url,
                json=payload,
                timeout=self.timeout,
                headers={"Content-Type": "application/json"},
            )
            response.raise_for_status()
            data = response.json()
            content = data["choices"][0]["message"]["content"]
            return content.strip()
        except requests.exceptions.Timeout:
            log_event(logger, "llm_timeout", "LM Studio request timed out",
                      stage="semantic_normalizer", error="timeout")
            return None
        except requests.exceptions.ConnectionError:
            log_event(logger, "llm_connection_error",
                      "Cannot connect to LM Studio — is it running?",
                      stage="semantic_normalizer", error="connection_refused")
            return None
        except Exception as e:
            log_event(logger, "llm_error", f"LM Studio error: {e}",
                      stage="semantic_normalizer", error=str(e))
            return None

    def _parse_json_response(self, raw_response: str) -> Optional[Dict[str, Any]]:
        """Parse the LLM response, stripping any markdown artifacts."""
        if not raw_response:
            return None

        text = raw_response.strip()

        # Remove markdown code fences if present
        if text.startswith("```"):
            lines = text.split("\n")
            # Remove first and last lines (fences)
            if lines[0].startswith("```"):
                lines = lines[1:]
            if lines and lines[-1].strip() == "```":
                lines = lines[:-1]
            text = "\n".join(lines).strip()

        # Try to find JSON object in the text
        start = text.find("{")
        end = text.rfind("}") + 1
        if start >= 0 and end > start:
            text = text[start:end]

        try:
            return json.loads(text)
        except json.JSONDecodeError as e:
            log_event(logger, "llm_json_parse_error",
                      f"Failed to parse LLM response as JSON: {e}",
                      stage="semantic_normalizer", error=str(e))
            return None

    def normalize(
        self,
        record: Dict[str, Any],
        issues: List[str],
    ) -> Optional[Dict[str, Any]]:
        """
        Semantically normalize a partially processed record.

        Args:
            record: A canonical patient record with gaps.
            issues: List of issues identified by the decision engine.

        Returns:
            An enriched canonical patient record, or None on failure.
        """
        # Check cache first
        cache_key = self._compute_cache_key(record)
        cached = self._cache.get(cache_key)
        if cached is not None:
            log_event(logger, "llm_cache_hit",
                      f"Cache hit for record {record.get('patient_id', 'UNKNOWN')}",
                      patient_id=record.get("patient_id"),
                      stage="semantic_normalizer")
            return cached

        # Prepare the prompt
        # Only send relevant fields (not full metadata)
        record_for_prompt = {k: v for k, v in record.items() if k != "metadata"}
        record_json = json.dumps(record_for_prompt, indent=2, default=str)
        issues_text = "\n".join(f"- {issue}" for issue in issues)

        user_prompt = NORMALIZATION_USER_PROMPT_TEMPLATE.format(
            record_json=record_json,
            issues=issues_text,
        )

        # Call LM Studio
        start_time = time.time()
        self._call_count += 1

        raw_response = self._call_lm_studio(
            NORMALIZATION_SYSTEM_PROMPT,
            user_prompt,
        )

        duration_ms = (time.time() - start_time) * 1000

        if raw_response is None:
            self._error_count += 1
            log_event(logger, "llm_normalization_failed",
                      f"LLM normalization failed for {record.get('patient_id', 'UNKNOWN')}",
                      patient_id=record.get("patient_id"),
                      duration_ms=duration_ms,
                      stage="semantic_normalizer")
            return None

        # Parse the response
        enriched = self._parse_json_response(raw_response)
        if enriched is None:
            self._error_count += 1
            return None

        # Merge: LLM output overrides empty fields in the original
        merged = dict(record)
        for key, value in enriched.items():
            if key == "metadata":
                continue
            # Only override if the LLM provided a non-empty value
            if value and (not merged.get(key) or
                         (isinstance(merged.get(key), list) and len(merged.get(key, [])) == 0) or
                         (isinstance(merged.get(key), str) and not merged.get(key))):
                merged[key] = value
            # Special: always take clinical_summary and treatment_plan from LLM
            if key in ("clinical_summary", "treatment_plan") and value:
                merged[key] = value

        # Update metadata
        merged["metadata"]["normalization_method"] = "hybrid"

        # Cache the result
        self._cache.put(cache_key, merged)

        log_event(logger, "llm_normalization_success",
                  f"LLM normalization completed for {record.get('patient_id', 'UNKNOWN')}",
                  patient_id=record.get("patient_id"),
                  duration_ms=duration_ms,
                  stage="semantic_normalizer")

        return merged

    @property
    def stats(self) -> Dict[str, Any]:
        """Return normalizer statistics."""
        return {
            "total_calls": self._call_count,
            "errors": self._error_count,
            "cache_size": self._cache.size,
            "cache_hits": self._cache.hits,
            "cache_misses": self._cache.misses,
        }
