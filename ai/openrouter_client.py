# ─────────────────────────────────────────────────────────────────────────────
#  ai/openrouter_client.py  —  OpenRouter API wrapper (Fixed)
#
#  Bug fixes:
#  1. system prompt must go INSIDE messages array for OpenRouter (not top-level)
#  2. Added full error body printing so you can see the real error reason
#  3. Strips <think>...</think> blocks (Qwen3 adds these before JSON)
#  4. Better JSON extraction fallback
# ─────────────────────────────────────────────────────────────────────────────
import re
import requests
import json
import time
from typing import Optional
from config.settings import (
    OPENROUTER_API_KEY, OPENROUTER_BASE_URL, MODEL_NAME,
    MAX_TOKENS, TEMPERATURE
)
from ai.prompts import SYSTEM_PROMPT


class OpenRouterClient:

    def __init__(self, api_key: Optional[str] = None, base_url: Optional[str] = None, model: Optional[str] = None):
        import config.settings as s
        self.api_key  = api_key or s.OPENROUTER_API_KEY
        self.base_url = base_url or s.OPENROUTER_BASE_URL
        self.model    = model or s.MODEL_NAME
        self.headers  = {
            "Authorization":  f"Bearer {self.api_key}",
            "Content-Type":   "application/json",
            "HTTP-Referer":   "https://tdd-generator.local",
            "X-Title":        "Boomi TDD Generator",
        }

    def call(self, prompt: str, system: Optional[str] = None, retries: int = 3) -> str:
        """Single API call — returns response text."""
        sys_prompt = system or SYSTEM_PROMPT

        # ✅ FIX: OpenRouter requires system prompt INSIDE messages array
        messages = [
            {"role": "system", "content": sys_prompt},
            {"role": "user",   "content": prompt},
        ]

        payload = {
            "model":       self.model,
            "messages":    messages,
            "max_tokens":  MAX_TOKENS,
            "temperature": TEMPERATURE,
        }

        for attempt in range(retries):
            try:
                resp = requests.post(
                    self.base_url,
                    headers=self.headers,
                    data=json.dumps(payload),
                    timeout=180
                )

                # ✅ FIX: Print full error body so you can see the real reason
                if not resp.ok:
                    print(f"    ✗ HTTP {resp.status_code}: {resp.text[:300]}")
                    if resp.status_code == 404:
                        print(f"    → Model '{self.model}' not found on OpenRouter.")
                        print(f"    → Check exact string at: https://openrouter.ai/models")
                        return ""
                    if resp.status_code == 429:
                        wait = 2 ** (attempt + 1)
                        print(f"    ⚠ Rate limited. Waiting {wait}s...")
                        time.sleep(wait)
                        continue
                    if resp.status_code in (401, 403):
                        print(f"    → Invalid or expired API key.")
                        return ""
                    resp.raise_for_status()

                data    = resp.json()
                content = data["choices"][0]["message"]["content"]
                if not content:
                    return ""

                # ✅ Strip both <think>...</think> and <thought>...</thought> blocks (Qwen3 / DeepSeek / Gemma 4 adds these)
                content = re.sub(r"<(think|thought)>.*?</\1>", "", content, flags=re.DOTALL).strip()
                return content

            except requests.exceptions.Timeout:
                print(f"    ⚠ Timeout on attempt {attempt+1}/{retries}, retrying...")
                time.sleep(2 ** attempt)
            except Exception as e:
                print(f"    ✗ API call failed: {e}")
                if attempt == retries - 1:
                    return ""
                time.sleep(2)

        return ""

    def call_json(self, prompt: str) -> list | dict:
        """Call model expecting JSON. Strips fences and think blocks."""
        full_prompt = (
            prompt +
            "\n\nCRITICAL: Return ONLY valid JSON. "
            "No markdown, no backticks, no explanation, no <think> tags. "
            "Start your response with [ or { directly."
        )
        raw = self.call(full_prompt)
        if not raw:
            return []
        raw = self._clean_json(raw)
        try:
            return json.loads(raw)
        except json.JSONDecodeError:
            for start_ch, end_ch in [("[", "]"), ("{", "}")]:
                start = raw.find(start_ch)
                end   = raw.rfind(end_ch) + 1
                if start >= 0 and end > start:
                    try:
                        return json.loads(raw[start:end])
                    except Exception:
                        pass
            print(f"    ⚠ Could not parse JSON. Raw preview: {raw[:200]}")
            return []

    @staticmethod
    def _clean_json(text: str) -> str:
        text = text.strip()
        text = re.sub(r"<(think|thought)>.*?</\1>", "", text, flags=re.DOTALL).strip()
        text = re.sub(r"^```[a-z]*\n?", "", text)
        text = re.sub(r"\n?```$", "", text)
        return text.strip()

    def test_connection(self) -> bool:
        """Quick test — run this first to verify your key + model string."""
        print(f"\n  Testing connection...")
        print(f"  Model:   {self.model}")
        print(f"  API Key: {self.api_key[:12]}...{self.api_key[-4:]}")
        result = self.call("Say the word OK and nothing else.", retries=1)
        if result:
            print(f"  ✓ Connection OK! Response: {result[:50]}")
            return True
        else:
            print(f"  ✗ Connection FAILED. Check model string and API key.")
            return False
