#!/usr/bin/env python3
"""Interface web du scénario A2A « un week-end à Tunis ».

Ce serveur Starlette ne réécrit pas les agents : il démarre `run_demo.py`
(qui lance agent_vols.py, agent_hotels.py puis assistant_voyage.py), diffuse
sa sortie en temps réel (SSE) et transmet les réponses de l'utilisateur au
processus quand une question `❓` apparaît.

    .venv\\Scripts\\python.exe web\\server.py
    puis http://127.0.0.1:8000
"""
from __future__ import annotations

import asyncio
import json
import os
import queue
import subprocess
import sys
import threading
import time
from pathlib import Path

from starlette.applications import Starlette
from starlette.requests import Request
from starlette.responses import JSONResponse, StreamingResponse
from starlette.routing import Mount, Route
from starlette.staticfiles import StaticFiles

ICI = Path(__file__).resolve().parent
RACINE = ICI.parent
STATIC = ICI / "static"
PORT = int(os.environ.get("WEB_PORT", "8098"))


def choisir_python() -> str:
    """Le Python de l'environnement qui possède httpx (sinon celui du serveur)."""
    try:
        import httpx  # noqa: F401
        return sys.executable
    except ImportError:
        nom = "Scripts/python.exe" if os.name == "nt" else "bin/python"
        local = RACINE / ".venv" / nom
        return str(local) if local.exists() else sys.executable


def construire_commande(options: dict) -> list[str]:
    guide = bool(options.get("guided", True))
    sans_date = bool(options.get("sans_date", False))
    poll = bool(options.get("poll", False))
    try:
        budget = max(1, int(options.get("budget", 120)))
    except (TypeError, ValueError):
        budget = 120

    args: list[str] = []
    if guide:
        args.append("--interactif")
    else:
        args += ["--budget", str(budget), "--yes"]
    if sans_date:
        args.append("--sans-date")
    if poll:
        args.append("--poll")
    return [choisir_python(), str(RACINE / "run_demo.py"), *args]


class Scenario:
    """Un lancement de run_demo.py : sortie, questions, réponses, état."""

    def __init__(self, options: dict, loop: asyncio.AbstractEventLoop):
        self.options = options
        self.loop = loop
        self.command = construire_commande(options)
        self.clients: set[asyncio.Queue] = set()
        self.history: list[dict] = []
        self.seq = 0
        self.replies: queue.Queue[str] = queue.Queue()
        self._stop = threading.Event()
        self.proc: subprocess.Popen | None = None
        self.state = "starting"
        self.question = ""
        self.exit_code: int | None = None
        self.started_at = time.monotonic()
        self.ended_at: float | None = None

    # ------------------------------------------------------------------ diffusion
    def emit(self, event: dict) -> None:
        try:
            self.loop.call_soon_threadsafe(self._push, event)
        except RuntimeError:
            pass

    def _push(self, event: dict) -> None:
        self.seq += 1
        item = {"seq": self.seq, **event}
        self.history.append(item)
        if len(self.history) > 5000:
            del self.history[:1500]
        for q in list(self.clients):
            q.put_nowait(item)

    # ------------------------------------------------------------------ cycle de vie
    def start(self) -> None:
        env = os.environ.copy()
        env["PYTHONUNBUFFERED"] = "1"
        env["PYTHONIOENCODING"] = "utf-8"
        flags = subprocess.CREATE_NEW_PROCESS_GROUP if os.name == "nt" else 0
        self.proc = subprocess.Popen(
            self.command,
            cwd=str(RACINE),
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            encoding="utf-8",
            errors="replace",
            bufsize=1,
            env=env,
            creationflags=flags,
        )
        self.state = "running"
        self.emit({"type": "started", "command": self._commande_lisible(),
                   "options": self.options, "at": time.time()})
        threading.Thread(target=self._lire_sortie, daemon=True).start()

    def _commande_lisible(self) -> str:
        return " ".join(f'"{a}"' if " " in a else a for a in self.command)

    def _lire_sortie(self) -> None:
        proc = self.proc
        assert proc is not None
        tampon = ""
        try:
            while True:
                car = proc.stdout.read(1)  # type: ignore[union-attr]
                if not car:
                    break
                tampon += car
                if car == "\n":
                    ligne = tampon.rstrip("\r\n")
                    tampon = ""
                    if ligne.strip():
                        self.emit({"type": "log", "text": ligne})
                elif "❓" in tampon and tampon.endswith("> "):
                    self.question = tampon.strip()
                    tampon = ""
                    self.state = "waiting"
                    self.emit({"type": "prompt", "text": self.question})
                    reponse = None
                    while not self._stop.is_set():
                        try:
                            reponse = self.replies.get(timeout=0.2)
                            break
                        except queue.Empty:
                            continue
                    if reponse is None:
                        break
                    if proc.stdin:
                        proc.stdin.write(reponse + "\n")
                        proc.stdin.flush()
                    self.state = "running"
                    self.question = ""
                    self.emit({"type": "reply", "text": reponse})
        except (ValueError, OSError):
            pass
        finally:
            if tampon.strip():
                self.emit({"type": "log", "text": tampon.rstrip("\r\n")})
            try:
                code = proc.wait(timeout=15)
            except subprocess.TimeoutExpired:
                code = proc.poll()
            self.exit_code = code
            self.state = "done"
            self.ended_at = time.monotonic()
            self.emit({
                "type": "done",
                "code": code,
                "duration": round(self.ended_at - self.started_at, 1),
            })
            self._stop.set()

    def stop(self) -> None:
        self._stop.set()
        self.replies.put("")
        proc = self.proc
        if proc is None or proc.poll() is not None:
            return
        if os.name == "nt":
            subprocess.run(
                ["taskkill", "/PID", str(proc.pid), "/T", "/F"],
                capture_output=True,
            )
        else:
            proc.terminate()

    def resume(self) -> dict:
        duree = (self.ended_at or time.monotonic()) - self.started_at
        return {
            "state": self.state,
            "question": self.question,
            "command": self._commande_lisible(),
            "options": self.options,
            "exit_code": self.exit_code,
            "duration": round(duree, 1),
        }


STATE: dict = {"current": None, "lock": asyncio.Lock()}


def _sse(item: dict) -> str:
    return f"id: {item['seq']}\ndata: {json.dumps(item, ensure_ascii=False)}\n\n"


# ---------------------------------------------------------------------- API
async def api_run(request: Request) -> JSONResponse:
    try:
        options = await request.json()
        if not isinstance(options, dict):
            options = {}
    except Exception:
        options = {}

    async with STATE["lock"]:
        courant = STATE["current"]
        if courant is not None and courant.state in ("starting", "running", "waiting"):
            return JSONResponse(
                {"ok": False, "error": "Un scénario est déjà en cours."},
                status_code=409,
            )
        session = Scenario(options, asyncio.get_running_loop())
        STATE["current"] = session
        try:
            session.start()
        except Exception as exc:
            session.state = "done"
            return JSONResponse(
                {"ok": False, "error": f"{type(exc).__name__}: {exc}"},
                status_code=500,
            )
    return JSONResponse({"ok": True, "command": session._commande_lisible()})


async def api_reply(request: Request) -> JSONResponse:
    session: Scenario | None = STATE["current"]
    if session is None or session.state != "waiting":
        return JSONResponse(
            {"ok": False, "error": "Aucune question en attente."}, status_code=409
        )
    try:
        body = await request.json()
    except Exception:
        body = {}
    texte = str(body.get("text", "")).strip()
    if not texte:
        return JSONResponse(
            {"ok": False, "error": "Réponse vide."}, status_code=400
        )
    session.replies.put(texte)
    return JSONResponse({"ok": True})


async def api_stop(_: Request) -> JSONResponse:
    session: Scenario | None = STATE["current"]
    if session is None or session.state == "done":
        return JSONResponse({"ok": True, "message": "Aucun scénario en cours."})
    session.stop()
    return JSONResponse({"ok": True})


async def api_status(_: Request) -> JSONResponse:
    session: Scenario | None = STATE["current"]
    if session is None:
        return JSONResponse({"state": "idle"})
    return JSONResponse(session.resume())


async def api_stream(request: Request) -> StreamingResponse:
    session: Scenario | None = STATE["current"]
    raw_last = request.query_params.get("after") or request.headers.get("last-event-id") or 0
    try:
        last_id = int(raw_last)
    except (TypeError, ValueError):
        last_id = 0

    file_attente: asyncio.Queue = asyncio.Queue()
    historique: list[dict] = []
    if session is not None:
        historique = [e for e in session.history if e["seq"] > last_id]
        session.clients.add(file_attente)

    async def generer():
        try:
            yield f"data: {json.dumps({'type': 'hello', 'state': session.state if session else 'idle'})}\n\n"
            for item in historique:
                yield _sse(item)
            while True:
                try:
                    item = await asyncio.wait_for(file_attente.get(), timeout=15)
                except asyncio.TimeoutError:
                    yield ": ping\n\n"
                    continue
                yield _sse(item)
        finally:
            if session is not None:
                session.clients.discard(file_attente)

    return StreamingResponse(
        generer(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


async def index(_: Request):
    from starlette.responses import FileResponse

    return FileResponse(STATIC / "index.html")


app = Starlette(
    routes=[
        Route("/api/run", api_run, methods=["POST"]),
        Route("/api/reply", api_reply, methods=["POST"]),
        Route("/api/stop", api_stop, methods=["POST"]),
        Route("/api/status", api_status, methods=["GET"]),
        Route("/api/stream", api_stream, methods=["GET"]),
        Mount("/static", app=StaticFiles(directory=str(STATIC)), name="static"),
        Route("/", index),
    ]
)


if __name__ == "__main__":
    import uvicorn

    print("=" * 70)
    print(" Interface web A2A · Agence Voyage Tunis")
    print(f" Ouvrez http://127.0.0.1:{PORT}")
    print(" MySQL/XAMPP doit être démarré ; ports agents 9101 / 9102 libres.")
    print("=" * 70)
    uvicorn.run(app, host="127.0.0.1", port=PORT, log_level="warning")
