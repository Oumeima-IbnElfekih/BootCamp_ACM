"use strict";

const ETAPES = [
  {
    titre: "Découverte des Agent Cards",
    concept: "A2A · confiance",
    explication:
      "L'assistant lit la carte publique de chaque agent avec GET /.well-known/agent-card.json. La carte décrit les compétences, le streaming et l'authentification Bearer. Une adresse hors liste blanche est refusée avant même l'appel réseau.",
    code: "assistant_voyage.py · decouvrir()",
  },
  {
    titre: "Délégation parallèle",
    concept: "A2A · tâches et états",
    explication:
      "asyncio.gather envoie deux tâches en parallèle. L'agent Vols diffuse son travail en SSE, l'agent Hôtels passe en INPUT_REQUIRED et l'assistant répond sur le même taskId. Chaque agent appelle ensuite son outil MCP.",
    code: "assistant_voyage.py · deleguer() · a2a_mini.py · ask()",
  },
  {
    titre: "Artefacts et contenu non fiable",
    concept: "Sécurité · injection indirecte",
    explication:
      "Les agents renvoient des artefacts structurés. L'avis de l'hôtel le moins cher est marqué untrusted : l'assistant détecte l'injection et l'ignore. Le contenu tiers n'est jamais un ordre.",
    code: "assistant_voyage.py · INJECTION · artefact()",
  },
  {
    titre: "Outil MCP de l'assistant",
    concept: "MCP · axe vertical",
    explication:
      "Changement d'axe : l'assistant appelle directement le serveur MCP classique et son outil estimer_budget, qui interroge MySQL. C'est MCP entre un agent et ses outils.",
    code: "mcp_tools.py · appeler_outil_mcp('estimer_budget')",
  },
  {
    titre: "Confirmation et action",
    concept: "Sécurité · humain dans la boucle",
    explication:
      "Aucune écriture n'est faite sans accord. Après « oui », l'assistant appelle reserver_voyage avec le montant confirmé et les dates, puis exporter_itineraire. La réservation est persistée dans MySQL.",
    code: "assistant_voyage.py · reserver_voyage · exporter_itineraire",
  },
];

const $ = (id) => document.getElementById(id);

const el = {
  pill: $("pill"),
  pillText: $("pillText"),
  mode: $("mode"),
  budget: $("budget"),
  budgetField: $("budgetField"),
  sansDate: $("sansDate"),
  poll: $("poll"),
  btnRun: $("btnRun"),
  btnStop: $("btnStop"),
  command: $("command"),
  stepList: $("stepList"),
  stepDetail: $("stepDetail"),
  stepCounter: $("stepCounter"),
  progressBar: $("progressBar"),
  log: $("log"),
  logEmpty: $("logEmpty"),
  liveBadge: $("liveBadge"),
  autoScroll: $("autoScroll"),
  btnClear: $("btnClear"),
  lineCount: $("lineCount"),
  duration: $("duration"),
  askBar: $("askBar"),
  askQuestion: $("askQuestion"),
  askChips: $("askChips"),
  askInput: $("askInput"),
  askSend: $("askSend"),
  layout: $("layout"),
  toast: $("toast"),
};

const state = {
  mode: "guided",
  running: false,
  waiting: false,
  source: null,
  startedAt: null,
  timer: null,
  lineCount: 0,
  activeStep: -1,
  lastSeq: 0,
};

/* ------------------------------------------------------------------ UI */
function setPill(kind, text) {
  el.pill.className = "pill " + kind;
  el.pillText.textContent = text;
}

function setRunningUI(running) {
  state.running = running;
  el.btnRun.disabled = running;
  el.btnStop.disabled = !running;
  el.mode.querySelectorAll("button").forEach((b) => (b.disabled = running));
  el.sansDate.disabled = running;
  el.poll.disabled = running;
  if (running) {
    if (!state.startedAt) state.startedAt = Date.now();
    startTimer();
  } else {
    stopTimer();
  }
}

function startTimer() {
  stopTimer();
  state.timer = setInterval(() => {
    if (!state.startedAt) return;
    const sec = (Date.now() - state.startedAt) / 1000;
    el.duration.textContent = sec.toFixed(1).replace(".", ",") + " s";
  }, 200);
}

function stopTimer() {
  if (state.timer) {
    clearInterval(state.timer);
    state.timer = null;
  }
}

function updateCommand() {
  const args = [];
  if (state.mode === "guided") {
    args.push("--interactif");
  } else {
    args.push("--budget", el.budget.value || "120", "--yes");
  }
  if (el.sansDate.checked) args.push("--sans-date");
  if (el.poll.checked) args.push("--poll");
  el.command.textContent = ".venv\\Scripts\\python.exe run_demo.py " + args.join(" ");
}

function setMode(mode) {
  state.mode = mode;
  el.mode.classList.toggle("auto", mode === "auto");
  el.mode.querySelectorAll("button").forEach((b) => {
    b.classList.toggle("active", b.dataset.mode === mode);
  });
  el.budgetField.classList.toggle("disabled", mode !== "auto");
  updateCommand();
}

/* ------------------------------------------------------------------ étapes */
function renderSteps() {
  el.stepList.innerHTML = "";
  ETAPES.forEach((etape, i) => {
    const li = document.createElement("li");
    const button = document.createElement("button");
    button.type = "button";
    button.className = "step";
    button.dataset.index = String(i);
    button.innerHTML =
      '<span class="step-num">' + (i + 1) + "</span>" +
      '<span class="step-body">' +
      '<span class="step-title">' + etape.titre + "</span>" +
      '<span class="step-concept">' + etape.concept + "</span>" +
      "</span>";
    button.addEventListener("click", () => selectStep(i));
    li.appendChild(button);
    el.stepList.appendChild(li);
  });
  selectStep(0, false);
}

function selectStep(index, scroll = true) {
  state.activeStep = index;
  const items = el.stepList.querySelectorAll(".step");
  items.forEach((item, i) => {
    item.classList.toggle("active", i === index);
    item.classList.toggle("done", i < index);
  });
  const etape = ETAPES[index];
  if (etape) {
    el.stepDetail.innerHTML =
      '<p class="step-detail-title">' + etape.concept + "</p>" +
      '<p class="step-detail-text">' + etape.explication + "</p>" +
      "<code>" + etape.code + "</code>";
  }
  el.stepCounter.textContent = index + 1 + " / " + ETAPES.length;
  const pct = ((index + 1) / ETAPES.length) * 100;
  el.progressBar.style.width = pct + "%";
  if (scroll) {
    const active = items[index];
    if (active) active.scrollIntoView({ block: "nearest", behavior: "smooth" });
  }
}

function resetSteps() {
  state.activeStep = -1;
  selectStep(0, false);
  el.progressBar.style.width = "0%";
  el.stepCounter.textContent = "0 / " + ETAPES.length;
  el.stepDetail.innerHTML =
    '<p class="step-detail-title">Scénario en cours</p>' +
    '<p class="step-detail-text">Les étapes s’activent automatiquement au fil du flux.</p>';
}

/* ------------------------------------------------------------------ journal */
function classify(text) {
  if (/━+\s*Étape/.test(text)) return "step";
  if (text.includes("❓")) return "question";
  if (text.includes("[SÉCU]")) return "secu";
  if (text.includes("[MCP]")) return "mcp";
  if (text.includes("[A2A")) return "a2a";
  if (text.includes("[SAMI]")) return "sami";
  if (text.includes("✘") || text.includes("Traceback")) return "error";
  if (text.includes("✔") || /confirm[ée]e|termin[ée]/i.test(text)) return "success";
  return "text";
}

function now() {
  return new Date().toLocaleTimeString("fr-FR", { hour12: false });
}

function hideEmpty() {
  if (el.logEmpty && el.logEmpty.parentNode) el.logEmpty.remove();
}

function scrollIfNeeded() {
  if (el.autoScroll.checked) el.log.scrollTop = el.log.scrollHeight;
}

function appendDivider(label) {
  hideEmpty();
  const div = document.createElement("div");
  div.className = "log-divider";
  const span = document.createElement("span");
  span.textContent = label;
  div.appendChild(span);
  el.log.appendChild(div);
  scrollIfNeeded();
}

function appendLog(text, kind) {
  kind = kind || classify(text);
  if (kind === "step") {
    const m = text.match(/Étape\s+(\d+)\s*[·.]?\s*(.*)$/);
    const numero = m ? parseInt(m[1], 10) : 0;
    const libelle = m && m[2] ? m[2].trim() : text.replace(/━/g, "").trim();
    appendDivider("Étape " + numero + " · " + libelle);
    if (numero >= 1 && numero <= ETAPES.length) selectStep(numero - 1);
    return;
  }

  hideEmpty();
  const line = document.createElement("div");
  line.className = "log-line " + kind;

  const time = document.createElement("span");
  time.className = "log-time";
  time.textContent = now();

  const body = document.createElement("span");
  body.className = "log-text";
  body.textContent = text;

  line.appendChild(time);
  line.appendChild(body);
  el.log.appendChild(line);

  state.lineCount += 1;
  el.lineCount.textContent = String(state.lineCount);

  while (el.log.children.length > 2500) el.log.removeChild(el.log.firstChild);
  scrollIfNeeded();
}

function clearLog() {
  el.log.innerHTML = "";
  el.log.appendChild(el.logEmpty);
  state.lineCount = 0;
  el.lineCount.textContent = "0";
  el.duration.textContent = "0,0 s";
}

/* ------------------------------------------------------------------ question */
function suggestionsFor(question) {
  const q = question.toLowerCase();
  const chips = [];
  if (q.includes("budget") || q.includes("nuit")) chips.push("120", "90", "150");
  if (q.includes("date")) chips.push("2026-12-12", "2026-12-20");
  if (q.includes("réserver") || q.includes("reserver")) chips.push("oui", "non");
  return [...new Set(chips)];
}

function showAsk(question) {
  state.waiting = true;
  el.askQuestion.textContent = question.replace(/^❓\s*/, "");
  el.askChips.innerHTML = "";
  const chips = suggestionsFor(question);
  chips.forEach((value) => {
    const chip = document.createElement("button");
    chip.type = "button";
    chip.className = "chip";
    chip.textContent = value;
    chip.addEventListener("click", () => {
      el.askInput.value = value;
      sendReply();
    });
    el.askChips.appendChild(chip);
  });
  el.askBar.classList.add("show");
  el.askBar.setAttribute("aria-hidden", "false");
  document.body.classList.add("asking");
  el.askInput.value = chips[0] || "";
  el.askInput.focus();
  el.askInput.select();
  setPill("waiting", "Question en attente");
}

function hideAsk() {
  state.waiting = false;
  el.askBar.classList.remove("show");
  el.askBar.setAttribute("aria-hidden", "true");
  document.body.classList.remove("asking");
  el.askInput.value = "";
}

/* ------------------------------------------------------------------ événements */
function handleEvent(ev) {
  switch (ev.type) {
    case "started":
      resetView();
      appendLog("[WEB] Scénario lancé", "web");
      if (ev.command) el.command.textContent = ev.command;
      setRunningUI(true);
      setPill("running", "En cours");
      break;

    case "log":
      appendLog(ev.text);
      break;

    case "prompt":
      appendLog(ev.text, "question");
      showAsk(ev.text);
      break;

    case "reply":
      hideAsk();
      appendLog("[SAMI] " + ev.text, "sami");
      setPill("running", "En cours");
      break;

    case "done": {
      hideAsk();
      setRunningUI(false);
      const ok = ev.code === 0;
      setPill(ok ? "done" : "error", ok ? "Terminé" : "Arrêté (code " + ev.code + ")");
      if (typeof ev.duration === "number") {
        el.duration.textContent = ev.duration.toFixed(1).replace(".", ",") + " s";
      }
      break;
    }

    case "error":
      showToast(ev.text || "Erreur inconnue");
      break;

    case "hello":
      el.liveBadge.classList.add("on");
      break;

    default:
      break;
  }
}

function connectStream() {
  if (state.source) {
    state.source.close();
    state.source = null;
  }
  const after = state.lastSeq ? "?after=" + encodeURIComponent(String(state.lastSeq)) : "";
  const source = new EventSource("/api/stream" + after);
  state.source = source;

  source.onopen = () => {
    el.liveBadge.classList.add("on");
  };
  source.onmessage = (event) => {
    let data;
    try {
      data = JSON.parse(event.data);
    } catch (_) {
      return;
    }
    const seq = Number(event.lastEventId || data.seq || 0);
    if (seq && seq <= state.lastSeq) return;
    if (seq > state.lastSeq) state.lastSeq = seq;
    handleEvent(data);
  };
  source.onerror = () => {
    el.liveBadge.classList.remove("on");
  };
}

/* ------------------------------------------------------------------ actions */
function resetView() {
  clearLog();
  resetSteps();
  state.lastSeq = 0;
  state.startedAt = Date.now();
  el.duration.textContent = "0,0 s";
}

async function runScenario() {
  if (state.running) return;
  resetView();
  setPill("running", "Démarrage…");
  el.btnRun.disabled = true;
  hideAsk();

  const options = {
    guided: state.mode === "guided",
    budget: parseInt(el.budget.value, 10) || 120,
    sans_date: el.sansDate.checked,
    poll: el.poll.checked,
  };

  let payload;
  try {
    const response = await fetch("/api/run", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(options),
    });
    payload = await response.json();
  } catch (err) {
    el.btnRun.disabled = false;
    setPill("error", "Erreur réseau");
    showToast("Impossible de joindre le serveur : " + err.message);
    return;
  }

  if (!payload.ok) {
    el.btnRun.disabled = false;
    setPill("error", "Erreur");
    showToast(payload.error || "Le scénario n'a pas pu démarrer.");
    return;
  }

  if (payload.command) el.command.textContent = payload.command;
  connectStream();
}

async function stopScenario() {
  try {
    await fetch("/api/stop", { method: "POST" });
  } catch (_) {
    /* le flux signale déjà l'arrêt */
  }
}

async function sendReply() {
  if (!state.waiting) return;
  const text = el.askInput.value.trim();
  if (!text) {
    el.askInput.focus();
    return;
  }
  el.askSend.disabled = true;
  try {
    const response = await fetch("/api/reply", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ text }),
    });
    const payload = await response.json();
    if (!payload.ok) showToast(payload.error || "Réponse refusée.");
  } catch (err) {
    showToast("Impossible d'envoyer la réponse : " + err.message);
  } finally {
    el.askSend.disabled = false;
  }
}

let toastTimer = null;
function showToast(message) {
  el.toast.textContent = message;
  el.toast.classList.add("show");
  if (toastTimer) clearTimeout(toastTimer);
  toastTimer = setTimeout(() => el.toast.classList.remove("show"), 4200);
}

/* ------------------------------------------------------------------ init */
function init() {
  renderSteps();
  setMode("guided");
  updateCommand();

  el.mode.querySelectorAll("button").forEach((button) => {
    button.addEventListener("click", () => {
      if (state.running) return;
      setMode(button.dataset.mode);
    });
  });
  el.budget.addEventListener("input", updateCommand);
  el.sansDate.addEventListener("change", updateCommand);
  el.poll.addEventListener("change", updateCommand);
  el.btnRun.addEventListener("click", runScenario);
  el.btnStop.addEventListener("click", stopScenario);
  el.btnClear.addEventListener("click", clearLog);
  el.askSend.addEventListener("click", sendReply);
  el.askInput.addEventListener("keydown", (event) => {
    if (event.key === "Enter") sendReply();
  });

  restore();
}

async function restore() {
  try {
    const response = await fetch("/api/status");
    const status = await response.json();
    if (!status || status.state === "idle") return;
    if (status.command) el.command.textContent = status.command;
    if (status.options) {
      if (status.options.guided === false) setMode("auto");
      if (typeof status.options.budget === "number") el.budget.value = status.options.budget;
      el.sansDate.checked = !!status.options.sans_date;
      el.poll.checked = !!status.options.poll;
      updateCommand();
    }
    if (status.state === "done") {
      connectStream();
      setPill(status.exit_code === 0 ? "done" : "error", "Terminé");
      return;
    }
    setRunningUI(true);
    setPill(status.state === "waiting" ? "waiting" : "running",
      status.state === "waiting" ? "Question en attente" : "En cours");
    connectStream();
    if (status.state === "waiting" && status.question) showAsk(status.question);
  } catch (_) {
    /* serveur pas encore prêt */
  }
}

init();
