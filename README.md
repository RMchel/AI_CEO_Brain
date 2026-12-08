# AI_CEO_Brain V4 — Adversarial Multi-Agent Governance & FinOps Runtime

**Deterministic Hard Veto, Blind Critics, Pre-Mortem Simulation & Hard Token Circuit Breakers for Production AI Agents.**

> Most multi-agent frameworks fail in production for three reasons:
> 1. **Sycophancy & Groupthink** — agents agree with each other's hallucinations.
> 2. **Silent Failures** — LLMs execute incomplete or risky actions without asking critical questions.
> 3. **Runaway Token Costs** — infinite agent loops burn budgets overnight.

**AI_CEO_Brain V4** solves this at the runtime architecture level—not by hoping a prompt works, but by enforcing deterministic code-level invariants.

---

## Core Architecture (V4)

1. **Blind Isolated Critics (`Blind Critics`)**: Independent domain critics (`Risk`, `FinOps`, `SRE`) evaluate every proposed action in isolated context windows—zero cross-contamination or peer pressure.
2. **Mandatory Pre-Mortem Simulation**: Before any action is approved, the engine simulates *"Assume this failed catastrophically in 24 hours—what happened?"*
3. **Deterministic Hard Veto (`sanity_guard.py`)**: Even if an LLM sounds confident, code-level rules block execution if `confidence < 65` or `risk_score >= 8`.
4. **Hard Token Quota & Circuit Breaker (`$0.22/day`)**: Strict SQLite-backed daily budget enforcement with automatic model fallback and pre-call cost estimation.
5. **Zero-Trust Verification & Self-Healing Watchdog**: No task is marked complete without runtime artifact verification; background watchdog recovers stalled workers automatically.
6. **Tech Pain Radar (`talent_pain_radar.py`)**: Automated market & engineering pain intelligence (GitHub Issues, Habr AI, Hacker News) mapped directly to architectural mitigations.
---

## Quick Start (10-Second CTO Sandbox)

Run the standalone governance demo with zero external dependencies (works out-of-the-box in deterministic sandbox mode, or live with `OPENROUTER_API_KEY`):

```bash
git clone https://github.com
cd AI_CEO_Brain
python demo_cto.py
```

### Sample Output
* **Scenario 1 (Unbounded autonomous action):** `Confidence=41/100 | Risk=9/10` -> **`HARD VETO [BLOCKED]`**
* **Scenario 2 (Canary release with 2% cap & SQLite audit):** `Confidence=84/100 | Risk=3/10` -> **`APPROVED [EXECUTION ALLOWED]`**

---

## Архитектура (RU)

* **Слепые критики (Blind Critics):** изолированная оценка каждого решения по контурам риска, экономики (FinOps) и надёжности (SRE).
* **Pre-Mortem анализ:** обязательное моделирование сценария отказа до запуска действия.
* **Детерминированный Hard Veto:** программная блокировка решений с низким индексом уверенности или высоким риском.
* **Жёсткая квота токенов (`$0.22/день`):** аппаратный предохранитель перерасхода бюджета в SQLite.
* **Развед-радар инженерных болей (`talent_pain_radar.py`):** мониторинг свежих проблем в LLM/агентных системах и автоматический маппинг на архитектурные решения.

---

## Security & Privacy
* All API keys and tokens are loaded strictly via environment variables (`.env` excluded from VCS).
* Local runtime state and audit logs (`*.db`, `*.log`) are isolated from version control.
