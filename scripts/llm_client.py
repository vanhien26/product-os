#!/usr/bin/env python3
"""
LLM CLIENT - thin wrapper gọi trực tiếp provider API (không qua marketplace).

Route theo 00_HARNESS_CORE/model_routing.yaml: activity -> provider -> model
-> fallback chain. Credentials đọc từ env vars (xem providers.*.env_key),
KHÔNG hardcode key.

Hỗ trợ 2 API style:
  - "openai": POST {base_url}/chat/completions        (OpenAI, DeepSeek)
  - "gemini": POST {base_url}/models/{m}:generateContent?key=...  (Google)

Mọi call ghi usage log (JSONL) để tổng hợp chi phí per-route.

Usage:
    export GOOGLE_API_KEY=... DEEPSEEK_API_KEY=... OPENAI_API_KEY=...
    ./.venv/bin/python scripts/llm_client.py --activity summarize \
        --system "Bạn là analyst" --prompt "Tóm tắt funnel này..."
    ./.venv/bin/python scripts/llm_client.py --activity classify \
        --prompt "intent: vay tiền online" --json-schema '{"intent":"..."}'
"""

import argparse
import json
import os
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

try:
    import yaml
except ImportError:
    print("[!] Thiếu pyyaml. Chạy ./setup.sh trước.")
    sys.exit(1)

REPO_ROOT = Path(__file__).resolve().parents[1]
ROUTING_PATH = REPO_ROOT / "00_HARNESS_CORE" / "model_routing.yaml"


def load_routing():
    with open(ROUTING_PATH, encoding="utf-8") as f:
        return yaml.safe_load(f)


def route_eval_status(routing, activity):
    route = routing["routes"].get(activity) or {}
    return str(route.get("eval_status", "pending"))


def print_route_table(routing):
    print(f"{'activity':24} {'eval_status':12} primary model")
    for activity, cfg in sorted(routing["routes"].items()):
        primary = cfg.get("primary") or {}
        model = "?"
        provider = routing.get("providers", {}).get(primary.get("provider"), {})
        model = (provider.get("models") or {}).get(primary.get("model_key"), "?")
        print(f"{activity:24} {str(cfg.get('eval_status', 'pending')):12} {primary.get('provider', '?')}/{model}")


def resolve_route(routing, activity):
    """Trả về list candidate [{provider_cfg, model_id}] theo thứ tự fallback."""
    route = routing["routes"].get(activity)
    if not route:
        sys.exit(f"[!] Activity '{activity}' chưa có trong model_routing.yaml")
    candidates = [route["primary"], *route.get("fallback", [])]
    resolved = []
    for c in candidates:
        p = routing["providers"][c["provider"]]
        model_id = p["models"][c["model_key"]]
        resolved.append({"provider": c["provider"], "cfg": p, "model": model_id})
    return resolved


def _post(url, payload, headers, timeout):
    req = urllib.request.Request(
        url, data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json", **headers}, method="POST",
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def call_openai_style(cfg, model, messages, temperature, max_tokens, timeout, json_mode=False):
    key = os.environ.get(cfg["env_key"])
    if not key:
        raise RuntimeError(f"Thiếu env {cfg['env_key']}")
    payload = {
        "model": model,
        "messages": messages,
        "temperature": temperature,
        "max_tokens": max_tokens,
    }
    if json_mode:
        payload["response_format"] = {"type": "json_object"}
    data = _post(f"{cfg['base_url']}/chat/completions", payload,
                 {"Authorization": f"Bearer {key}"}, timeout)
    usage = data.get("usage", {})
    text = data["choices"][0]["message"]["content"]
    return text, usage


def call_gemini(cfg, model, messages, temperature, max_tokens, timeout):
    key = os.environ.get(cfg["env_key"])
    if not key:
        raise RuntimeError(f"Thiếu env {cfg['env_key']}")
    system = next((m["content"] for m in messages if m["role"] == "system"), None)
    contents = [
        {"role": "user" if m["role"] == "user" else "model", "parts": [{"text": m["content"]}]}
        for m in messages if m["role"] != "system"
    ]
    payload = {
        "contents": contents,
        "generationConfig": {"temperature": temperature, "maxOutputTokens": max_tokens},
    }
    if system:
        payload["systemInstruction"] = {"parts": [{"text": system}]}
    url = f"{cfg['base_url']}/models/{model}:generateContent?key={key}"
    data = _post(url, payload, {}, timeout)
    cand = data["candidates"][0]["content"]["parts"]
    text = "".join(p.get("text", "") for p in cand)
    usage = data.get("usageMetadata", {})
    # Chuẩn hóa usage về dạng OpenAI để log thống nhất
    usage = {
        "prompt_tokens": usage.get("promptTokenCount", 0),
        "completion_tokens": usage.get("candidatesTokenCount", 0),
        "total_tokens": usage.get("totalTokenCount", 0),
    }
    return text, usage


def call_llm(candidates, messages, temperature=0.7, max_tokens=2048, timeout=90):
    """Thử lần lượt candidate theo fallback chain, trả (text, provider, model, usage)."""
    last_err = None
    for cand in candidates:
        cfg, style, model = cand["cfg"], cand["cfg"]["style"], cand["model"]
        t0 = time.time()
        try:
            if style == "openai":
                text, usage = call_openai_style(cfg, model, messages, temperature, max_tokens, timeout)
            elif style == "gemini":
                text, usage = call_gemini(cfg, model, messages, temperature, max_tokens, timeout)
            else:
                raise RuntimeError(f"Unknown style '{style}'")
            latency = time.time() - t0
            return text, cand["provider"], model, usage, latency
        except Exception as e:  # noqa: BLE001 - fallback chain cần bắt mọi lỗi provider
            last_err = e
            print(f"[!] {cand['provider']}/{model} failed: {e}", file=sys.stderr)
    raise RuntimeError(f"Tất cả candidate đều fail. Lỗi cuối: {last_err}")


def log_usage(routing, activity, provider, model, usage, latency):
    log_path = REPO_ROOT / routing["default_policy"]["usage_log"]
    log_path.parent.mkdir(parents=True, exist_ok=True)
    entry = {
        "ts": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
        "activity": activity, "provider": provider, "model": model,
        "latency_s": round(latency, 2), **usage,
    }
    with open(log_path, "a", encoding="utf-8") as f:
        f.write(json.dumps(entry, ensure_ascii=False) + "\n")


def main():
    ap = argparse.ArgumentParser(description="LLM client theo model_routing.yaml")
    ap.add_argument("--activity", default="", help="Route name trong model_routing.yaml")
    ap.add_argument("--prompt", help="User prompt (hoặc dùng --file)")
    ap.add_argument("--file", help="Đọc prompt từ file")
    ap.add_argument("--system", default="", help="System prompt")
    ap.add_argument("--temperature", type=float, default=0.7)
    ap.add_argument("--max-tokens", type=int, default=2048)
    ap.add_argument("--json", action="store_true", help="Bật JSON mode (openai-style providers)")
    ap.add_argument("--check", action="store_true", help="In bảng eval_status của route rồi thoát")
    ap.add_argument("--allow-unevaluated", action="store_true",
                    help="Cho phép gọi route chưa qua eval (chỉ dùng thử nghiệm)")
    args = ap.parse_args()

    routing = load_routing()
    if args.check:
        print_route_table(routing)
        return
    if not args.activity:
        sys.exit("[!] Cần --activity hoặc dùng --check để xem danh sách route")
    if args.activity not in routing.get("routes", {}):
        sys.exit(f"[!] Activity '{args.activity}' chưa có trong model_routing.yaml")

    status = route_eval_status(routing, args.activity)
    if status != "passed" and not args.allow_unevaluated:
        print(f"[!] Route '{args.activity}' có eval_status={status}; chưa được dùng cho deliverable.", file=sys.stderr)
        print("    Chạy provider duel, cập nhật eval_status=passed trong 00_HARNESS_CORE/model_routing.yaml.", file=sys.stderr)
        print("    Chỉ thử nghiệm: thêm --allow-unevaluated.", file=sys.stderr)
        sys.exit(2)
    if status != "passed":
        print(f"[!] CẢNH BÁO: route '{args.activity}' chưa qua eval, đang override để thử nghiệm.", file=sys.stderr)

    prompt = args.prompt or (Path(args.file).read_text(encoding="utf-8") if args.file else None)
    if not prompt:
        sys.exit("[!] Cần --prompt hoặc --file")

    timeout = routing["default_policy"]["timeout_seconds"]
    candidates = resolve_route(routing, args.activity)

    messages = []
    if args.system:
        messages.append({"role": "system", "content": args.system})
    messages.append({"role": "user", "content": prompt})

    text, provider, model, usage, latency = call_llm(
        candidates, messages, args.temperature, args.max_tokens, timeout)
    log_usage(routing, args.activity, provider, model, usage, latency)

    print(f"# route={args.activity} provider={provider} model={model} "
          f"tokens={usage.get('total_tokens', '?')} latency={latency:.1f}s", file=sys.stderr)
    print(text)


if __name__ == "__main__":
    main()
