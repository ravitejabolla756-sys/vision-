# VisionGuard AI Agent Instructions

You are working on VisionGuard AI, a production-grade school safety platform. Treat every change as part of a long-lived system that must remain secure, maintainable, and scalable.

## Required Context Before Changes

Before making any code or documentation change:

1. Read the existing code and nearby files that the task touches.
2. Read and follow the current documents in `/docs`, especially:
   - `/docs/MVP_SCOPE.md`
   - `/docs/ARCHITECTURE_V1.md`
   - `/docs/API_CONVENTIONS.md`
   - `/docs/SECURITY_RULES.md`
   - `/docs/IMPLEMENTATION_CHECKLIST.md`
3. Identify whether the task affects product scope, database design, API contracts, tenant isolation, security, background processing, media retention, or Edge Agent behavior.
4. If the task would violate the MVP scope or architecture documents, stop and explain the conflict before changing code.

## Engineering Rules

- Read existing code before making changes.
- Avoid unrelated modifications.
- Stop after completing the requested task.
- Never automatically continue to the next development phase.
- Do not create placeholder business logic.
- Do not mock business logic in production paths.
- Use strict typing in TypeScript and Python.
- Keep files focused and below roughly 500 lines when practical.
- Separate UI, business logic, services, repositories, database models, utilities, constants, config, and theme.
- Prefer composition and reusable modules over duplication.
- Add or update tests with every feature or behavior change.

## Tenant And Security Rules

- Every tenant-scoped database row must include `organization_id` unless the architecture document explicitly marks it as global.
- Every tenant-scoped query must filter by `organization_id` from the authenticated context, not from user-controlled request bodies.
- Never expose secrets, passwords, tokens, API keys, signing keys, or RTSP credentials.
- Never hardcode credentials.
- Never log secrets, passwords, tokens, signed URLs, or RTSP credentials.
- Validate all input at API boundaries.
- Return safe error messages to clients and keep sensitive detail in protected server diagnostics only.

## Verification Rules

For every feature task, run the strongest relevant checks available:

- Formatting
- Linting
- Type checking
- Backend tests
- Frontend tests
- Builds
- Database migration checks when schema changes

Never ignore failing tests. If a check cannot be run, report why.

## Safety & Detector Confidence Rules

- Do not interpret detector confidence as calibrated probability or guaranteed accuracy.
- Report detector confidence only as a model-generated score.
- Always require human verification.
- Example required confidence wording:
  > “The local detector reported confidence 0.88. This is a model-specific score and does not guarantee real-world accuracy.”
- Do not expose model reasoning.
- Do not recommend weakening or automatically changing detection thresholds.
- Validate the Ollama response using the existing structured-output schema.

## Completion Report

Every final response must include:

- Changed files
- Verification commands run
- Any checks that failed or were skipped
- Security or architecture notes when relevant

