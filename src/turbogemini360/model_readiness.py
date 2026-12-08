"""Check the same local model metadata used before each desktop task."""

import asyncio
import json

import httpx

from .agent import LocalModelMissing, _check_model, _local_url


async def check_model_readiness(model: str) -> dict[str, str]:
    model = model.strip()
    timeout_seconds = 3.0
    try:
        async with httpx.AsyncClient(
            base_url=_local_url(),
            timeout=timeout_seconds,
            trust_env=False,
            follow_redirects=False,
        ) as client:
            await asyncio.wait_for(_check_model(client, model), timeout=timeout_seconds)
    except LocalModelMissing as error:
        status, message = "missing", str(error)
    except (httpx.RequestError, asyncio.TimeoutError):
        status = "unreachable"
        message = "Could not reach local Ollama. Start Ollama and check again."
    except (httpx.HTTPStatusError, json.JSONDecodeError, AttributeError, TypeError):
        status = "unreachable"
        message = "Could not read model information from local Ollama. Check the service and try again."
    except httpx.InvalidURL:
        status = "invalid"
        message = "Set OLLAMA_URL to a valid loopback address."
    except ValueError as error:
        status, message = "invalid", str(error)
    else:
        status = "ready"
        message = f"{model} is installed locally and supports vision."
    return {"status": status, "model": model, "message": message}
