# Environment Configuration

All values are **variable names only** — never commit actual secrets or `.env` files to GitHub.

## Backend (`backend/.env`, template: `backend/.env.example`)

| Variable | Purpose | Default / Example |
|---|---|---|
| `APP_ENV` | Runtime environment (`development` / `production`) | `development` |
| `API_PREFIX` | API base path prefix | `/api/v1` |
| `FRONTEND_ORIGIN` | Allowed frontend origin for CORS | `http://localhost:3000` |
| `CORS_ORIGINS` | Comma-separated allowed CORS origins | `http://localhost:3000` |
| `SUPABASE_URL` | Supabase project URL | *(empty in template)* |
| `SUPABASE_JWKS_URL` | JWKS URL for verifying Supabase JWTs | *(empty in template)* |
| `SUPABASE_SERVICE_ROLE_KEY` | Backend-only Supabase service-role key | *(secret — never expose)* |
| `DATABASE_URL` | Supabase **Session Pooler** PostgreSQL URL (`port 5432`) | *(secret — never expose)* |
| `GROQ_API_KEY` | Groq API key for LLM & Whisper STT | *(secret — never expose)* |
| `GROQ_CHAT_MODEL` | Groq chat model name | `openai/gpt-oss-120b` |
| `GROQ_STT_MODEL` | Groq Whisper STT model name | `whisper-large-v3-turbo` |
| `GEMINI_API_KEY` | Google Gemini API key (embeddings/vision) | *(secret — never expose)* |
| `GEMINI_EMBEDDING_MODEL` | Embedding model name | `gemini-embedding-2` |
| `EMBEDDING_DIMENSION` | Vector dimension for `pgvector` HNSW index | `768` |
| `GEMINI_VISION_MODEL` | Optional vision model name | *(empty in template)* |
| `OPENROUTER_API_KEY` | Optional OpenRouter API key | *(secret — never expose)* |
| `OPENROUTER_MODEL` | Optional OpenRouter model name | *(empty in template)* |
| `LANGFUSE_PUBLIC_KEY` | Langfuse project public key | *(empty in template)* |
| `LANGFUSE_SECRET_KEY` | Langfuse project secret key | *(secret — never expose)* |
| `LANGFUSE_BASE_URL` | Langfuse API host URL | *(empty in template)* |
| `PHONE_OTP_PROVIDER` | Phone OTP provider (`mock` in dev) | *(empty in template)* |
| `PHONE_OTP_API_KEY` | Provider API key for real SMS OTP | *(secret — never expose)* |
| `SOCKET_CORS_ORIGINS` | Allowed Socket.IO CORS origins | `http://localhost:3000` |
| `DEMO_MODE` | Enables fixed dev tokens when `APP_ENV=development` | `true` |
| `DEMO_CLOCK` | Enables admin demo clock endpoint | `true` |
| `LLM_MODE` | `mock` for deterministic fallback or live mode | `mock` |
| `LLM_DAILY_REQUEST_LIMIT` | Daily LLM budget guard | `90` |
| `LLM_MAX_OUTPUT_TOKENS` | Max tokens per LLM response | `800` |

## Frontend (`frontend/.env`, template: `frontend/.env.example`)

| Variable | Purpose | Default / Example |
|---|---|---|
| `NEXT_PUBLIC_APP_URL` | Public URL of the Next.js app | `http://localhost:3000` |
| `NEXT_PUBLIC_API_URL` | FastAPI backend base URL | `http://localhost:8000` |
| `NEXT_PUBLIC_SUPABASE_URL` | Public Supabase project URL | *(empty in template)* |
| `NEXT_PUBLIC_SUPABASE_ANON_KEY` | Public Supabase anon/publishable key | *(empty in template)* |

## Security Notes

- Keep `SUPABASE_SERVICE_ROLE_KEY`, `DATABASE_URL`, LLM keys, and `LANGFUSE_SECRET_KEY` strictly on the backend.
- Do not override `DATABASE_URL` with `localhost:5432` when targeting Supabase Session Pooler.
- Dev tokens (`mock-dev-token`, etc.) are automatically disabled when `APP_ENV != "development"` or `DEMO_MODE != true`.
