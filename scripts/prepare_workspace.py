"""Verify local prerequisites and fetch the embedding model on first use."""

import sys, os, hashlib, urllib.request, shutil, tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "ai-layer"))
import settings
from pymongo import MongoClient
from chromadb.utils.embedding_functions.onnx_mini_lm_l6_v2 import (
    ONNXMiniLM_L6_V2 as Model,
)

with MongoClient(
    os.getenv("MONGODB_URI") or "mongodb://127.0.0.1:27017",
    serverSelectionTimeoutMS=4000,
) as db:
    db.admin.command("ping")
print("MongoDB connected. Checking MiniLM...", flush=True)
target = Model.DOWNLOAD_PATH / Model.ARCHIVE_FILENAME
target.parent.mkdir(parents=True, exist_ok=True)
if not (target.parent / "onnx/model.onnx").exists() and (
    not target.exists()
    or hashlib.sha256(target.read_bytes()).hexdigest() != Model._MODEL_SHA256
):
    with tempfile.TemporaryDirectory(dir=target.parent) as temp:
        archive = Path(temp) / "download"
        with urllib.request.urlopen(
            Model.MODEL_DOWNLOAD_URL, timeout=240
        ) as src, archive.open("wb") as out:
            shutil.copyfileobj(src, out)
        if hashlib.sha256(archive.read_bytes()).hexdigest() != Model._MODEL_SHA256:
            sys.exit("MiniLM checksum mismatch")
        archive.replace(target)
assert len(Model()(["Ready"])[0]) == 384
print("MiniLM ready")
