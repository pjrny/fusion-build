# Hosting, Compute & Storage Audit (Google Cloud + Connected Plugins)

**Audit date:** 2026-12-29 (America/Chicago)
**Hard rule followed:** Read-only/list calls only. Zero resources, projects, databases, DNS records, buckets, or properties were created, modified, or paid for. All free-tier figures below were verified on official vendor pricing pages on **2026-12-29**.

---

## 1. Primary Architecture: Google AI Studio + Google Cloud (Plan Only — Not Provisioned)

| Service | Role in Fusion Build | Verified Always-Free Tier (Official GCP Docs, 2026-12-29) | Cost Gate / Rule |
|---|---|---|---|
| **Google AI Studio (Build Mode)** | Workbench UI, Node.js server development, GitHub sync, Gemini research assistant | Free tier in AI Studio (subject to Gemini API rate limits); GCP Free Trial offers $300 / 90 days for new billing accounts | Workbench only — never run heavy physics inside preview runtime |
| **Cloud Run (Services)** | Private API + Tier-0 exact kernel | 2M requests/mo, 360,000 GB-sec memory, 180,000 vCPU-sec, 1 GB NA egress/mo | Set max instances + admission ceiling |
| **Cloud Run Jobs** | Isolated Tier-1/2 solver containers (TORAX, PROCESS, FreeGS, DESC, OpenMC, FESTIM) | Billed per vCPU-sec / GB-sec (covered by Cloud Run free quota / budget cap) | CPU-first; hard per-job CPU-sec & USD cap |
| **Firebase Auth + Firestore** | User auth, scenario manifests, job status, dashboard projections | 1 GiB storage, 50k reads/day, 20k writes/day, 20k deletes/day, 10 GiB egress/mo | Never store per-tick pixel states in Firestore |
| **Cloud Storage (GCS)** | Versioned input datasets, solver artifacts, receipts, SHA-256 manifests | 5 GB-mo regional (`us-east1`, `us-west1`, `us-central1`), 5k Class A, 50k Class B, 100 GB NA egress/mo | Object versioning ON |
| **Pub/Sub / Cloud Tasks** | Controlled job queue & event fanout | Pub/Sub: 10 GiB messages/mo free | Idempotent settlement; never use HTTP queues for tight numerical coupling |
| **Secret Manager** | Scoped worker credentials (env var NAMES only in repo) | 6 active secret versions/mo, 10,000 access ops/mo | Zero secret values in code or prompts |
| **Cloud Batch / Cloud SQL / BigQuery** | Optional later (Phase P7+ for large sweeps / HPC / analytics) | BigQuery has free query/storage tier; Cloud SQL has no always-free tier | **Disabled in P0–P6**; require explicit operator budget sign-off |

*Source verified 2026-12-29:* [Google Cloud Free Program](https://cloud.google.com/free/docs/free-cloud-features). **Important:** Google Cloud billing alerts alone do **not** stop spend — Phase P7 enforces an in-app job admission ceiling before dispatching any Cloud Run Job.

---

## 2. Cloudflare & DNS Live Findings (Read-Only Audit, 2026-12-29)

- **DNS Authority Check (via Cloudflare DoH `NS` lookup):**
  - `pjrny.com` → `ns43.domaincontrol.com`, `ns44.domaincontrol.com` (**GoDaddy DNS**, NOT Cloudflare).
  - `patronjourney.com` → `ns45.domaincontrol.com`, `ns46.domaincontrol.com` (**GoDaddy DNS**, NOT Cloudflare).
- **Cloudflare API (`Message@pjrny.com`, account `0adfeaaccd1d2cfa389d7bcd33b55ee4`):**
  - **Existing Workers (28):** includes `hybrid-agent-gateway`, `voidcity`, `flywheel-overview`, `flywheel-free-check`, `df2-overnight-pilot`, `qco-dbe-ecsim`, `lingua-mortalis`, `assetidprotocol`.
  - **Existing D1 databases (8):** includes `hybrid-agent-messages`, `voidcity`, `df2-taxonomy-review`, `asset-registry`.
  - **Existing R2 buckets (2):** `hybrid-agent-research`, `asset-passport-files`.
  - **Zones:** only `festival.marketing` (`pending`).
- **Cloudflare Free Tier (verified 2026-12-29):**
  - **Workers Free:** 100,000 requests/day, 10 ms CPU/invocation, unlimited static assets ([Cloudflare Workers Pricing](https://developers.cloudflare.com/workers/platform/pricing/)).
  - **R2 Free:** 10 GB-month storage/mo, 1M Class A ops/mo, 10M Class B ops/mo, **$0 egress** ([Cloudflare R2 Pricing](https://developers.cloudflare.com/r2/pricing/)).
  - **D1 Free:** 5M rows read/day, 100k rows written/day, 5 GB total storage, 10 databases ([Cloudflare D1 Pricing](https://developers.cloudflare.com/d1/platform/pricing/)).
- **Verdict:** **USE** as the messaging hub (`hybrid-agent-gateway`) and zero-egress artifact mirror (`hybrid-agent-research` R2 bucket). Do **not** run heavy Python/C++ fusion physics on Workers (10 ms CPU limit).

---

## 3. Connected Plugin & Connector Verdict Table

| Plugin / Service | Live Connector Status (Read-Only Check) | What It Can Do for Fusion Build | Verified Free Tier (Official Page, 2026-12-29) | Can Connector Provision? | Verdict |
|---|---|---|---|---|---|
| **Cloudflare** (API / Workers / R2 / D1) | Connected via API token; `Message@pjrny.com` holds HAG, `voidcity`, `hybrid-agent-research` R2, `hybrid-agent-messages` D1 | Primary Hybrid Hub transport + zero-egress secondary artifact store (R2) + lightweight metadata index (D1) | Workers: 100k req/day, 10 ms CPU; R2: 10 GB/mo, $0 egress; D1: 5 GB, 5M reads/day ([Workers](https://developers.cloudflare.com/workers/platform/pricing/), [R2](https://developers.cloudflare.com/r2/pricing/), [D1](https://developers.cloudflare.com/d1/platform/pricing/)) | Yes (via Wrangler/API — **not used here**) | **USE** (Hub + R2 artifact mirror) |
| **Hugging Face** (`user-huggingface-skills`) | Connected as `atxdelay` (`is_pro: false`, scopes include `write-repos`, `jobs`) | **Best secondary home for the public NSF fusion dataset** (Parquet/JSONL + Dataset Viewer + DOI-ready dataset card) and optional interactive Gradio/Docker Space | Public repos: best-effort free storage & CDN; Private repos: 100 GB free ([HF Storage Limits](https://huggingface.co/docs/hub/en/storage-limits), [HF Pricing](https://huggingface.co/pricing)) | Yes (`createRepo`, `hfFsWrite`, `dynamicSpace`, `hfJobs`) | **USE** (Primary open dataset host + public demo Space) |
| **Supabase** (`user-supabase`) | Connected to `pjrny's Org` (`lwbfahpipvqbcsurjewp`), **0 projects** | Secondary relational Postgres ledger for simulation runs, parameter sweeps, and provenance queries (alternative/backup to Cloud SQL, which has no always-free tier) | 500 MB DB, 50k MAU, 5 GB egress, max 2 active projects; **pauses after 1 week inactivity** ([Supabase Pricing](https://supabase.com/pricing)) | Yes (project creation/migrations — **not run**) | **USE** (Secondary Postgres run ledger; watch 1-week pause) |
| **Vercel** (`user-vercel`) | Connected to team `p` (`p-0203`, Hobby plan), **0 projects** | Secondary static/Next.js frontend mirror for a public Fusion Observatory / Dataset Explorer (e.g. `fusion.pjrny.com`) | Hobby: free non-commercial, 100 GB bandwidth/mo, custom domain ([Vercel Pricing](https://vercel.com/pricing)) | Yes (deployment/project tools — **not run**) | **MAYBE** (Good secondary UI mirror if not using Firebase Hosting/CF Pages; Hobby is non-commercial) |
| **Tailscale** (`Tailscale`) | **`needsAuth`** (0 tools). Wolf already runs Tailscale Serve at `https://wolf.tail910e06.ts.net/` (tailnet-only, Funnel OFF) | Private WireGuard mesh connecting TESTIVAL PC, Wolf laptop, and Mac as **free local CPU solver workers** + local-drive artifact sync | Personal: $0 forever, up to 6 users, unlimited user devices, 50 tagged resources, MagicDNS, ACLs ([Tailscale Pricing](https://tailscale.com/pricing)) | No until Oscar signs in | **USE** (Best zero-cost private compute mesh once authenticated) |
| **GoDaddy** (`user-godaddy`) | Connected, **2 tools only**: `domainsSuggest`, `domainsCheckAvailability`. `pjrny.com` NS is at GoDaddy (`ns43/44.domaincontrol.com`) | Could point `fusion.pjrny.com` CNAME to Cloud Run / Vercel / CF Pages — **but NOT via this connector** | DNS management included with existing domain registration; connector has no DNS write tools | **No** (search/availability only) | **NO (connector)** / Manual CNAME in GoDaddy dashboard if Oscar wants `fusion.pjrny.com` |
| **OpenSearch** (`user-opensearch-mcp-server`) | Connected (9 tools), but every call requires `opensearch_url` — **no cluster is provisioned** | Full-text/vector search over paper catalogs & receipts only if you self-host or pay AWS OpenSearch | No permanent always-free hosted cluster (AWS OpenSearch Free Tier is 12-month limited trial for new AWS accounts; [AWS OpenSearch Pricing](https://aws.amazon.com/opensearch-service/pricing)) | **No** (client only, cannot provision a cluster) | **NO** (Overkill; use Supabase Postgres FTS or D1/R2 instead) |
| **Airtable** (`user-airtable`) | Connected, 5+ existing bases (`Product planning`, `Sales CRM`, etc.) | Lightweight human-readable view of the 146-tool registry or milestone tracker — **not** suitable for simulation data or receipts | Free plan available at $0/seat with record/attachment caps ([Airtable Pricing](https://www.airtable.com/pricing); exact current record cap not printed on fetched summary — verify in-app if used) | Yes (`createBase`, `createTable`) | **MAYBE (human tracker only)** — **NO** for simulation storage |
| **Notion** (`user-notion`) | Connected (66 tools; read-only search for `DBE` returned 0 matches) | Human lab notebook / decision log / NSF grant narrative drafting — **not** a simulation database | Free plan: 5 MB file upload cap ([Notion Pricing](https://www.notion.com/pricing)) | Yes (`notionCreatePages`) | **MAYBE (docs/notes only)** — **NO** for simulation data |
| **Google Analytics** (`user-google-analytics`) | Connected (15 tools); existing GA4 accounts (`IKT USA`, `denverrealestatephotography`, etc.), no fusion property | Web traffic analytics on a public Fusion Workbench / Dataset Explorer page — **not** for scientific telemetry or solver metrics | GA4 Standard is free (25 event params, 25 user properties; [Google Analytics Help](https://support.google.com/analytics/answer/11202874)) | Read/config tools (no new property created) | **MAYBE (public web traffic only)** — **NO** for scientific run tracking |
| **MetaVR** (`user-metavr`) | Connected (47 tools: `metavrApp`, `metavrDevice`, `metavrXrTools`) | Meta Quest / Horizon VR device testing & profiling — **not** cloud hosting, compute, or storage | N/A (VR device tooling) | No (not a host) | **NO** |
| **X** (`user-x`) | Connected (108 tools: posts, broadcasts, live streams) | Public announcements / sharing published dataset links only — **not** hosting, compute, or storage | N/A (social media platform) | No (not a host) | **NO** |

---

## 4. Recommended Minimal Secondary Stack (Zero New Spend)

1. **Primary Workbench & Compute:** Google AI Studio Build Mode + Cloud Run (within always-free quota + hard admission gate) + **Tailscale local CPU workers** (TESTIVAL PC 8-core/32 GB RAM, Wolf, Mac).
2. **Primary Messaging & Zero-Egress Artifact Mirror:** Existing Cloudflare `Message@pjrny.com` (`hybrid-agent-gateway` Worker + `hybrid-agent-research` R2 bucket).
3. **Secondary Relational Run Ledger:** **Supabase** Free Tier (1 new project in `pjrny's Org` — requires Oscar's approval; remember 1-week pause rule).
4. **Public NSF Dataset & Demo Host:** **Hugging Face** (`atxdelay` — public dataset repo + optional Space — requires Oscar's approval).
5. **Custom Subdomain (`fusion.pjrny.com`):** Manual CNAME in GoDaddy DNS panel (or migrate `pjrny.com` NS to Cloudflare) — requires Oscar.
