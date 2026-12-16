## Quick start

Use Python 3.10+ as `python3`, Git and one agent. [Claude Code](docs/install.md#claude-code) · [Hermes](docs/install.md#hermes) · [Try once](docs/install.md#pi)

**Pi** runs extension code. [Review the source](extensions/tiltrank.ts) first. In your shell, install for your account and check the list for `tomkabel/tiltrank`.

```sh
pi install git:github.com/tomkabel/tiltrank
pi list
```

Start Pi. Send this in chat.

> /skill:tiltrank Pick a queue for our job runner. We run Postgres. Compare a Postgres table using SKIP LOCKED, a Postgres advisory lock and a new RabbitMQ service. Keep our current infrastructure.

Look for RabbitMQ to drop out before scoring. You make the final pick.

[Check installation status, update or remove](docs/install.md)
