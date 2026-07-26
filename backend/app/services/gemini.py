from __future__ import annotations

import base64
import json
import logging
import urllib.error
import urllib.request

from app.core.config import Settings

logger = logging.getLogger(__name__)


class GeminiAnalysisService:
    """
    Service to interact with the Google Gemini API to analyze event snapshots.
    """

    def __init__(self, settings: Settings) -> None:
        self.api_key = settings.gemini_api_key
        # Use gemini-1.5-flash as the default lightweight multimodal model
        self.endpoint = (
            "https://generativelanguage.googleapis.com/v1beta/models/"
            "gemini-1.5-flash:generateContent"
        )

    def analyze_snapshot(
        self,
        event_type: str,
        image_bytes: bytes,
        mime_type: str = "image/jpeg",
    ) -> str:
        """
        Send snapshot image to Gemini for descriptive enrichment and verification.
        """
        if not self.api_key:
            logger.info("Gemini API key not configured. Skipping snapshot analysis.")
            return f"Operational alert: {event_type} detected."

        url = f"{self.endpoint}?key={self.api_key}"
        base64_image = base64.b64encode(image_bytes).decode("utf-8")

        prompt = (
            f"Analyze this snapshot representing a detected safety/security event "
            f"of type: {event_type}. "
            "Provide a concise, 1-2 sentence description of the action, "
            "subject, or environment visible. "
            "Do not include any student/person names or sensitive identifiers. "
            "Just describe what is happening."
        )

        payload = {
            "contents": [
                {
                    "parts": [
                        {"text": prompt},
                        {
                            "inlineData": {
                                "mimeType": mime_type,
                                "data": base64_image,
                            }
                        },
                    ]
                }
            ]
        }

        try:
            req = urllib.request.Request(
                url,
                data=json.dumps(payload).encode("utf-8"),
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            with urllib.request.urlopen(req, timeout=10.0) as response:
                res_body = response.read().decode("utf-8")
                res_data = json.loads(res_body)

                # Extract text output from response structure
                candidates = res_data.get("candidates", [])
                if candidates:
                    parts = candidates[0].get("content", {}).get("parts", [])
                    if parts:
                        text_output = parts[0].get("text", "")
                        return str(text_output).strip()

                return f"Operational alert: {event_type} detected."

        except urllib.error.URLError as exc:
            logger.error(f"Gemini API request failed: {str(exc)}")
            return f"Operational alert: {event_type} detected (API connection error)."
        except Exception as exc:
            logger.error(f"Failed to parse Gemini API response: {str(exc)}")
            return f"Operational alert: {event_type} detected."


_instance: GeminiAnalysisService | None = None


def get_gemini_service(settings: Settings) -> GeminiAnalysisService:
    """Retrieve or initialize the global Gemini service instance."""
    global _instance
    if _instance is None:
        _instance = GeminiAnalysisService(settings)
    return _instance
