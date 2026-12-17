# Security

- The scanner is **read-only**. It reads quotes and never places orders.
- It holds **no credentials**. Broker and FRED access is granted through
  claude.ai connectors; tokens never touch this repository.
- Never commit `.env` files, API keys, account numbers, or exported
  positions. `.gitignore` blocks the common patterns; `.env.example`
  documents variable names only.
- Browser `localStorage` keeps your filter settings and the last quote
  snapshot (`shortBoxLivePrefs`, `shortBoxLiveSnap`, `shortBoxLiveBench`).
  Clear site data on shared machines.
- Report a security issue by opening a private advisory on GitHub.
