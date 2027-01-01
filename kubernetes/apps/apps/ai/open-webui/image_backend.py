import logging
import os
from contextlib import asynccontextmanager

from open_webui.main import app as app
from open_webui.models.config import Config
from open_webui.utils.images.connections import (
    IMAGE_CONNECTIONS_CONFIG_KEY,
    PUBLIC_ACCESS_GRANTS,
    normalize_image_connection,
)


def connection(name, models, *, edit):
    return normalize_image_connection({
        "id": name,
        "name": name,
        "url": "http://litellm-main.ai.svc.cluster.local:4000/v1",
        "key": os.environ["LITELLM_API_KEY"],
        "config": {
            "model_ids": models,
            "capabilities": {"image_edit": edit},
            "access_grants": PUBLIC_ACCESS_GRANTS,
            "size": "1024x1024",
            "edit_size": "1024x1024",
        },
    })


Config.DEFAULTS[IMAGE_CONNECTIONS_CONFIG_KEY] = [
    connection(
        "litellm-edit",
        [
            "gemini/gemini-nano-banana-3",
            "openai/gpt-image-2.6-flare",
            "openai/gpt-image-2.6-sunburst",
        ],
        edit=True,
    ),
    connection("litellm-venice", ["venice/z-image-turbo", "venice/lustify-v8"], edit=False),
]

webui_lifespan = app.router.lifespan_context


@asynccontextmanager
async def lifespan(app):
    async with webui_lifespan(app) as state:
        try:
            from workspace import provision

            await provision()
        except Exception:
            logging.exception("Open WebUI workspace provisioning failed")
        yield state


app.router.lifespan_context = lifespan
