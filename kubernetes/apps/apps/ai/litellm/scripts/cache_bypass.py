import json
from typing import Literal

from litellm.integrations.custom_logger import CustomLogger
from litellm.proxy.proxy_server import DualCache, UserAPIKeyAuth

CODEX_ROUTES = {"cloud/codex-auto", "cloud/codex-tools"}
OLLAMA_ROUTES = {"cloud/ollama-auto", "cloud/ollama-tools"}
AUTO_ROUTES = CODEX_ROUTES | OLLAMA_ROUTES | {"cloud/glm-auto", "cloud/glm-tools"}
AUTO_EFFORT_MARKER = "_auto_router_manages_effort"


def _has_response_state(data):
    if data.get("previous_response_id") or data.get("conversation"):
        return True
    items = data.get("input")
    if not isinstance(items, list):
        return False
    for item in items:
        if not isinstance(item, dict):
            continue
        if item.get("encrypted_content") or item.get("type") == "item_reference":
            return True
        content = item.get("content")
        if isinstance(content, list) and any(
            isinstance(part, dict) and part.get("encrypted_content") for part in content
        ):
            return True
    return False


def remove_client_effort(data):
    for bucket in (data, data.get("extra_body")):
        if not isinstance(bucket, dict):
            continue
        bucket.pop("reasoning_effort", None)
        bucket.pop("thinking", None)
        for name in ("reasoning", "output_config"):
            value = bucket.get(name)
            if isinstance(value, dict):
                remaining = {key: item for key, item in value.items() if key != "effort"}
                if remaining:
                    bucket[name] = remaining
                else:
                    bucket.pop(name, None)


class CacheBypassHandler(CustomLogger):
    async def async_pre_call_hook(
        self,
        user_api_key_dict: UserAPIKeyAuth,
        cache: DualCache,
        data: dict,
        call_type: Literal[
            "completion",
            "acompletion",
            "responses",
            "aresponses",
            "text_completion",
            "embeddings",
            "image_generation",
            "moderation",
            "audio_transcription",
        ],
    ):
        model = data.get("model")
        for name in ("metadata", "litellm_metadata"):
            if isinstance(data.get(name), dict):
                data[name].pop(AUTO_EFFORT_MARKER, None)
        if model in AUTO_ROUTES:
            remove_client_effort(data)
            name = "litellm_metadata" if call_type in ("responses", "aresponses") else "metadata"
            if not isinstance(data.get(name), dict):
                data[name] = {}
            data[name][AUTO_EFFORT_MARKER] = True
            if model in OLLAMA_ROUTES or (
                model in CODEX_ROUTES
                and any(_has_response_state(body) for body in (data, data.get("extra_body")) if isinstance(body, dict))
            ):
                data["disable_fallbacks"] = True

        metadata = getattr(user_api_key_dict, "metadata", {}) or {}

        if isinstance(metadata, str):
            try:
                metadata = json.loads(metadata)
            except json.JSONDecodeError:
                metadata = {}

        if not isinstance(metadata, dict):
            metadata = {}

        if metadata.get("bypass_redis_cache") is True or (isinstance(model, str) and model.startswith("idleforge/")):
            cache_controls = data.setdefault("cache", {})
            cache_controls["no-cache"] = True
            cache_controls["no-store"] = True

        drop_request_params = metadata.get("drop_request_params")
        if isinstance(drop_request_params, list):
            for param in drop_request_params:
                if isinstance(param, str):
                    data.pop(param, None)

        drop_request_params_by_model = metadata.get("drop_request_params_by_model")
        if isinstance(drop_request_params_by_model, dict) and isinstance(model, str):
            model_drop_params = drop_request_params_by_model.get(model)
            if isinstance(model_drop_params, list):
                for param in model_drop_params:
                    if isinstance(param, str):
                        data.pop(param, None)

        return data

    async def async_pre_call_deployment_hook(self, kwargs, call_type):
        managed = any(
            isinstance(kwargs.get(name), dict) and kwargs[name].get(AUTO_EFFORT_MARKER) is True
            for name in ("metadata", "litellm_metadata")
        )
        if managed and kwargs.get("reasoning_effort") is not None and isinstance(kwargs.get("reasoning"), dict):
            kwargs["reasoning"] = {**kwargs["reasoning"], "effort": kwargs["reasoning_effort"]}
        return kwargs


proxy_handler_instance = CacheBypassHandler()
