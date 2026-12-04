from litellm.proxy.auth.route_checks import RouteChecks

import openrouter_rerank
import secrets_guardrail

_MODEL_DISCOVERY_ROUTES = [
    "/v1/models",
    "/models",
    "/v1/models/{model_id}",
    "/models/{model_id}",
    "/model/info",
    "/v1/model/info",
    "/model_group/info",
]


def _is_model_discovery_route(route):
    return RouteChecks.check_route_access(
        route=route,
        allowed_routes=_MODEL_DISCOVERY_ROUTES,
    )


def patch_virtual_key_model_discovery_routes():
    if getattr(
        RouteChecks.is_virtual_key_allowed_to_call_route,
        "_chatgpt_codex_model_discovery_patch",
        False,
    ):
        return

    original_is_allowed = RouteChecks.is_virtual_key_allowed_to_call_route

    def is_virtual_key_allowed_to_call_route(route, valid_token, *args, **kwargs):
        if _is_model_discovery_route(route):
            return True
        return original_is_allowed(route, valid_token, *args, **kwargs)

    is_virtual_key_allowed_to_call_route._chatgpt_codex_model_discovery_patch = True
    RouteChecks.is_virtual_key_allowed_to_call_route = staticmethod(
        is_virtual_key_allowed_to_call_route
    )


def worker_startup_hook():
    patch_virtual_key_model_discovery_routes()
    openrouter_rerank.worker_startup_hook()
    secrets_guardrail.install_proxy_response_hooks()
