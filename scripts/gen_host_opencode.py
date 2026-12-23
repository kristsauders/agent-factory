#!/usr/bin/env python3
"""Generate the host (unsandboxed) OpenCode config from the factory's sandboxed one, so both use the same models.

Writes ~/.config/opencode/opencode.json and links the factory's subagents into ~/.config/opencode/agent/.
Rerun after changing models or agents in configs/opencode/. Usage: gen_host_opencode.py"""
import json, os


def native_local_provider(local):
    """OpenCode 2's native provider format, including a low-effort request default.

    The source config stays in the legacy format for the sandbox's OpenCode 1.x.
    Keep the legacy provider too: OpenCode 2 accepts both, and the native entry
    supplies the model-level defaults that the legacy root model cannot express.
    """
    models = {}
    for key, old in local["models"].items():
        variants = old.get("variants", {})
        capabilities = {}
        if "tool_call" in old:
            capabilities["tools"] = old["tool_call"]
        if "temperature" in old:
            capabilities["temperature"] = old["temperature"]
        if "reasoning" in old:
            reasoning = {"supported": old["reasoning"]}
            if old["reasoning"]:
                reasoning.update(toggle=True, effort=list(variants))
            capabilities["reasoning"] = reasoning
        modalities = old.get("modalities")
        if modalities:
            capabilities["input"] = modalities.get("input", ["text"])
            capabilities["output"] = modalities.get("output", ["text"])
        elif old.get("attachment"):
            capabilities["input"] = ["text", "image"]
            capabilities["output"] = ["text"]
        model = {
            "modelID": old.get("id", key),
            "name": old["name"],
            "limit": old["limit"],
            "capabilities": capabilities,
        }
        if variants:
            model["variants"] = [{"id": name, "body": body} for name, body in variants.items()]
        if old.get("reasoning"):
            model["body"] = {"reasoning_effort": "low"}
        models[key] = model
    return {
        "name": local["name"],
        "package": "@opencode/ai/providers/openai-compatible",
        "settings": dict(local.get("options", {})),
        "models": models,
    }


H = os.path.expanduser("~")
src = json.load(open(f"{H}/factory/configs/opencode/opencode.json"))
local = json.loads(json.dumps(src["provider"]["local"]))
local["options"]["baseURL"] = "http://127.0.0.1:9292/v1"   # the container uses the docker bridge address instead
cfg = {
    "$schema": "https://opencode.ai/config.json",
    # no small_model: OpenCode 2 turns it into a fixed model for the title agent, and a title on another model than
    # the chat's swaps the 3090 twice (~2.5 min on Flash-Next chats, Dec 13). Titles and summaries use the chat's model.
    # Dec 13 (user): new chats start on Qwen4, and no agent is pinned to a model, so every agent (build, plan, quick,
    # explore, title, summary) runs on whatever model the chat uses: the 2070 is for gaming, so a second small model
    # cannot stay loaded beside the main one and every pinned agent meant a swap. Subagents defined in agent/*.md
    # (architect, reviewer, ...) keep their own models.
    "model": "local/strata-qwen4", "default_agent": "build",
    "autoupdate": False, "share": "disabled", "enabled_providers": ["local", "openrouter"],
    # OpenRouter (host only, Dec 13): the key lives in a private file (mode 600) outside the repo, read via {file:}
    "provider": {"local": local,
                 "openrouter": {"options": {"apiKey": "{file:" + f"{H}/.config/opencode/openrouter.key" + "}"}}},
    # OpenCode 2 desktop/terminal/web/mobile use this native provider. The legacy
    # provider above remains for OpenCode 1.x and for scripts using the source config.
    "providers": {"local": native_local_provider(local)},
    "agent": {k: {kk: vv for kk, vv in v.items() if kk != "model"}
                 | ({"description": "Everyday use (web lookups, small edits, machine tweaks): the chat's model at low "
                                    "reasoning effort, for faster turns."} if k == "quick" else {})
              for k, v in src.get("agent", {}).items()},
    # the sandboxed implementer's AGENTS.md is deliberately not injected here: host sessions read it on demand
    "instructions": [f"{H}/factory/configs/opencode-host/AGENTS.md", f"{H}/.local/share/private-notes/INDEX.md"],
    "permission": {
        "edit": "allow", "read": "allow", "external_directory": "allow", "webfetch": "ask", "websearch": "allow",   # host only; the sandbox keeps websearch denied
        "bash": {"*": "allow",
                 "sudo *": "ask", "rm -r*": "ask", "rm -f*": "ask", "git push*": "ask", "git reset --hard*": "ask",
                 "git clean*": "ask", "*docker* rm*": "ask", "*docker* rmi*": "ask", "*docker* system prune*": "ask",
                 "*docker* volume rm*": "ask", "systemctl *": "ask", "kill *": "ask", "pkill *": "ask",
                 "dd *": "ask", "mkfs*": "ask", "shutdown*": "ask", "reboot*": "ask", "nvidia-smi -pl*": "deny",
                 "*factory/private*": "deny"},
    },
}
dst = f"{H}/.config/opencode"
os.makedirs(f"{dst}/agent", exist_ok=True)
json.dump(cfg, open(f"{dst}/opencode.json", "w"), indent=2); open(f"{dst}/opencode.json", "a").write("\n")
os.chmod(f"{dst}/opencode.json", 0o600)
srcagents = f"{H}/factory/configs/opencode/agent"
for f in os.listdir(f"{dst}/agent"):
    p = f"{dst}/agent/{f}"
    if os.path.islink(p) and not os.path.exists(p): os.remove(p)
for f in sorted(os.listdir(srcagents)):
    if not f.endswith(".md") or f.startswith("revtest"): continue
    p = f"{dst}/agent/{f}"
    if not os.path.lexists(p): os.symlink(f"{srcagents}/{f}", p)
print("wrote", f"{dst}/opencode.json;", len(local["models"]), "models; agents:", sorted(os.listdir(f"{dst}/agent")))
