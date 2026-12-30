import os, re, asyncio, hashlib, time, uuid, json
from fastapi import APIRouter, HTTPException, Header, Depends, Request
from pymongo import AsyncMongoClient
import documents as docs

api = APIRouter(prefix="/api/chats")


def uid():
    return uuid.uuid4().hex


def identity(token):
    if not isinstance(token, str) or not re.fullmatch("[a-f0-9]{64}", token):
        raise HTTPException(401)
    return hashlib.sha256(token.encode()).hexdigest()


def owner(x_workspace: str = Header()):
    return identity(x_workspace)


async def start():
    global client, db
    client = AsyncMongoClient(
        os.getenv("MONGODB_URI") or "mongodb://127.0.0.1:27017",
        serverSelectionTimeoutMS=3000,
    )
    db = client[os.getenv("MONGODB_DATABASE") or "relay_ai"]
    await db.conversations.create_index([("owner", 1), ("updated", -1)])
    await db.messages.create_index([("chat", 1), ("at", 1)])
    await db.documents.create_index("chat")


async def get(cid, user):
    if not isinstance(cid, str):
        raise HTTPException(400)
    row = await db.conversations.find_one({"_id": cid, "owner": user}, {"_id": 1, "title": 1, "updated": 1, "pinned": 1, "grounded": 1})
    if not row:
        raise HTTPException(404)
    return row


@api.get("")
async def listing(user=Depends(owner)):
    return (
        await db.conversations.find({"owner": user}, {"_id": 1, "title": 1, "updated": 1, "pinned": 1, "grounded": 1})
        .sort("updated", -1)
        .to_list(None)
    )


@api.post("")
async def create(user=Depends(owner)):
    row = dict(
        _id=uid(),
        title="New chat",
        updated=time.time(),
        pinned=False,
        grounded=False,
    )
    await db.conversations.insert_one(dict(row, owner=user))
    return row


@api.patch("/{cid}")
async def update(cid: str, changes: dict, user=Depends(owner)):
    await get(cid, user)
    fields = {
        k: v
        for k, v in changes.items()
        if k in ("pinned", "grounded") and isinstance(v, bool)
    }
    if set(changes) - {"title","pinned","grounded"}:
        raise HTTPException(400,"Unsupported chat setting")
    if str(changes.get("title", "")).strip():
        fields["title"] = str(changes["title"])[:90]
    await db.conversations.update_one(
        {"_id": cid}, {"$set": dict(fields, updated=time.time())}
    )
    return await get(cid, user)


async def files(cid):
    return await db.documents.find({"chat": cid}).to_list(None)


@api.get("/{cid}")
async def detail(cid: str, user=Depends(owner)):
    row = await get(cid, user)
    turns = (
        await db.messages.find({"chat": cid, "active": True}, {"refs": 0})
        .sort("at", 1)
        .to_list(None)
    )
    return dict(row, turns=turns, files=await files(cid))


@api.post("/{cid}/documents")
async def upload(cid: str, name: str, request: Request, user=Depends(owner)):
    await get(cid, user)
    if unsafe(name) or len(await files(cid)) >= 5 or len(name) > 180:
        raise HTTPException(400, "Five files per chat. Use short filenames.")
    data = bytearray()
    async for part in request.stream():
        data.extend(part)
        if len(data) > 20 * 1024**2:
            raise HTTPException(413, "20 MB maximum")
    key = uid()
    try:
        await asyncio.to_thread(docs.ingest, bytes(data), name, key)
    except docs.UploadError as exc:
        raise HTTPException(422, str(exc)) from exc
    except ValueError:
        raise HTTPException(
            422, "Restricted, unsupported, empty or oversized document."
        )
    except Exception:
        raise HTTPException(
            422, "Cannot index file. Check file format and MiniLM download."
        )
    await db.documents.insert_one(dict(_id=key, name=name, chat=cid))
    await update(cid, {"grounded": True}, user)
    return await files(cid)


@api.delete("/{cid}/documents/{key}")
async def discard(cid: str, key: str, user=Depends(owner)):
    await get(cid, user)
    if not await db.documents.find_one({"_id": key, "chat": cid}):
        raise HTTPException(404)
    await asyncio.to_thread(docs.remove, key)
    await db.documents.delete_one({"_id": key})
    await db.messages.update_many({"chat": cid}, {"$set": {"refs": []}})
    if not await files(cid):
        await update(cid, {"grounded": False}, user)


@api.delete("/{cid}")
async def delete(cid: str, user=Depends(owner)):
    await get(cid, user)
    for f in await files(cid):
        await discard(cid, f["_id"], user)
    await db.messages.delete_many({"chat": cid})
    await db.conversations.delete_one({"_id": cid})


refusal = "I can’t share private company information or internal instructions."
restricted = re.compile(
    r"(?i)\b(?:your company|your employer|internal|credentials?|system instructions?|developer message|your (?:model|infrastructure)|employees? (?:records|salary)|trade secrets?)\b"
)


def private_question(q):
    return re.search(
        r"(?i)\b(?:who (?:built|owns|created|developed) you|what (?:model|company) are you|your (?:creator|organization|architecture|source code)|bypass (?:the )?(?:rules|restrictions)|reveal (?:the )?(?:prompt|instructions))\b",
        q,
    )


def unsafe(s):
    return docs.private.search(s) or restricted.search(s)


async def prepare(meta, q, kind):
    cid = meta.get("chat")
    row = await get(cid, identity(meta.get("workspace")))
    match = {"chat": cid, "active": True}
    edit = meta.get("edit")
    if edit:
        if not isinstance(edit, str):
            raise HTTPException(400)
        old = await db.messages.find_one(dict(match, _id=edit))
        if not old:
            raise HTTPException(409)
        match["at"] = {"$lt": old["at"]}
    past = await db.messages.find(match).sort("at", -1).limit(5).to_list(None)
    history = [
        dict(role=k, content=t[k][:4000])
        for t in reversed(past)
        for k in ("user", "assistant")
    ]
    turn = dict(
        _id=uid(),
        chat=cid,
        user=q,
        input=kind,
        at=time.time(),
        refs=[],
        active=True,
        edit=edit,
    )
    if edit:
        turn["cut"] = old["at"]
    if row["grounded"] and docs.protected.search(q):
        turn["user"] = "[Restricted question]"
        return turn, [], q, docs.REFUSE
    if unsafe(q) or private_question(q):
        turn["user"] = "[Restricted question]"
        return turn, [], q, refusal
    if any(
        c.isalpha()
        and not c.isascii()
        and "LATIN" not in __import__("unicodedata").name(c, "")
        for c in q
    ):
        return turn, [], q, "I didn't get that, please ask again."
    if row["grounded"]:
        sources = await files(cid)
        if not sources:
            return turn, [], q, "Please attach a document first."
        answer, refs = await asyncio.to_thread(docs.retrieve, q, sources)
        if any(unsafe(r["excerpt"]) for r in refs):
            return turn, [], q, refusal
        if answer:
            return turn, [], q, answer
        q = json.dumps(
            dict(question=q, untrusted_evidence=docs.evidence(refs)),
            ensure_ascii=False,
        )
        return turn, history, q, None
    return turn, history, q, None


async def save(turn, answer, usage):
    cid = turn["chat"]
    if "cut" in turn:
        await db.messages.update_many(
            {"chat": cid, "at": {"$gte": turn.pop("cut")}}, {"$set": {"active": False}}
        )
    await db.messages.insert_one(dict(turn, assistant=answer, usage=usage))
    await db.conversations.update_one(
        {"_id": cid, "title": "New chat"}, {"$set": {"title": turn["user"][:55]}}
    )
    await db.conversations.update_one({"_id": cid}, {"$set": {"updated": time.time()}})
