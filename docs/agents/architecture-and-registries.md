# L1 Spec: Architecture Decoupling, Registry Governance & Contract Evolution

> **When to load**: When adding a new provider, scoring engine, prompt template, API module/router, frontend widget/section, or modifying any cross-service JSON schema.

---

## 1. Hard Architectural Boundaries

1. **Cross-Repository Decoupling**:
   - `platform`, `scoring`, and `website` are autonomous services communicating **strictly via versioned HTTP JSON contracts** (`/v1/jobs*`, `schemaVersion: 1`, `/api/v1/*`).
   - NEVER import Python/JS modules across repositories (`platform`/`website` MUST NOT import `suture_scoring`).
   - NEVER share SQLite database files across services.
2. **Intra-Repository Decoupling**:
   - Frontend code (`platform/src/`, `website/frontend/src/`) talks to backend code strictly through `/api/*` HTTP endpoints; never import `server/` or `backend/` paths from frontend code.
   - Keep VLM prompts under `scoring/prompts/`, website editorial copy under `website/content/`, and runtime endpoints/secrets in environment variables (`.env`, never committed).

---

## 2. Unified Registry Design Standard

Every extension point in `SutureAI-CN` MUST follow the four-part Registry Standard so capabilities can be added without modifying core routers or adding `if/elif` chains:

| Requirement | Concrete Contract |
| :--- | :--- |
| **1. Typed Descriptor (`*Spec`)** | Every registered item carries declarative metadata (`key`, `description`, plus domain fields like `required_settings`, `prompt_keys`, or `placement`). |
| **2. Normalized Lookup & Explicit Errors** | Keys are normalized (`strip().lower()` where case-insensitive). Unknown keys MUST raise an explicit error listing all registered keys (or surface a structured validation warning), and duplicate keys in static registries MUST fail fast. |
| **3. Introspection & Self-Check** | Every registry exposes `describe()` and a `validate(...)` helper so startup checks, unit tests, and `eco_doctor.py` can verify prerequisites offline. |
| **4. Bidirectional Parity (Cross-Layer)** | When a registry spans backend and frontend (e.g., `website` `WidgetRegistry` ↔ `WIDGET_REGISTRY`), an automated offline unit test MUST assert exact ID set equality. |

### Organization Registry Map

| Repository | Registry | Location | Extends |
| :--- | :--- | :--- | :--- |
| `platform` | `ProviderRegistry` | `server/app/providers/registry.py` + `__init__.py` | `ScoringProvider` & `ReportProvider` backends |
| `platform` | `RouterRegistry` | `server/app/routers/registry.py` | FastAPI `/api/*` domain routers |
| `platform` | Demo Registry | `server/demo/registry.json` | Annotated demo video recordings |
| `scoring` | `EngineRegistry` | `src/suture_scoring/engines/registry.py` | `ScoringEngine` implementations |
| `scoring` | `PromptRegistry` | `src/suture_scoring/prompts.py` | External `prompts/*.txt` templates + placeholder checks |
| `website` | `MODULE_SPECS` / `MODULE_REGISTRY` | `backend/app/registry.py` | FastAPI `/api/v1/*` backend modules |
| `website` | `WidgetRegistry` ↔ `WIDGET_REGISTRY` | `backend/app/modules/widgets/registry.py` + `frontend/src/widgets/registry.js` | Interactive storefront/diagnostic widgets |
| `website` | `SECTION_REGISTRY` | `frontend/src/sections/registry.js` | Declarative homepage sections & ordering |

---

## 3. Cross-Repo Contract Evolution SOP (`ScoringResult` v1)

The canonical machine-readable contract snapshot lives at:
- `code/.github/contracts/scoring-result.v1.golden.json`

Whenever evolving `ScoringResult` fields, `DimensionKey`, `StageName`, or `Severity`:
1. **Contract First**: Update `code/.github/contracts/scoring-result.v1.golden.json` (with valid & invalid golden samples) in `SutureAI-CN/.github`.
2. **Producer Update (`code/scoring`)**: Update `src/suture_scoring/schemas.py` (`ScoringResultV1`) and offline tests; verify `extra="forbid"` remains strict.
3. **Consumer Update (`code/platform`)**: Update `server/app/providers/scoring_contract.py` (`SCORING_RESULT_V1_JSON_SCHEMA` and `validate_scoring_result_v1`) and `dimensions.py` / `sessionStatus.js` if enums changed.
4. **Showcase Update (`code/website`)**: Update `backend/app/modules/widgets/demo_report.py` if preview structures changed.
5. **Cross-Repo Verification**: Run `python3 code/.github/tools/eco_doctor.py check --umbrella . --markdown` and confirm zero `contracts` or `registries` errors.
