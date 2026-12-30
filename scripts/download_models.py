"""One-time downloads. No account or API key needed."""

import argparse, hashlib, json, pathlib, urllib.request, tempfile, shutil

root = pathlib.Path(__file__).resolve().parents[1]
parser = argparse.ArgumentParser()
parser.add_argument("--model", choices=["base","small","tiny.en","base.en"], default="tiny.en")
args = parser.parse_args()


def digest(file):
    sha = hashlib.sha256()
    with file.open("rb") as f:
        for chunk in iter(lambda: f.read(1048576), b""):
            sha.update(chunk)
    return sha.hexdigest()


def get(url, target, expected):
    target.parent.mkdir(parents=True, exist_ok=True)
    if target.exists():
        if digest(target) == expected:
            print("Verified", target.name)
            return
        raise SystemExit(f"Unexpected checksum. Move {target} aside before retrying.")
    print("Downloading", target.name, flush=True)
    with tempfile.TemporaryDirectory(dir=target.parent) as tmp:
        tmpfile = pathlib.Path(tmp) / target.name
        with (
            urllib.request.urlopen(url, timeout=180) as response,
            tmpfile.open("wb") as dst,
        ):
            shutil.copyfileobj(response, dst)
        if digest(tmpfile) != expected:
            raise SystemExit("Checksum mismatch: " + target.name)
        tmpfile.replace(target)


for name, sha in json.loads((root / "scripts/checksums.json").read_text()).items():
    if name.startswith("piper/"):
        url = (
            "rhasspy/piper-voices/resolve/main/en/en_US/lessac/medium/"
            + name.split("/")[-1]
        )
    elif name.startswith("whisper/" + args.model + "/"):
        url = (
            "Systran/faster-whisper-"
            + args.model
            + "/resolve/main/"
            + name.split("/")[-1]
        )
    else:
        continue
    get("https://huggingface.co/" + url, root / "models" / name, sha)
