#!/usr/bin/env python3
"""Client stdio interne : exécuté par le Python du serveur MCP cible (SDK 1.x ou 2.x)."""
from __future__ import annotations

import asyncio
import json
import os
import sys
from pathlib import Path

VARS = ("VOYAGE_DATA_DIR", "MYSQL_HOST", "MYSQL_PORT", "MYSQL_USER", "MYSQL_PASSWORD", "MYSQL_DATABASE")


def _sortie(res) -> tuple[object, bool]:
    contenu = getattr(res, "structuredContent", None)
    if contenu is None:
        contenu = getattr(res, "structured_content", None)
    if contenu is None:
        textes = [getattr(p, "text", "") for p in getattr(res, "content", [])]
        texte = "\n".join(t for t in textes if t)
        try:
            contenu = json.loads(texte)
        except (ValueError, TypeError):
            contenu = texte
    erreur = bool(getattr(res, "isError", getattr(res, "is_error", False)))
    return contenu, erreur


async def appeler(profile: str, serveur: str, outil: str, arguments: dict) -> dict:
    env = {k: os.environ[k] for k in VARS if k in os.environ}
    if profile == "classic":
        from mcp import ClientSession, StdioServerParameters
        from mcp.client.stdio import stdio_client

        params = StdioServerParameters(command=sys.executable, args=[serveur], env=env)
        sortie = sys.stderr if os.environ.get("A2A_VERBOSE") else open(os.devnull, "w")
        async with stdio_client(params, errlog=sortie) as (lecture, ecriture):
            async with ClientSession(lecture, ecriture) as session:
                await session.initialize()
                res = await session.call_tool(outil, arguments)
    elif profile == "2026":
        from mcp.client.client import Client
        from mcp.client.stdio import StdioServerParameters

        params = StdioServerParameters(command=sys.executable, args=[serveur], env=env, cwd=str(Path(serveur).parent))
        async with Client(params, mode="auto") as client:
            res = await client.call_tool(outil, arguments)
    else:
        raise ValueError(f"Profil MCP inconnu : {profile}")
    contenu, erreur = _sortie(res)
    return {"contenu": contenu, "erreur": erreur}


if __name__ == "__main__":
    profile, serveur, payload = sys.argv[1:4]
    donnees = json.loads(payload)
    resultat = asyncio.run(appeler(profile, serveur, donnees["outil"], donnees["arguments"]))
    print(json.dumps(resultat, ensure_ascii=False, default=str))
