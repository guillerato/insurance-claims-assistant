# Simulated policy API

At a real insurer the policies live in another system. This service plays that system, so the assistant has to deal with a real HTTP dependency and its failures. All policies are fictitious.

It shares no code with `claims_assistant`. It runs from the same Docker image, with a different command.

| Endpoint | Answer |
|---|---|
| `GET /policies/{policy_id}` | The policy from `data/policies/`, or 404 if there is none with that ID |
| `GET /health` | `{"status": "ok"}` |

## Failure mode

Off by default. When it is on, three reserved policy IDs always behave the same way. Nothing is random, so evals and the demo are repeatable. All other policies work as usual.

| Policy ID | Failure mode on | Failure mode off |
|---|---|---|
| `POL-9500` | HTTP 500 | 404 |
| `POL-9504` | Waits 30 s, then HTTP 504. The assistant's client stops waiting long before that | 404 |
| `POL-9200` | Waits 1 s, then returns the policy | Returns the policy |

### Turn it on with Docker Compose

Set the variable in the shell:

```bash
POLICY_API_FAILURE_MODE=true docker compose up --build
```

Or add `POLICY_API_FAILURE_MODE=true` to the `.env` file at the repo root. Compose reads that file and passes the value to the container.

### Turn it on when running uvicorn by hand

Set the variable in the shell. **This service does not read `.env`**, so a value there has no effect:

```bash
POLICY_API_FAILURE_MODE=true uv run uvicorn --factory mock_services.policy_api.app:create_app --port 8001
```

### Check it

Both ways serve on port 8001:

```bash
curl -i http://localhost:8001/policies/POL-9500
```

This answers 500 with failure mode on and 404 with it off.

## Settings

Environment variables only.

| Variable | Default | Meaning |
|---|---|---|
| `POLICY_API_FAILURE_MODE` | `false` | Turns failure mode on |
| `POLICY_API_POLICIES_DIR` | `data/policies` | Folder with the policy files, relative to the working directory. The service does not start if it has none |
