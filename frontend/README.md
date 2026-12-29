# Web app

React and TypeScript, served by the backend in production. The design is in [docs/ARCHITECTURE.md](../docs/ARCHITECTURE.md).

```
npm ci
npm run dev        # http://localhost:5173, passes /api to the backend on port 8400
npm run check      # types, lint, unit tests and build
npm run test:e2e   # browser tests against a real backend
```

`src/shared/api/schema.d.ts` is generated from `contracts/openapi.yaml`. Run `npm run api` after changing the contract.
