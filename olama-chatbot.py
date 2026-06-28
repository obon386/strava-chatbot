from __future__ import annotations

import argparse
import json
import sys
import urllib.error
import urllib.request
from typing import Any


DEFAULT_MODEL = "gemma4"
DEFAULT_OLLAMA_URL = "http://localhost:11434"


class OllamaError(RuntimeError):
    pass


def post_json(url: str, payload: dict[str, Any], timeout: float) -> dict[str, Any]:
    data = json.dumps(payload).encode("utf-8")
    request = urllib.request.Request(
        url,
        data=data,
        headers={"Content-Type": "application/json"},
        method="POST",
    )

    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")
        raise OllamaError(f"Ollama returned HTTP {exc.code}: {detail}") from exc
    except urllib.error.URLError as exc:
        raise OllamaError(
            "Could not reach Ollama. Make sure it is running with `ollama serve`."
        ) from exc
    except json.JSONDecodeError as exc:
        raise OllamaError("Ollama returned a response that was not valid JSON.") from exc


def chat_once(
    base_url: str,
    model: str,
    messages: list[dict[str, str]],
    temperature: float,
    timeout: float,
) -> str:
    url = f"{base_url.rstrip('/')}/api/chat"
    response = post_json(
        url,
        {
            "model": model,
            "messages": messages,
            "stream": False,
            "options": {"temperature": temperature},
        },
        timeout,
    )

    message = response.get("message", {})
    content = message.get("content")
    if not isinstance(content, str):
        raise OllamaError("Ollama response did not include assistant content.")
    return content.strip()


def run_chat(args: argparse.Namespace) -> int:
    messages = [{"role": "system", "content": args.system}]

    print(f"Chatting with {args.model} via Ollama at {args.ollama_url}")
    print("Type /exit or press Ctrl+C to quit.\n")

    while True:
        try:
            user_input = input("You: ").strip()
        except (EOFError, KeyboardInterrupt):
            print("\nGoodbye.")
            return 0

        if not user_input:
            continue
        if user_input.lower() in {"/exit", "/quit", "exit", "quit"}:
            print("Goodbye.")
            return 0

        messages.append({"role": "user", "content": user_input})

        try:
            answer = chat_once(
                args.ollama_url,
                args.model,
                messages,
                args.temperature,
                args.timeout,
            )
        except OllamaError as exc:
            print(f"\nError: {exc}\n", file=sys.stderr)
            messages.pop()
            continue

        messages.append({"role": "assistant", "content": answer})
        print(f"\nBot: {answer}\n")


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="A small terminal chatbot that uses a local Ollama model."
    )
    parser.add_argument(
        "--model",
        default=DEFAULT_MODEL,
        help=f"Ollama model name to use. Default: {DEFAULT_MODEL}",
    )
    parser.add_argument(
        "--ollama-url",
        default=DEFAULT_OLLAMA_URL,
        help=f"Ollama base URL. Default: {DEFAULT_OLLAMA_URL}",
    )
    parser.add_argument(
        "--temperature",
        type=float,
        default=0.7,
        help="Sampling temperature. Default: 0.7",
    )
    parser.add_argument(
        "--timeout",
        type=float,
        default=120.0,
        help="Request timeout in seconds. Default: 120",
    )
    parser.add_argument(
        "--system",
        default="You are a helpful, concise chatbot.",
        help="System prompt for the assistant.",
    )
    return parser.parse_args()


if __name__ == "__main__":
    raise SystemExit(run_chat(parse_args()))
