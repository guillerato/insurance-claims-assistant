# ADR-0011: DocumentStorage interface with Cloudflare R2 (VPS) and Azure Blob Storage (Azure)

- **Status**: Accepted
- **Date**: 2026-12-19
- **Amended**: 2026-12-20 (pre-implementation architecture review)

## Context
Policy wording and claim documents must live outside the container. We want vendor independence at every layer.

## Decision
A `DocumentStorage` interface with three implementations: local (development and tests), Cloudflare R2 (S3-compatible API, private bucket of its own and a token scoped to that bucket) and Azure Blob Storage. Chosen by configuration.

## Alternatives considered
- **VPS disk**: lost when the container is recreated and unlike a real environment.
- **AWS S3**: valid through the same interface, but R2 has no egress fees.

## Consequences
- The agent does not know the provider; it only uses the interface.
- The interface is built in phase 2. In phase 1 there are no claim documents (claims arrive as JSON) and the only document, the policy wording, is read from the repository and shipped in the image.
