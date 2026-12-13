#!/usr/bin/env python3
"""Generate the host (unsandboxed) OpenCode config from the factory's sandboxed one, so both use the same models.

Writes ~/.config/opencode/opencode.json and links the factory's subagents into ~/.config/opencode/agent/.
Rerun after changing models or agents in configs/opencode/. Usage: gen_host_opencode.py"""
import json, os
H = os.path.expanduser("~")
src = json.load(open(f"{H}/factory/configs/opencode/opencode.json"))
local = json.loads(json.dumps(src["provider"]["local"]))
local["options"]["baseURL"] = "http://127.0.0.1:9292/v1"   # the container uses the docker bridge address instead
cfg = {
    "$schema": "https://opencode.ai/config.json",
    # no small_model: OpenCode 2 turns it into a fixed model for the title agent, and a title on another model than
    # the chat's swaps the 3090 twice (~2.5 min on Flash-Next chats, Dec 13). Titles and summaries use the chat's model.
    "model": src["model"], "default_agent": "build",
    "autoupdate": False, "share": "disabled", "enabled_providers": ["local"],
    "provider": {"local": local},
    "agent": {k: ({kk: vv for kk, vv in v.items() if kk != "model"} if k in ("title", "summary") else v)
              for k, v in src.get("agent", {}).items()},
    # the sandboxed implementer's AGENTS.md is deliberately not injected here: host sessions read it on demand
    "instructions": [f"{H}/factory/configs/opencode-host/AGENTS.md", f"{H}/.local/share/private-notes/INDEX.md"],
    "permission": {
        "edit": "allow", "read": "allow", "external_directory": "allow", "webfetch": "ask", "websearch": "deny",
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
