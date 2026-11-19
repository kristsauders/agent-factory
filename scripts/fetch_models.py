#!/usr/bin/env python3
"""Download GGUF files from Hugging Face with resume, then verify each against the repo's LFS sha256.

Usage: python3 -I fetch_models.py [name ...]     (no names = everything in MODELS)
Files land in ~/factory/models/<repo-name>/<file>. Already-verified files are skipped.
"""
import hashlib, json, os, subprocess, sys, urllib.request

ROOT = os.path.expanduser("~/factory/models")
MODELS = {
    # name: (repo, file)
    "qwen-q6":       ("unsloth/Qwen3.8-27B-GGUF", "Qwen3.8-27B-UD-Q6_K.gguf"),
    "qwen-q4xl":     ("unsloth/Qwen3.8-27B-GGUF", "Qwen3.8-27B-UD-Q4_K_XL.gguf"),
    "qwen-q8":       ("unsloth/Qwen3.8-27B-GGUF", "Qwen3.8-27B-Q8_0.gguf"),
    "muse-q4":       ("meta-models/Muse-Glimmer-30B-GGUF", "Muse-Glimmer-30B-KQuant-17GB-Q4_K_M.gguf"),
    "muse-dflash":   ("meta-models/Muse-Glimmer-30B-GGUF", "dflash-Muse-Glimmer-30B-Q4_K_M.gguf"),
}
EXTRA = os.path.expanduser("~/factory/configs/extra-models.json")  # optional {"name": ["repo", "file"]}
if os.path.exists(EXTRA):
    MODELS.update({k: tuple(v) for k, v in json.load(open(EXTRA)).items()})


def lfs_sha(repo, path):
    url = f"https://huggingface.co/api/models/{repo}/tree/main?recursive=true"
    for f in json.load(urllib.request.urlopen(url)):
        if f.get("path") == path:
            return f["lfs"]["oid"], f["size"]
    raise SystemExit(f"{path} not found in {repo}")


def sha256(p):
    h = hashlib.sha256()
    with open(p, "rb") as fh:
        for b in iter(lambda: fh.read(1 << 24), b""):
            h.update(b)
    return h.hexdigest()


def fetch(name):
    repo, path = MODELS[name]
    d = os.path.join(ROOT, repo.split("/")[1]); os.makedirs(d, exist_ok=True)
    out = os.path.join(d, os.path.basename(path)); ok = out + ".sha256-ok"
    if os.path.exists(ok):
        print(f"[{name}] already verified"); return
    want, size = lfs_sha(repo, path)
    print(f"[{name}] {repo}/{path} {size/1e9:.2f} GB", flush=True)
    url = f"https://huggingface.co/{repo}/resolve/main/{path}"
    for attempt in range(5):
        r = subprocess.run(["curl", "-fL", "--retry", "5", "-C", "-", "-sS", "-o", out, url])
        if r.returncode == 0 and os.path.getsize(out) == size:
            break
    got = sha256(out)
    if got != want:
        os.rename(out, out + ".BAD")
        raise SystemExit(f"[{name}] SHA MISMATCH {got} != {want}")
    open(ok, "w").write(want + "\n")
    print(f"[{name}] OK sha256 {want[:16]}…", flush=True)


if __name__ == "__main__":
    for n in (sys.argv[1:] or list(MODELS)):
        fetch(n)
