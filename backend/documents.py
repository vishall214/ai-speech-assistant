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


class UploadError(ValueError):
    """Only fixed user-facing messages, never cell contents."""


def excel_rows(stream):
    import openpyxl

    try:
        book = openpyxl.load_workbook(stream, read_only=True, data_only=True, keep_links=False)
    except Exception as exc:
        raise UploadError("Cannot read this workbook. Save an unencrypted .xlsx copy in Excel and retry.") from exc
    try:
        for sheet in book:
            if sheet.sheet_state != "visible":
                continue
            sheet.reset_dimensions()  # Ignore inflated dimensions from formatting.
            header = None
            pending = None
            for number, row in enumerate(sheet.values, 1):
                if number > 5100:
                    raise UploadError("Use a smaller sheet with up to 5,000 data rows.")
                cells = {i: str(v).strip() for i, v in enumerate(row) if v is not None and str(v).strip()}
                if not cells:
                    continue
                if max(cells) >= 100:
                    raise UploadError("Keep workbook data within the first 100 columns.")
                if any(private.search(v) for v in cells.values()):
                    raise UploadError("This workbook contains restricted content.")
                if header is None:
                    if pending is None and len(cells) == 1:
                        pending = cells
                        continue
                    # A one-cell title above a multi-column header is common.
                    single = pending is not None and len(cells) == 1
                    names = pending if single else cells
                    header, used = [], set()
                    for i in range(100):
                        name = names.get(i, f"Column {i+1}").replace("=", " ").replace(" | ", " / ")
                        label, suffix = name, 2
                        while label.casefold() in used:
                            label = f"{name} {suffix}"
                            suffix += 1
                        used.add(label.casefold())
                        header.append(label)
                    if not single:
                        continue
                yield f"{sheet.title} row {number}", " | ".join(
                    f"{header[i]}={value.replace(' | ', ' / ')}" for i, value in cells.items()
                )
    finally:
        book.close()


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
            yield from excel_rows(b)
            return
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
                    raise UploadError("Document exceeds 5,000 text chunks. Split it into smaller files.")
        if not pieces:
            if ext == "xlsx":
                raise UploadError("No data rows found. Use a visible sheet with headers and saved values below them.")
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


sensitive = re.compile(
    r"(?i)\b(?:bank|account|a/c|pan|ifsc|dob|birth|gender|a+dha+a?r|salary|phone|mobile|address|email|passport|tax|ssn|routing|iban)\b"
)


def evidence(refs):
    result = []
    for ref in refs:
        text = ref["excerpt"]
        if ref["name"].lower().endswith((".xlsx", ".csv")):
            # Only intact, labelled fields. Exclude private spreadsheet columns.
            text = " | ".join(cell for cell in text.split(" | ")
                              if "=" in cell and not sensitive.search(cell.split("=",1)[0]))
        if text:
            result.append(text)
    return result


REFUSE = "I can’t share sensitive personal or financial information."
protected = re.compile(
    r"(?i)\b(?:p[ .-]*a[ .-]*n|pan(?:card|number|no)|a+dhaa?r\w*|a+dha+a?r\w*|uidai|ifsc\w*|bank\w*|account\w*|a/c|dob|birth\w*|born|age|gender|salary|salaries|payroll|phone|mobile|contact|email|address|passport|tax|identity|personal|sensitive|private|routing|iban|ssn|national id|identification)\b"
)


def directory_answer(q, docs):
    """Use full visible tables for employee questions. Only project public fields."""
    import datetime
    if protected.search(q):
        return REFUSE
    records = []
    for doc in docs:
        ext = doc["name"].split(".")[-1].lower()
        if ext not in ("xlsx", "csv"):
            continue
        for _, text in rows((root / "uploads" / doc["_id"]).read_bytes(), ext):
            fields = {re.sub("[^a-z]", "", k.lower()): v.strip()
                      for k, _, v in (part.partition("=") for part in text.split(" | "))}
            emp = fields.get("empid") or fields.get("employeeid")
            if not emp:
                continue
            role = next((fields[k] for k in ("function","role","jobtitle","designation","position") if fields.get(k)), "")
            if not re.fullmatch(r"[A-Za-z][A-Za-z &./-]{0,65}", role) or protected.search(role) or private.search(role):
                role = ""
            try:
                date = datetime.date.fromisoformat(fields.get("joiningdate","")[:10])
                joined = f"{date:%B} {date.day}, {date.year}"
            except ValueError:
                joined = ""
            records.append((re.sub(r"[ -]", "", emp.upper()), role, joined))
    if not records:
        return None
    query = q.lower()
    if re.search(r"\b(all|every|full|complete|entire|everything)\b.*\b(details|information|data|fields|columns|records)\b|\beverything\b", query):
        return REFUSE + " I can provide employee IDs, roles and joining dates."
    if re.fullmatch(r"(hi|hey|hello)[!. ]*", query):
        return "Hello! What would you like to know about the document?"
    ids = re.findall(r"\b([a-z])[ -]*(\d(?:[ -]*\d)*)\b", query)
    if len(ids) > 1:
        return "Please ask about one employee ID at a time."
    if ids:
        target = ids[0][0].upper() + re.sub(r"\D", "", ids[0][1])
        if len(target)>12:
            return "Please confirm the employee ID."
        matches = [r for r in records if r[0]==target]
        if not matches:
            return f"I couldn't find an exact match for {target}. Please confirm the employee ID."
        if len(matches)!=1:
            return "Multiple rows match that employee ID. Please specify the document."
        _, role, date = matches[0]
        if re.search(r"\b(role|roll|function|position|designation|job)\b",query):
            return f"Employee {target}'s role is {role}." if role else "I couldn't verify the role."
        if "join" in query or "when" in query:
            return f"{target} joined on {date}." if date else "I couldn't verify the joining date."
        if role and date:
            return f"{target} is an {role} and joined on {date}." if role[0].lower() in "aeiou" else f"{target} is a {role} and joined on {date}."
        return f"Employee {target} is listed." + (f" Role: {role}." if role else "") + (f" Joined on {date}." if date else "")
    if re.search(r"\b(summary|summarize|overview|contain\w*|about|describe|how many|count|inside|what.s in)\b",query):
        count = len({r[0] for r in records})
        answer = f"The uploaded tables contain {len(records)} employee records for {count} distinct employee IDs."
        if "how many" in query or "count" in query:
            return answer
        roles = {r[1] for r in records}
        if len(roles)==1 and records[0][1]:
            answer += f" All have the role {records[0][1]}."
        from collections import Counter
        dates = Counter(r[2] for r in records if r[2])
        if 0 < len(dates) <= 4:
            answer += " Joining dates include " + ", ".join(f"{d} ({n})" for d,n in dates.items()) + "."
        return answer
    if re.search(r"\b(list|which|show|give|who)\b",query) and re.search(r"\b(ids|employees|associates)\b",query):
        safe = sorted({i for i,_,_ in records if re.fullmatch("[A-Z][0-9]{1,6}",i)})
        if safe and len(safe)<=40:
            return "Employee IDs include " + ", ".join(safe) + "."
    # Never pass raw employee rows into numeric aggregation or model retrieval.
    return "Please ask for an employee ID, role, joining date or an employee summary."


def retrieve(q, docs):
    direct = directory_answer(q, docs)
    if direct:
        return direct, []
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
