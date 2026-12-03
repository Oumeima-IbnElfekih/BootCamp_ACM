"""
a2a_mini.py : mini-framework A2A PÉDAGOGIQUE (Starlette) partagé par les agents
================================================================================
Il implémente, de façon SIMPLIFIÉE, les notions du cours A2A (spécification 1.0.x, a2a-protocol.org) :

  • Agent Card publique        GET  /.well-known/agent-card.json
  • JSON-RPC sur HTTP          POST /a2a   méthodes : SendMessage, SendStreamingMessage (SSE), GetTask, CancelTask
  • Task + états               SUBMITTED -> WORKING -> (INPUT_REQUIRED) -> COMPLETED | FAILED | CANCELED | REJECTED
  • Message / Part / Artifact  texte (« text ») et données structurées (« data »)
  • Authentification Bearer    déclarée dans la carte ; UN jeton par agent (un jeton par saut)
  • Reprise d'une tâche        un message qui porte le même taskId reprend la tâche en INPUT_REQUIRED

Ce n'est PAS le SDK officiel et la forme JSON est simplifiée : pour la production, utilisez le SDK A2A officiel et
vérifiez les champs sur https://a2a-protocol.org .
"""
from __future__ import annotations

import asyncio, json, time, uuid
from typing import Awaitable, Callable

from starlette.applications import Starlette
from starlette.requests import Request
from starlette.responses import JSONResponse, StreamingResponse
from starlette.routing import Route

VERSION = "1.0"
TERMINAUX = {"COMPLETED", "FAILED", "CANCELED", "REJECTED"}


def _ts() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


class Task:
    """Une tâche suivie : identifiant, contexte, état, historique d'artefacts."""
    def __init__(self, context_id: str | None):
        self.id = "task-" + uuid.uuid4().hex[:8]
        self.context_id = context_id or "ctx-" + uuid.uuid4().hex[:6]
        self.state = "SUBMITTED"
        self.status_message: str | None = None
        self.artifacts: list[dict] = []
        self.queue: asyncio.Queue = asyncio.Queue()    # événements pour le streaming
        self.worker: asyncio.Task | None = None
        self.pending_input: asyncio.Future | None = None
        self.input_data: dict = {}                      # ce que l'agent a déjà compris (reprise)

    def snapshot(self) -> dict:
        st = {"state": "TASK_STATE_" + self.state, "timestamp": _ts()}
        if self.status_message:
            st["message"] = {"role": "ROLE_AGENT", "parts": [{"text": self.status_message}]}
        return {"id": self.id, "contextId": self.context_id, "status": st, "artifacts": self.artifacts}

    def set(self, state: str, text: str | None = None):
        self.state, self.status_message = state, text
        self.queue.put_nowait(self.snapshot())

    def add_artifact(self, name: str, parts: list[dict], meta: dict | None = None):
        a = {"artifactId": f"art-{len(self.artifacts) + 1}", "name": name, "parts": parts}
        if meta:
            a["metadata"] = meta
        self.artifacts.append(a)


# Signature d'un agent : async def work(task, text, data) ; il appelle task.set()/task.add_artifact()
# et se termine par task.set("COMPLETED") — ou demande une précision avec « await ask(task, question) ».
Work = Callable[[Task, str, dict], Awaitable[None]]


async def ask(task: Task, question: str) -> tuple[str, dict]:
    """INPUT_REQUIRED : pose une question au client et ATTEND sa réponse (message qui reprend le même taskId)."""
    loop = asyncio.get_running_loop()
    task.pending_input = loop.create_future()
    task.set("INPUT_REQUIRED", question)
    return await task.pending_input


def build_app(card: dict, work: Work, token: str) -> Starlette:
    tasks: dict[str, Task] = {}

    def rpc_err(rid, code, msg, http=200):
        return JSONResponse({"jsonrpc": "2.0", "id": rid, "error": {"code": code, "message": msg}}, status_code=http)

    async def agent_card(_: Request):                      # PUBLIC : jamais de secret dans la carte
        return JSONResponse(card)

    async def runner(task: Task, text: str, data: dict):
        try:
            task.set("WORKING", "Traitement en cours")
            await work(task, text, data)
            if task.state not in TERMINAUX:
                task.set("COMPLETED")
        except asyncio.CancelledError:
            task.set("CANCELED", "Annulée par le client")
        except Exception as exc:                            # échec propre : état FAILED + message clair
            task.set("FAILED", f"{type(exc).__name__}: {exc}")
        finally:
            task.queue.put_nowait(None)                     # fin du flux

    def extraire(message: dict) -> tuple[str, dict]:
        txt = " ".join(p["text"] for p in message.get("parts", []) if "text" in p)
        data: dict = {}
        for p in message.get("parts", []):
            if isinstance(p.get("data"), dict):
                data.update(p["data"])
        return txt, data

    async def a2a(request: Request):
        try:
            body = await request.json()
        except Exception:
            return rpc_err(None, -32700, "JSON invalide", 400)
        rid, method, params = body.get("id"), body.get("method"), body.get("params") or {}
        # --- Sécurité : un jeton Bearer propre à CET agent --------------------------------------------------
        if request.headers.get("authorization") != f"Bearer {token}":
            return JSONResponse({"error": "unauthorized", "hint": "Jeton Bearer requis (voir securitySchemes dans l'Agent Card)"},
                                status_code=401, headers={"WWW-Authenticate": "Bearer"})
        v = request.headers.get("a2a-version")
        if v and v != VERSION:
            return rpc_err(rid, -32009, f"VersionNotSupported : {v} (supporté : {VERSION})")

        if method in ("SendMessage", "SendStreamingMessage"):
            msg = params.get("message") or {}
            if msg.get("role") != "ROLE_USER" or not msg.get("parts"):
                return rpc_err(rid, -32602, "message.role=ROLE_USER et message.parts[] requis")
            text, data = extraire(msg)
            tid = msg.get("taskId")
            if tid:                                           # ---- REPRISE d'une tâche (INPUT_REQUIRED)
                task = tasks.get(tid)
                if not task:
                    return rpc_err(rid, -32001, f"TaskNotFound : {tid}")
                if task.state != "INPUT_REQUIRED" or not task.pending_input:
                    return rpc_err(rid, -32002, f"UnsupportedOperation : la tâche est en état {task.state}")
                while not task.queue.empty():                     # purge les événements anciens (mode polling)
                    task.queue.get_nowait()
                task.set("WORKING", "Réponse reçue")
                task.pending_input.set_result((text, data))
            else:                                             # ---- NOUVELLE tâche
                task = Task(msg.get("contextId"))
                tasks[task.id] = task
                task.worker = asyncio.create_task(runner(task, text, data))
            retour_immediat = bool((params.get("configuration") or {}).get("returnImmediately"))

            if method == "SendStreamingMessage":              # ---- SSE : un événement par changement d'état
                async def flux():
                    while True:
                        ev = await task.queue.get()
                        if ev is None:
                            break
                        yield f"data: {json.dumps({'jsonrpc': '2.0', 'id': rid, 'result': ev}, ensure_ascii=False)}\n\n"
                        if ev["status"]["state"].replace("TASK_STATE_", "") in TERMINAUX | {"INPUT_REQUIRED"}:
                            break
                return StreamingResponse(flux(), media_type="text/event-stream")

            if retour_immediat:                               # ---- l'appelant fera du polling avec GetTask
                await asyncio.sleep(0.05)
                return JSONResponse({"jsonrpc": "2.0", "id": rid, "result": task.snapshot()})
            while True:                                       # ---- requête/réponse : on attend un état stable
                ev = await task.queue.get()
                if ev is None or ev["status"]["state"].replace("TASK_STATE_", "") in TERMINAUX | {"INPUT_REQUIRED"}:
                    return JSONResponse({"jsonrpc": "2.0", "id": rid, "result": task.snapshot()})

        if method in ("GetTask", "CancelTask"):
            task = tasks.get(params.get("id", ""))
            if not task:
                return rpc_err(rid, -32001, f"TaskNotFound : {params.get('id')}")
            if method == "CancelTask":
                if task.state in TERMINAUX:
                    return rpc_err(rid, -32002, f"TaskNotCancelable : état terminal {task.state}")
                if task.worker:
                    task.worker.cancel()
                    await asyncio.sleep(0.05)
            return JSONResponse({"jsonrpc": "2.0", "id": rid, "result": task.snapshot()})

        return rpc_err(rid, -32601, f"Method not found : {method}")

    return Starlette(routes=[Route("/.well-known/agent-card.json", agent_card), Route("/a2a", a2a, methods=["POST"])])
