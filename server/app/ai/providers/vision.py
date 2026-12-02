from __future__ import annotations

import asyncio
import base64
import json
import time
from pathlib import Path
from typing import Any, Protocol

import httpx

from app.ai.cinematography.analyzer import analyze_image, sequence_similarity
from app.core.config import settings
from app.core.exceptions import ProviderUnavailableError, ValidationError
from app.schemas.analysis import PanelAnalysis, SequenceContinuity
from app.utils import clamp

PROMPT_PATH = Path(__file__).resolve().parent.parent / "prompts" / "cinematic_analysis_v1.txt"


def load_prompt() -> str:
    return PROMPT_PATH.read_text(encoding="utf-8")


class AIProvider(Protocol):
    id: str
    model_id: str

    async def analyze_panel(self, image: bytes, context: dict[str, Any]) -> PanelAnalysis: ...
    async def analyze_sequence(
        self, panels: list[bytes], context: dict[str, Any]
    ) -> SequenceContinuity: ...
    async def health(self) -> bool: ...


class RuleBasedProvider:
    id = "rule_based"
    model_id = "kineframe-cv-v1"

    async def analyze_panel(self, image: bytes, context: dict[str, Any]) -> PanelAnalysis:
        return await asyncio.to_thread(
            analyze_image,
            image,
            panel_id=str(context.get("panel_id", "panel")),
            pacing=str(context.get("pacing", "cinematic")),
            order=int(context.get("order", 0)),
            total=int(context.get("total", 1)),
            annotations=list(context.get("annotations", [])),
            target_duration_seconds=context.get("target_duration_seconds"),
        )

    async def analyze_sequence(
        self, panels: list[bytes], context: dict[str, Any]
    ) -> SequenceContinuity:
        if len(panels) < 2:
            return SequenceContinuity(
                scene_change_probability=0.0,
                visual_similarity=1.0,
                suggested_transition="cut",
                notes=["Single panel sequence"],
            )
        similarities = [
            await asyncio.to_thread(sequence_similarity, panels[i], panels[i + 1])
            for i in range(len(panels) - 1)
        ]
        average = sum(similarities) / len(similarities)
        scene_change = clamp(1.0 - average)
        notes = []
        if scene_change > 0.6:
            notes.append("Large visual change detected between consecutive panels.")
        if average > 0.85:
            notes.append("Consecutive panels are visually very similar.")
        return SequenceContinuity(
            scene_change_probability=round(scene_change, 3),
            visual_similarity=round(average, 3),
            suggested_transition="cross_dissolve" if scene_change > 0.6 else "cut",
            notes=notes,
        )

    async def health(self) -> bool:
        return True


class LocalVisionProvider:
    id = "local"
    model_id = ""

    def __init__(self, model_id: str | None = None) -> None:
        self.model_id = model_id or settings.ai_model_id
        self._processor = None
        self._model = None
        self._lock = asyncio.Lock()

    async def _load(self) -> None:
        async with self._lock:
            if self._model is not None:
                return
            try:
                import torch  # noqa: F401
                from transformers import AutoProcessor

                try:
                    from transformers import AutoModelForVision2Seq as ModelClass
                except ImportError:  # pragma: no cover
                    from transformers import AutoModelForImageTextToText as ModelClass

                import torch

                device = settings.ai_device
                if device == "auto":
                    device = "cuda" if torch.cuda.is_available() else "cpu"
                self._processor = await asyncio.to_thread(
                    AutoProcessor.from_pretrained, self.model_id
                )
                self._model = await asyncio.to_thread(
                    ModelClass.from_pretrained,
                    self.model_id,
                    torch_dtype=torch.float32 if device == "cpu" else torch.bfloat16,
                    device_map=device,
                )
            except Exception as exc:  # noqa: BLE001
                raise ProviderUnavailableError(
                    f"Local vision model could not be loaded: {exc}"
                ) from exc

    async def analyze_panel(self, image: bytes, context: dict[str, Any]) -> PanelAnalysis:
        await self._load()
        try:
            import torch
            from PIL import Image
            import io

            pil = Image.open(io.BytesIO(image)).convert("RGB")
            messages = [
                {"role": "system", "content": load_prompt()},
                {
                    "role": "user",
                    "content": [
                        {"type": "image"},
                        {
                            "type": "text",
                            "text": json.dumps(
                                {
                                    "panel_id": context.get("panel_id"),
                                    "pacing": context.get("pacing", "cinematic"),
                                    "storyboard_annotations": context.get("annotations", []),
                                }
                            ),
                        },
                    ],
                },
            ]
            prompt = self._processor.apply_chat_template(
                messages, add_generation_prompt=True, tokenize=False
            )
            inputs = self._processor(text=prompt, images=[pil], return_tensors="pt")
            inputs = {key: value.to(self._model.device) for key, value in inputs.items()}
            with torch.inference_mode():
                output = self._model.generate(**inputs, max_new_tokens=700, do_sample=False)
            generated = self._processor.batch_decode(
                output[:, inputs["input_ids"].shape[1] :], skip_special_tokens=True
            )[0]
            payload = _parse_json(generated)
            payload.setdefault("panel_id", str(context.get("panel_id", "panel")))
            payload["provider"] = self.id
            payload["model_id"] = self.model_id
            payload["prompt_version"] = settings.ai_prompt_version
            return PanelAnalysis.model_validate(payload)
        except ValidationError:
            raise
        except Exception as exc:  # noqa: BLE001
            raise ValidationError(f"Invalid local vision output: {exc}") from exc

    async def analyze_sequence(
        self, panels: list[bytes], context: dict[str, Any]
    ) -> SequenceContinuity:
        return await RuleBasedProvider().analyze_sequence(panels, context)

    async def health(self) -> bool:
        try:
            import importlib.util

            return importlib.util.find_spec("transformers") is not None and (
                importlib.util.find_spec("torch") is not None
            )
        except Exception:  # noqa: BLE001
            return False


class CloudVisionProvider:
    id = "cloud"
    model_id = ""

    def __init__(self) -> None:
        self.model_id = settings.ai_model_name or "gpt-4o-mini"

    def _enabled(self, context: dict[str, Any]) -> bool:
        return bool(
            settings.ai_api_key
            and settings.ai_remote_processing_enabled
            and context.get("consent_remote_processing")
        )

    async def analyze_panel(self, image: bytes, context: dict[str, Any]) -> PanelAnalysis:
        if not settings.ai_api_key:
            raise ProviderUnavailableError("Cloud AI is not configured (AI_API_KEY missing)")
        if not settings.ai_remote_processing_enabled:
            raise ProviderUnavailableError("Remote artwork processing is disabled by configuration")
        if not context.get("consent_remote_processing"):
            raise ProviderUnavailableError(
                "Explicit consent is required before sending artwork to a remote provider"
            )
        data_url = "data:image/png;base64," + base64.b64encode(image).decode()
        body = {
            "model": self.model_id,
            "temperature": 0,
            "response_format": {"type": "json_object"},
            "messages": [
                {"role": "system", "content": load_prompt()},
                {
                    "role": "user",
                    "content": [
                        {"type": "text", "text": "Analyze this storyboard panel."},
                        {"type": "image_url", "image_url": {"url": data_url}},
                    ],
                },
            ],
        }
        started = time.perf_counter()
        try:
            async with httpx.AsyncClient(timeout=settings.ai_timeout_seconds) as client:
                response = await client.post(
                    f"{settings.ai_api_base.rstrip('/')}/chat/completions",
                    headers={"Authorization": f"Bearer {settings.ai_api_key}"},
                    json=body,
                )
                response.raise_for_status()
                content = response.json()["choices"][0]["message"]["content"]
        except Exception as exc:  # noqa: BLE001
            raise ProviderUnavailableError(f"Cloud vision request failed: {exc}") from exc
        payload = _parse_json(content)
        payload.setdefault("panel_id", str(context.get("panel_id", "panel")))
        payload["provider"] = self.id
        payload["model_id"] = self.model_id
        payload["prompt_version"] = settings.ai_prompt_version
        payload["semantic_confidence"] = payload.get("semantic_confidence", 0.5)
        try:
            result = PanelAnalysis.model_validate(payload)
        except Exception as exc:  # noqa: BLE001
            raise ValidationError(f"Cloud vision returned invalid structured output: {exc}") from exc
        result.provider = self.id
        result.model_id = self.model_id
        _ = time.perf_counter() - started
        return result

    async def analyze_sequence(
        self, panels: list[bytes], context: dict[str, Any]
    ) -> SequenceContinuity:
        return await RuleBasedProvider().analyze_sequence(panels, context)

    async def health(self) -> bool:
        return bool(settings.ai_api_key and settings.ai_remote_processing_enabled)


def _parse_json(text: str) -> dict[str, Any]:
    text = (text or "").strip()
    if text.startswith("```"):
        text = text.strip("`")
        if text.lower().startswith("json"):
            text = text[4:]
    start = text.find("{")
    end = text.rfind("}")
    if start == -1 or end == -1 or end <= start:
        raise ValidationError("AI response did not contain valid JSON")
    try:
        payload = json.loads(text[start : end + 1])
    except json.JSONDecodeError as exc:
        raise ValidationError(f"AI response contained malformed JSON: {exc}") from exc
    if not isinstance(payload, dict):
        raise ValidationError("AI response must be a JSON object")
    return payload


def provider_status() -> list[dict[str, Any]]:
    import importlib.util

    local_available = (
        importlib.util.find_spec("transformers") is not None
        and importlib.util.find_spec("torch") is not None
    )
    return [
        {
            "id": "rule_based",
            "name": "Rule-based CV",
            "mode": "rule_based",
            "available": True,
            "requires_credentials": False,
            "requires_consent": False,
            "description": "OpenCV/Pillow geometric detection and cinematic heuristics. CPU-only.",
            "model_id": "kineframe-cv-v1",
        },
        {
            "id": "local",
            "name": "Local vision-language model",
            "mode": "local",
            "available": local_available,
            "requires_credentials": False,
            "requires_consent": True,
            "description": "Optional Hugging Face multimodal model loaded lazily. Requires local-ai extras.",
            "model_id": settings.ai_model_id,
        },
        {
            "id": "cloud",
            "name": "Cloud vision provider",
            "mode": "cloud",
            "available": bool(settings.ai_api_key and settings.ai_remote_processing_enabled),
            "requires_credentials": True,
            "requires_consent": True,
            "description": "Optional OpenAI-compatible vision API. Explicit consent per request.",
            "model_id": settings.ai_model_name or "gpt-4o-mini",
        },
    ]


def get_provider(provider_id: str | None = None) -> AIProvider:
    selected = provider_id or settings.ai_provider
    if selected == "local":
        return LocalVisionProvider()
    if selected == "cloud":
        return CloudVisionProvider()
    return RuleBasedProvider()
