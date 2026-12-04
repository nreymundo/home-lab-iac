import base64
import os
from pathlib import Path

scheme, encoded = os.environ.pop("LLAMA_BASIC_AUTH").split(" ", 1)
if scheme.lower() != "basic":
    raise ValueError("Expected Authentik Basic authorization")
_, password = base64.b64decode(encoded, validate=True).decode().split(":", 1)
os.environ["LLAMA_SWAP_API_KEY"] = password
for name, path in {
    "AUDIOCPP_HIGGS_CONFIG": "/etc/llama-swap/audio-higgs.json",
    "AUDIOCPP_CHATTERBOX_CONFIG": "/etc/llama-swap/audio-chatterbox.json",
    "COMFYUI_MODELS_BASE64": "/etc/comfyui-api/models.yaml",
}.items():
    os.environ[name] = base64.b64encode(Path(path).read_bytes()).decode()
os.execvp("llama-swap", ["llama-swap", "-config", "/etc/llama-swap/config.yaml", "-listen", "0.0.0.0:8080"])
