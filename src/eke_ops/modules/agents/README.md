# Agent scaffold

This directory reserves the requested boundaries for the agent, managed context, tools, middleware, channels, schedules, sandbox, identity, memory and evaluations. The example skill, channel, schedule and evaluation task are placeholders. The RAG graph in `rag.py` retrieves authorized evidence and either returns extractive text or abstains. No autonomous agent, scheduled job or evaluation is implemented.

The MCP server is a separate project, [EKE-MCP-Server](https://github.com/vantoan2905/EKE-MCP-Server). It exposes documents, `/chat/ask` and OCR as MCP tools by calling this API with each user's own bearer token, so this backend remains the only place that authorizes and audits access. `tools/` holds tool integrations used by the agent inside this backend; MCP tools are not declared here.

Agent dependencies belong in the backend project unless the agent becomes an independently released package. Agent settings and secrets belong in the shared `EKE-Server/.env` file. The root `.env.example` documents non-secret configuration; the local `.env` is ignored by Git.

`EKE-Server/evals/agents/harbor-job.json` is an empty placeholder, not a validated Harbor job configuration. Complete the job definition and replace the example task before attempting to run evaluations.
