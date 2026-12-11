# Agent scaffold

This directory reserves the requested boundaries for the agent, managed context, tools, middleware, channels, schedules, sandbox, identity, memory and evaluations. The example skill, channel, schedule and evaluation task are placeholders. No agent, MCP server, scheduled job or evaluation is implemented.

`pyproject.toml` is a separate, dependency-free placeholder for future agent dependencies; the parent backend does not install or run it. `.env.example` documents where future settings belong. Copy it to `.env` for local configuration; `.env` is ignored by Git and must not contain committed secrets.

`evals/harbor-job.json` is an empty placeholder, not a validated Harbor job configuration. Complete the job definition and replace the example task before attempting to run evaluations.
