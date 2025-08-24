import uuid
from typing import Dict, List
from openai import OpenAI

client = OpenAI()  # uses OPENAI_API_KEY from env
SESSIONS: Dict[str, dict] = {}

def get_session(sid: str) -> dict:
    if sid not in SESSIONS:
        SESSIONS[sid] = {
            "resume_text": "",
            "qa": [],            # list[{"q": str, "a": str}]
            "target_role": "",   # optional
        }
    return SESSIONS[sid]

def new_session_id() -> str:
    return uuid.uuid4().hex

# -------- File parsing --------
from PyPDF2 import PdfReader
from docx import Document

def extract_text_from_pdf(fp) -> str:
    reader = PdfReader(fp)
    return "\n".join(page.extract_text() or "" for page in reader.pages)

def extract_text_from_docx(fp) -> str:
    doc = Document(fp)
    return "\n".join(p.text for p in doc.paragraphs)

def extract_text(filename: str, filebytes: bytes) -> str:
    name = filename.lower()
    if name.endswith(".pdf"):
        from io import BytesIO
        return extract_text_from_pdf(BytesIO(filebytes))
    if name.endswith(".docx"):
        from io import BytesIO
        return extract_text_from_docx(BytesIO(filebytes))
    # fallback: treat as text
    try:
        return filebytes.decode("utf-8", errors="ignore")
    except Exception:
        return ""

# -------- AI helpers --------
from prompts import SYSTEM_QUESTIONER, SYSTEM_GENERATOR, USER_GUIDE_FOR_GENERATOR

def _chat(model: str, messages: List[dict], max_tokens=300, temperature=0.4) -> str:
    resp = client.chat.completions.create(
        model=model,
        messages=messages,
        max_tokens=max_tokens,
        temperature=temperature,
    )
    return resp.choices[0].message.content.strip()

def next_question(model: str, resume_text: str, qa: List[dict], target_role: str) -> str:
    history = "\n".join([f"Q: {x['q']}\nA: {x['a']}" for x in qa[-6:]])  # last 6 pairs
    user_blob = (
        f"Target role (if any): {target_role or 'unknown'}\n\n"
        f"Current resume text:\n{resume_text}\n\n"
        f"Collected clarifications (recent):\n{history or 'None yet.'}\n\n"
        "Ask ONE next best question:"
    )
    return _chat(model, [
        {"role":"system","content": SYSTEM_QUESTIONER},
        {"role":"user","content": user_blob},
    ])

def generate_resume(model: str, resume_text: str, qa: List[dict], target_role: str) -> str:
    facts = "\n".join([f"- {x['a']}" for x in qa])
    user_blob = (
        f"{USER_GUIDE_FOR_GENERATOR}\n\n"
        f"Target role: {target_role or 'unspecified'}\n\n"
        f"Original resume:\n{resume_text}\n\n"
        f"Clarifications & facts from interview:\n{facts or 'None'}\n"
    )
    return _chat(model, [
        {"role":"system","content": SYSTEM_GENERATOR},
        {"role":"user","content": user_blob},
    ], max_tokens=1200, temperature=0.3)
