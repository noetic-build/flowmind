"""Pluggable model carrier adapters: local Gemma (Ollama/vLLM/SGLang), Claude, GPT, Gemini, and offline deterministic."""

from __future__ import annotations

import json
import os
import urllib.error
import urllib.request
from dataclasses import dataclass
from typing import Literal

ProviderName = Literal["auto", "heuristic", "gemma", "claude", "gpt", "gemini", "cloudflare"]


@dataclass
class ProviderResponse:
    provider: str
    model: str
    content: str
    is_live_llm: bool
    error: str | None = None


class ModelCarrier:
    """Routes reasoning requests to Gemma, Claude, GPT, Gemini, or deterministic offline analysis."""

    SUPPORTED_CARRIERS = ("gemma", "claude", "gpt", "gemini", "cloudflare")

    def __init__(self, provider: ProviderName = "auto", model: str | None = None) -> None:
        self.provider = provider
        self.model = model

    _PROVIDER_DEFAULT_MODELS = {
        "heuristic": ("heuristic", "flowmind-deterministic-v1", None),
        "gemma": ("gemma", "gemma3:4b", "FLOWMIND_GEMMA_MODEL"),
        "claude": ("claude", "claude-3-5-sonnet-latest", "FLOWMIND_CLAUDE_MODEL"),
        "gpt": ("gpt", "gpt-4o", "FLOWMIND_GPT_MODEL"),
        "gemini": ("gemini", "gemini-2.5-flash", "FLOWMIND_GEMINI_MODEL"),
        "cloudflare": ("cloudflare", "@cf/meta/llama-3.3-70b-instruct-fp8-fast", "FLOWMIND_CF_MODEL"),
    }

    def resolve_active_provider(self) -> tuple[str, str]:
        if self.provider in self._PROVIDER_DEFAULT_MODELS:
            name, default_model, env_key = self._PROVIDER_DEFAULT_MODELS[self.provider]
            resolved = self.model or (os.environ.get(env_key) if env_key else None) or default_model
            return name, resolved

        env_priority = (
            ("CLOUDFLARE_API_TOKEN", "cloudflare", "@cf/meta/llama-3.3-70b-instruct-fp8-fast"),
            ("ANTHROPIC_API_KEY", "claude", "claude-3-5-sonnet-latest"),
            ("OPENAI_API_KEY", "gpt", "gpt-4o"),
            ("GEMINI_API_KEY", "gemini", "gemini-2.5-flash"),
            ("FLOWMIND_GEMMA_URL", "gemma", "gemma3:4b"),
        )
        for env_var, name, default_model in env_priority:
            if os.environ.get(env_var):
                return name, self.model or default_model
        return "heuristic", "flowmind-deterministic-v1"

    def complete(self, system_prompt: str, user_prompt: str, fallback_text: str) -> ProviderResponse:
        provider, model = self.resolve_active_provider()
        if provider == "heuristic":
            return ProviderResponse(
                provider=provider,
                model=model,
                content=fallback_text,
                is_live_llm=False,
            )

        try:
            if provider == "gemma":
                text = self._call_gemma_local(model, system_prompt, user_prompt)
            elif provider == "claude":
                text = self._call_anthropic(model, system_prompt, user_prompt)
            elif provider == "gpt":
                text = self._call_openai(model, system_prompt, user_prompt)
            elif provider == "gemini":
                text = self._call_gemini(model, system_prompt, user_prompt)
            elif provider == "cloudflare":
                text = self._call_cloudflare_ai(model, system_prompt, user_prompt)
            else:
                text = fallback_text
            return ProviderResponse(provider=provider, model=model, content=text, is_live_llm=True)
        except Exception as exc:
            # Graceful fallback when offline or API unreachable, preserving error diagnostics
            return ProviderResponse(
                provider=f"{provider}-fallback",
                model=model,
                content=fallback_text,
                is_live_llm=False,
                error=str(exc),
            )

    def _post_json(self, url: str, headers: dict[str, str], payload: dict) -> dict:
        req = urllib.request.Request(
            url,
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json", **headers},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=20) as resp:
            return json.loads(resp.read().decode("utf-8"))

    def _call_gemma_local(self, model: str, system_prompt: str, user_prompt: str) -> str:
        base = os.environ.get("FLOWMIND_GEMMA_URL", "http://127.0.0.1:11434/v1").rstrip("/")
        data = self._post_json(
            f"{base}/chat/completions",
            {},
            {
                "model": model,
                "messages": [
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt},
                ],
                "temperature": 0.2,
            },
        )
        return data["choices"][0]["message"]["content"]

    def _call_openai(self, model: str, system_prompt: str, user_prompt: str) -> str:
        key = os.environ["OPENAI_API_KEY"]
        data = self._post_json(
            "https://api.openai.com/v1/chat/completions",
            {"Authorization": f"Bearer {key}"},
            {
                "model": model,
                "messages": [
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt},
                ],
                "temperature": 0.2,
            },
        )
        return data["choices"][0]["message"]["content"]

    def _call_anthropic(self, model: str, system_prompt: str, user_prompt: str) -> str:
        key = os.environ["ANTHROPIC_API_KEY"]
        data = self._post_json(
            "https://api.anthropic.com/v1/messages",
            {"x-api-key": key, "anthropic-version": "2023-06-01"},
            {
                "model": model,
                "max_tokens": 1200,
                "system": system_prompt,
                "messages": [{"role": "user", "content": user_prompt}],
            },
        )
        return data["content"][0]["text"]

    def _call_gemini(self, model: str, system_prompt: str, user_prompt: str) -> str:
        key = os.environ["GEMINI_API_KEY"]
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={key}"
        data = self._post_json(
            url,
            {},
            {
                "systemInstruction": {"parts": [{"text": system_prompt}]},
                "contents": [{"parts": [{"text": user_prompt}]}],
            },
        )
        return data["candidates"][0]["content"]["parts"][0]["text"]

    def _call_cloudflare_ai(self, model: str, system_prompt: str, user_prompt: str) -> str:
        """Invoke Cloudflare Workers AI or a FlowMind Cloudflare Worker gateway."""
        worker_url = os.environ.get("FLOWMIND_CF_WORKER_URL")
        if worker_url:
            data = self._post_json(
                f"{worker_url.rstrip('/')}/v1/reason",
                {},
                {"system": system_prompt, "prompt": user_prompt, "model": model},
            )
            return data["response"]

        account_id = os.environ["CLOUDFLARE_ACCOUNT_ID"]
        token = os.environ["CLOUDFLARE_API_TOKEN"]
        url = f"https://api.cloudflare.com/client/v4/accounts/{account_id}/ai/run/{model}"
        data = self._post_json(
            url,
            {"Authorization": f"Bearer {token}"},
            {
                "messages": [
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt},
                ]
            },
        )
        return data["result"]["response"]
