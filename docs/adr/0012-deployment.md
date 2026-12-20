# ADR-0012: One Docker image deployed to the VPS (Dokploy) and Azure Container Apps (Terraform)

- **Status**: Accepted
- **Date**: 2026-12-19
- **Amended**: 2026-12-20 (pre-implementation architecture review)

## Context
We need an always-on, cheap demo, and to show deployment on a public cloud, as the job offer asks.

## Decision
- A single Docker image published to GitHub Container Registry.
- Permanent demo on the own VPS with Dokploy, which handles environment variables and HTTPS (Traefik). The VPS deployment starts as soon as the image exists, with only `/health`, so deployment problems surface early.
- Azure Container Apps defined with Terraform and deployed on demand from GitHub Actions.
- AWS (for example, ECS or App Runner) is mentioned as an equivalent alternative.

## Components per environment

| Component | VPS (Dokploy) | Azure | Different adapter? |
|---|---|---|---|
| App | Docker container | Azure Container Apps | No (same image) |
| Image registry | GitHub Container Registry | same | No |
| HTTPS | Traefik via Dokploy | built into Container Apps ingress | No |
| Database | Postgres container | Azure Database for PostgreSQL Flexible Server | No (connection string only) |
| Embeddings | FastEmbed in-process | FastEmbed in-process | No |
| Vector search | Qdrant (dense; hybrid with BM25 via FastEmbed if the phase-2 experiment supports it) | Azure AI Search | Yes |
| Document storage | Cloudflare R2 | Azure Blob Storage | Yes |
| Secrets | Dokploy environment variables | Key Vault with managed identity, exposed as env vars | No (app only reads env vars) |
| Mock policy API | second container | second Container App | No |
| LLM | Anthropic API | Anthropic API (Claude in Microsoft Foundry as an option) | No |
| Tracing and evals | Langfuse Cloud | Langfuse Cloud | No |
| Notifications | ntfy | ntfy | No |

Only vector search and document storage need two adapters; everything else is the same code with different configuration.

The table shows the phase-2 target. In phase 1 the VPS runs the app, the mock policy API, Postgres and Qdrant with dense search; the policy wording ships in the image, and Langfuse, ntfy, R2 and Azure are not used yet.

## Alternatives considered
- **Bicep or CloudFormation**: tied to one provider; Terraform covers both.
- **Kubernetes**: overkill for a single service.

## Consequences
- Configuration only through environment variables (12-factor).
- The Azure environment is torn down when not in use to avoid cost.
