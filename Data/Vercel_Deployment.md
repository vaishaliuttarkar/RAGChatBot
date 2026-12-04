# Vercel Deployment Notes

## What went wrong

The first deployment failed with:

```text
E1101: [LAMBDA_SIZE_EXCEEDED] Total bundle size (5735.12 MB)
exceeds the maximum function size.
```

Vercel installed the old `backend/requirements.txt`, which included
`sentence-transformers`. On Linux that pulls PyTorch plus CUDA libraries into
the function bundle. Vercel's standard Python function limit is **500 MB**
(Large Functions beta allows more, but the app does not need it).

## What changed

| Before | After |
|---|---|
| `sentence-transformers` (PyTorch, ~5.7 GB bundle) | `fastembed` ONNX runtime (~90 MB model) |
| `backend/requirements.txt` only | root `requirements.txt` (slim runtime) + `requirements-dev.txt` |
| No Python version | `.python-version` = `3.12` |
| No Vercel entrypoint | root `app.py` exposing `backend.app:app` |
| `chroma_db/` gitignored | `chroma_db/` committed and copied to `/tmp` at runtime |
| No model prefetch | `backend/scripts/prefetch_model.py` run by the Vercel build |
| Ingestion localhost check only | `/api/ingest` disabled on Vercel |

## Deploy steps

1. Push the refactored files to GitHub.
2. In Vercel, import the repository (or redeploy the existing project).
   - **Root Directory:** leave blank (repository root). If it is set to
     `backend`, clear it so Vercel can see root `app.py` and `requirements.txt`.
   - **Build & Development Settings:** remove any old Build Command or Install
     Command overrides so `vercel.json` is used.
   - **Functions:** if Fluid compute is enabled, set memory to at least
     **1024 MB** (2048 MB if available). ONNX inference plus Chroma can exceed
     a 512 MB limit.
3. Add the environment variable:

   ```text
   GROQ_API_KEY = <your Groq key>
   ```

   Optionally set `GROQ_MODEL` (default: `qwen/qwen3.8-27b`).
4. Redeploy. Vercel will:
   - install `requirements.txt`
   - run `python -m backend.scripts.prefetch_model`
   - bundle `backend/`, `frontend/`, `chroma_db/`, and `models/`
   - detect the FastAPI `app` from `app.py`
5. Check the deployment:

   ```text
   GET https://<your-project>.vercel.app/api/health
   ```

   Expected: `ready: true` and `vector_count: 157`.

## Runtime behavior on Vercel

Vercel's function filesystem is read-only except for `/tmp`. The app handles
this automatically:

- `chroma_db/` is copied to `/tmp/chroma_db` once per function instance.
- `models/` is copied to `/tmp/fastembed_cache` once per function instance.
- The first request after a cold start may be slower while these copies happen.
- `/api/ingest` returns `403` because serverless deployments cannot rebuild the
  index in place.

## Optional: Chroma Cloud

The default deployment uses the committed local index. To use Chroma Cloud
instead, set:

```env
CHROMA_MODE=cloud
CHROMA_API_KEY=...
CHROMA_TENANT=...
CHROMA_DATABASE=...
```

Then populate the cloud collection once from a local machine:

```powershell
$env:CHROMA_MODE='cloud'
$env:CHROMA_API_KEY='...'
$env:CHROMA_TENANT='...'
$env:CHROMA_DATABASE='...'
.\.venv\Scripts\python.exe -m backend.scripts.ingest
```

## If the build still fails

- **`No Python version specified`** — `.python-version` is committed; redeploy
  from the latest commit.
- **Bundle still too large** — confirm Vercel is using the root
  `requirements.txt` and that `backend/requirements.txt` is gone. Do not add
  `sentence-transformers`, `torch`, or `transformers` back to runtime deps.
- **Model download fails during build** — run
  `python -m backend.scripts.prefetch_model` locally once, confirm the model
  loads, then retry the deployment. The build needs network access to
  Hugging Face.
- **`ready: false`** — check that `GROQ_API_KEY` is set and that `chroma_db/`
  was committed (`git ls-files chroma_db`).
