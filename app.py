import os
from aiohttp import web
from resume_flow import get_session, new_session_id, extract_text, next_question, generate_resume

HERE = os.path.dirname(__file__)
TPL = os.path.join(HERE, "templates", "index.html")
COOKIE = "sid"

def _sid(request: web.Request) -> str:
    sid = request.cookies.get(COOKIE)
    if not sid:
        sid = new_session_id()
    get_session(sid)  # ensure exists
    return sid

async def index(request):
    sid = _sid(request)
    with open(TPL, "r", encoding="utf-8") as f:
        html = f.read()
    resp = web.Response(text=html, content_type="text/html")
    if COOKIE not in request.cookies:
        resp.set_cookie(COOKIE, sid, httponly=True, secure=False, samesite="Lax")
    return resp

async def upload_resume(request):
    sid = _sid(request)
    session = get_session(sid)
    reader = await request.multipart()
    field = await reader.next()
    if not field or field.name != "resume":
        return web.Response(text="<div class='card error'>No file uploaded.</div>", content_type="text/html", status=400)
    filename = field.filename or "resume.txt"
    content = await field.read(decode=False)
    text = extract_text(filename, content).strip()
    if not text:
        return web.Response(text="<div class='card error'>Could not read that file.</div>", content_type="text/html", status=400)
    session["resume_text"] = text

    post_data = await request.post()
    session["target_role"] = (post_data.get("target_role") or "").strip()

    q = next_question("gpt-4o-mini", session["resume_text"], session.get("qa", []), session.get("target_role",""))
    return web.Response(text=f"<div class='card question'><strong>Question:</strong> {q}</div>", content_type="text/html")

async def answer_question(request):
    sid = _sid(request)
    session = get_session(sid)
    data = await request.post()
    answer = (data.get("answer") or "").strip()
    if not answer:
        return web.Response(text="", content_type="text/html")
    last_q = (data.get("last_q") or "").strip()
    if last_q:
        session["qa"].append({"q": last_q, "a": answer})
    q = next_question("gpt-4o-mini", session["resume_text"], session.get("qa", []), session.get("target_role",""))
    html = (
      f"<div class='card qa'><div class='q'><b>Q:</b> {last_q}</div>"
      f"<div class='a'><b>A:</b> {answer}</div></div>"
      f"<div class='card question'><strong>Question:</strong> {q}</div>"
    )
    return web.Response(text=html, content_type="text/html")

async def generate(request):
    sid = _sid(request)
    session = get_session(sid)
    if not session["resume_text"]:
        return web.Response(text="<div class='card error'>Please upload a resume first.</div>", content_type="text/html", status=400)
    improved = generate_resume("gpt-4o-mini", session["resume_text"], session.get("qa", []), session.get("target_role",""))
    return web.Response(text=f"<pre class='card resume'>{improved}</pre>", content_type="text/html")

def create_app():
    app = web.Application(client_max_size=16*1024*1024)
    app.add_routes([
        web.get("/", index),
        web.post("/upload", upload_resume),
        web.post("/answer", answer_question),
        web.post("/generate", generate),
        web.static("/static", os.path.join(HERE, "static")),
    ])
    return app

if __name__ == "__main__":
    port = int(os.environ.get("PORT", "8080"))
    web.run_app(create_app(), host="0.0.0.0", port=port)
