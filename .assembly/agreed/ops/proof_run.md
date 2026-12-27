# How ops/proof/run.py starts the proofs of screens (OPER-016)

- A proof of a screen is a file `portal/app/proof/<folder>/<name>.mjs` with `const PROVES = [...]`. A file directly in
  `portal/app/proof/` is a tool; when it changes, every proof of a screen runs.
- `PROOF_ENGINE` names the engine: `chromium`, `firefox` or `webkit`. A proof whose text has a line `// engines: all`
  is started three times, once with each; every other one with `chromium`.
- `PROOF_PICTURES` names a folder. `portal/app/proof/browser.mjs` stores a picture of the open pages there for every
  failed case. dev.yml sets it and stores the folder with the run when the step fails.
