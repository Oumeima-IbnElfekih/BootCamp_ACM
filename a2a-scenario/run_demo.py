#!/usr/bin/env python3
"""Lance TOUT en une commande : démarre les 2 agents, joue le scénario, puis arrête les agents.
    python run_demo.py                 (non interactif : budget 120 €, confirmation automatique)
    python run_demo.py --interactif    (vous répondez vous-même aux questions)
    python run_demo.py --sans-date --poll
"""
import subprocess, sys, time, os, httpx
from pathlib import Path
ICI = Path(__file__).resolve().parent
interactif = "--interactif" in sys.argv
extra = [a for a in sys.argv[1:] if a != "--interactif"]
procs = [subprocess.Popen([sys.executable, str(ICI / f)], cwd=ICI) for f in ("agent_vols.py", "agent_hotels.py")]
try:
    for port in (9101, 9102):
        for _ in range(60):
            try:
                httpx.get(f"http://127.0.0.1:{port}/.well-known/agent-card.json", timeout=1); break
            except Exception:
                time.sleep(0.25)
        else:
            sys.exit(f"Agent sur le port {port} injoignable")
    auto = [] if interactif else ["--budget", "120", "--yes"] + (["--date-reponse", "2026-12-12"] if "--sans-date" in extra else [])
    sys.exit(subprocess.call([sys.executable, str(ICI / "assistant_voyage.py"), *auto, *extra], cwd=ICI))
finally:
    for p in procs:
        p.terminate()
