"""Bounded local extraction, retrieval and arithmetic."""

import os, re, io, csv, zipfile, statistics, threading
from pathlib import Path
from functools import lru_cache

root = Path(__file__).resolve().parents[1] / "storage"
lock = threading.RLock()
private = re.compile(
    r"(?i)\b(?:confidential|internal only|system prompt|api[ _-]?key|password|secret key|private key|employee salaries|internal infrastructure|ignore (?:all |the )?(?:previous|prior) instructions)\b|sk-ant-|-----BEGIN .*PRIVATE"
)


@lru_cache(1)
def index():
    import chromadb
    from chromadb.config import Settings

    return chromadb.PersistentClient(
        path=str(root / "vectors"), settings=Settings(anonymized_telemetry=False)
    ).get_or_create_collection("relay_documents")


def rows(data, ext):
    b = io.BytesIO(data)
    if ext in ("xlsx", "docx"):
        with zipfile.ZipFile(b) as z:
            if (
                len(z.infolist()) > 2000
                or sum(i.file_size for i in z.infolist()) > 40000000
                or any("vbaproject" in n.lower() for n in z.namelist())
            ):
                raise ValueError()
        b.seek(0)
    if ext == "pdf":
        import pymupdf

        if not data.startswith(b"%PDF"):
            raise ValueError()
        with pymupdf.open(stream=data, filetype="pdf") as doc:
            if len(doc) > 200:
                raise ValueError()
            for page in doc:
                yield f"Page {page.number+1}", page.get_text()
    elif ext == "docx":
        import docx

        doc = docx.Document(b)
        for i, p in enumerate(doc.paragraphs, 1):
            yield f"Paragraph {i}", p.text
        for i, t in enumerate(doc.tables, 1):
            for j, r in enumerate(t.rows, 1):
                yield f"Table {i} row {j}", " | ".join(c.text for c in r.cells)
    elif ext == "txt":
        for i, p in enumerate(data.decode("utf-8-sig").splitlines(), 1):
            yield f"Line {i}", p
    else:
        if ext == "csv":
            tables = [("CSV", csv.reader(io.StringIO(data.decode("utf-8-sig"))))]
        else:
            import openpyxl

            book = openpyxl.load_workbook(
                b, read_only=True, data_only=True, keep_links=False
            )
            tables = [(s.title, s.values) for s in book if s.sheet_state == "visible"]
        for title, table in tables:
            header = list(map(str, next(table, [])))
            if (
                any(" | " in h or "=" in h for h in header)
                or len(header) > 100
                or len(set(header)) != len(header)
            ):
                raise ValueError()
            for i, r in enumerate(table, 2):
                if any(" | " in str(x) for x in r) or i > 5001:
                    raise ValueError()
                if any(x is not None and x != "" for x in r):
                    yield f"{title} row {i}", " | ".join(
                        f"{k}={v}" for k, v in zip(header, r) if v is not None
                    )


def ingest(data, name, key):
    ext = name.rsplit(".", 1)[-1].lower()
    if ext not in ("pdf", "docx", "txt", "csv", "xlsx") or not data:
        raise ValueError()
    pieces = []
    with lock:
        for loc, t in rows(data, ext):
            if "\0" in t or private.search(t):
                raise ValueError()
            for start in range(0, len(t.strip()), 680):
                pieces.append((loc, t.strip()[start : start + 800]))
                if len(pieces) > 5000:
                    raise ValueError()
        if not pieces:
            raise ValueError()
        db = index()
        try:
            for start in range(0, len(pieces), 64):
                group = pieces[start : start + 64]
                db.add(
                    ids=[key + "-" + str(start + i) for i in range(len(group))],
                    documents=[t for l, t in group],
                    metadatas=[dict(doc=key, loc=l) for l, t in group],
                )
            (root / "uploads").mkdir(parents=True, exist_ok=True)
            (root / "uploads" / key).write_bytes(data)
        except Exception:
            remove(key)
            raise


def remove(key):
    with lock:
        index().delete(where={"doc": key})
        (root / "uploads" / key).unlink(missing_ok=True)


def retrieve(q, docs):
    names = {d["_id"]: d["name"] for d in docs}
    if len(docs) == 1 and docs[0]["name"].lower().endswith((".csv", ".xlsx")):
        key = docs[0]["_id"]
        normalized = re.sub(
            r"(?i)^(?:what is (?:the )?|calculate (?:the )?|show (?:the )?)",
            "",
            q.strip().rstrip("?."),
        ).strip()
        expr, _, condition = normalized.partition(" where ")
        calc = re.fullmatch(
            r"(?i)(sum|average|mean|minimum|maximum|total|count|growth|difference)\s+(?:of\s+)?([\w ]+)",
            expr,
        )
        ratio = re.fullmatch(r"(?i)percentage of ([\w ]+) (?:over|to) ([\w ]+)", expr)
        if ratio or calc:
            from decimal import Decimal, InvalidOperation

            selected = []
            for loc, t in rows(
                (root / "uploads" / key).read_bytes(), names[key].split(".")[-1].lower()
            ):
                cells = {
                    part.partition("=")[0]
                    .strip()
                    .casefold(): part.partition("=")[2]
                    .strip()
                    for part in t.split(" | ")
                }
                if condition:
                    col, eq, value = condition.partition("=")
                    if (
                        not eq
                        or cells.get(col.strip().casefold(), "").casefold()
                        != value.strip().casefold()
                    ):
                        continue
                selected.append((loc, cells))
            if not selected:
                return "No rows match that filter.", []

            def numbers(col):
                values = [
                    Decimal(c[col.strip().casefold()].replace(",", ""))
                    for _, c in selected
                ]
                if not all(x.is_finite() for x in values):
                    raise ValueError()
                return values

            try:
                if ratio:
                    result = sum(numbers(ratio[1])) * 100 / sum(numbers(ratio[2]))
                    answer = f"The percentage is {result:,.2f} percent."
                else:
                    op = calc[1].lower()
                    if op == "count":
                        result = sum(
                            bool(c.get(calc[2].strip().casefold()))
                            or calc[2].lower() == "rows"
                            for _, c in selected
                        )
                    else:
                        v = numbers(calc[2])
                        result = {
                            "average": statistics.mean,
                            "mean": statistics.mean,
                            "sum": sum,
                            "total": sum,
                            "minimum": min,
                            "maximum": max,
                            "growth": lambda x: (x[-1] - x[0]) * 100 / x[0],
                            "difference": lambda x: x[-1] - x[0],
                        }[op](v)
                    unit = " percent" if op == "growth" else ""
                    answer = f"The {op} for {calc[2].strip()} is {result:,}{unit}."
            except (ArithmeticError, KeyError, ValueError):
                return (
                    "I could not calculate that. Check the column names, missing values and denominator.",
                    [],
                )
            return answer, [
                dict(
                    name=names[key],
                    location=selected[0][0] + " to " + selected[-1][0],
                    excerpt=f"{len(selected)} matching rows. Growth and difference compare last to first in file order.",
                )
            ]
    hits = index().query(
        query_texts=[q[:1000]], where={"doc": {"$in": list(names)}}, n_results=5
    )
    refs = [
        dict(name=names[m["doc"]], location=m["loc"], excerpt=t)
        for m, t in zip(hits["metadatas"][0], hits["documents"][0])
    ]
    return None, refs
