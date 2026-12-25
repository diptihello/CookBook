# My CookBook Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A mobile web app where the cook asks for recipes by voice in Hindi or Marathi and hears answers by voice, grounded only in scraped recipes.

**Architecture:** An offline pipeline scrapes recipes into a Chroma vector store plus a structured JSON store. A FastAPI backend runs STT (MCP), rewrites the question to an English query, retrieves chunks, answers in the cook's language with a guard that returns "I don't know" when unsupported, then runs TTS (MCP). Session state tracks the current recipe and step so navigation is exact.

**Tech Stack:** Python 3.11+, FastAPI, httpx, BeautifulSoup4, ChromaDB, Anthropic SDK (`claude-sonnet-5-5`), MCP Python client, pytest, plain HTML/JS frontend.

**Spec:** [DESIGN_SPEC.md](../../../DESIGN_SPEC.md), [PROBLEM_STATEMENT.md](../../../PROBLEM_STATEMENT.md)

## Global Constraints

- Sources are only: `https://madhurasrecipe.com/`, `https://www.indianhealthyrecipes.com/`, `https://www.vegrecipesofindia.com/recipes/`.
- **Phase 1 scope: only these 10 recipes** are ingested: Rice, Tur Dal Fry, Paneer Paratha, Aloo Sabji, Bhindi Sabji, Gajar Halwa, Shankarpali, Aloo Paratha, Dal Tadka, Jeera Rice. Each maps to one hand-picked page URL in `cookbook/ingest/targets.py`. Anything outside these 10 gets "I don't know". Wider scraping of the full sites is deferred.
- Scraper must respect robots.txt and rate-limit requests (at least 1 second between requests per host).
- **Core project is English only** (target users: housewives who know English but not recipes). Hindi and Marathi are an **extended goal**, taken up as the very last step and only after the English app works. Language order: **English first**, then **Hindi**, then **Marathi last**. Recipes stay in English. **No Hindi/English translation until the Hindi phase (Phase 7).** Until then the app listens and speaks English only.
- Voice uses **our own free MCP server** running open-source models on this PC. No paid voice APIs.
- Answers come only from retrieved recipe text. Unsupported answers become the fixed "I don't know" message.
- Fixed "I don't know" messages: `en` "I don't know. This is not in my recipes.", `hi` "मुझे नहीं पता, यह मेरी रेसिपी में नहीं है।", `mr` "मला माहीत नाही, हे माझ्या रेसिपीमध्ये नाही."
- A recipe is split into three parts and always told in this order: **1. Pre-conditions** (what to do or have ready before cooking: soaking, marinating, prep and cook time, servings, tools), **2. Ingredients**, **3. Steps**. The app moves from one part to the next only when the cook says "next" (or "ready"/"continue"). If a recipe has no pre-conditions, the app says "No special preparation needed" and moves on.
- Quantities may be scaled **in proportion** using amounts stated in the recipe (for example "for 2 kg carrots" or "for 8 people"). Unit conversion is only g/kg and ml/l. No weight-to-volume conversion, no substitutions, no scaling when the base amount is not in the recipe.
- One step per spoken reply, short sentences. Text is always shown with the audio.
- Secrets (API keys) come from environment variables, never committed.
- Package name: `cookbook`. Tests in `tests/`, run with `pytest`.

## Review Focus

- Recipe page without JSON-LD or with no steps: skipped with a logged reason, never stored half-empty. (Task 2)
- "next step" after the last step, or with no recipe chosen: a spoken, sensible reply, no crash. (Task 7)
- Recipe with no pre-conditions: app says "No special preparation needed" instead of staying silent. (Task 7)
- Two recipes match the request ("paneer"): app asks which one instead of picking. (Task 6)
- Silent or garbled audio (empty STT text): app asks her to repeat, does not search. (Task 9)
- LLM replies with the unknown marker plus extra text, or cites no chunk: still returns the fixed "I don't know". (Task 5)

---

## Phases

Each phase ends with something you can check before the next one starts. Task numbers refer to the detailed tasks below.

| Phase | Name | Tasks | Done when |
|-------|------|-------|-----------|
| 0 | De-risk | Pick 10 URLs (done), choose free voice models | 10 recipe URLs confirmed. Free local speech-to-text and text-to-speech models chosen for English now, Hindi later, Marathi last. |
| 1 | Recipe library | Tasks 1, 2, 3, 4 | `python -m cookbook.ingest.run` stores all 10 recipes. Each has pre-conditions, ingredients and steps, checked by hand in `data/recipes.json`. |
| 2 | Text assistant (English) | Tasks 5, 7 | Questions are answered only from the recipes. Out-of-library questions get the fixed "I don't know". Recipes are told in order: pre-conditions, ingredients, steps, and next, previous and repeat work. |
| 3 | Backend (English, typed) | Task 9 (with a fake voice) | Typed English questions through `/ask` work end to end. |
| 4 | Voice (English) | Task 8 | Our own MCP server turns a recorded English question into text and the reply into audio. `/ask` uses it. |
| 5 | Mobile web app | Task 10 | The web app opens on her phone over HTTPS (secure tunnel for testing), tap-to-talk works in English and the reply plays and shows on screen. Installable on the home screen (PWA). |
| 6 | Quality gate (English) | Task 11 | All out-of-library questions get "I don't know". At least 90 percent of the answerable ones find the right recipe. Threshold recorded. |
| 7 | Hindi (extended goal) | Task 12 (Hindi), Task 6 | MCP server speaks and listens in Hindi. Hindi/English translation added. Hindi questions get Hindi answers. Hindi quality gate and kitchen trial pass. |
| 9 | Native mobile app (optional, after the web app is proven) | Wrap the same web app (for example with Capacitor) for the Play Store or App Store | Same backend and same page, packaged as an app. |
| 8 | Marathi (extended goal, last) | Task 12 (Marathi) | Only after Hindi works well. Same steps as Phase 7 for Marathi. |

**Phases 0 to 6 are the core project (English). Phases 7 and 8 are the extended goal.** Phases 1 to 3 need no voice. Phase 6 is the gate: do not give the app to the cook until it passes. The kitchen trial (Task 13) is done with an English-speaking home cook after Phase 6, and repeated after Phases 7 and 8 if they are built.

## File Structure

```
cookbook/
  __init__.py
  models.py            # Recipe, Chunk, Session dataclasses
  config.py            # env settings, thresholds, fixed messages
  ingest/
    fetch.py           # polite HTTP + robots.txt + URL discovery
    parse.py           # HTML -> Recipe (JSON-LD first)
    chunk.py           # Recipe -> list[Chunk]
    store.py           # Chroma + recipes.json persistence
    run.py             # CLI: python -m cookbook.ingest.run
  rag/
    retrieve.py        # search(query_en) -> hits with scores
    answer.py          # grounded answer + citation check
    language.py        # to_english_query(), localise helpers
  session.py           # SessionStore, step navigation
  intent.py            # classify(text_en, session) -> Intent
  voice.py             # MCP STT/TTS client
  app.py               # FastAPI: POST /ask, GET /
web/
  index.html
  app.js
tests/
  fixtures/            # saved sample HTML pages
  test_*.py
  eval/unknown_questions.json
```

---

### Task 1: Project scaffold and models

**Files:**
- Create: `pyproject.toml`, `cookbook/__init__.py`, `cookbook/models.py`, `cookbook/config.py`, `tests/test_models.py`, `.gitignore` (add `.env`, `data/`)

**Interfaces:**
- Produces:
  - `Recipe(id: str, title: str, source_url: str, servings: str | None, preconditions: list[str], ingredients: list[str], steps: list[str], tips: list[str])`
  - `Chunk(id: str, recipe_id: str, kind: str, order: int, text: str)` where `kind` is `"overview" | "preconditions" | "ingredients" | "step" | "tips"`
  - `config.UNKNOWN_MESSAGES: dict[str, str]` (keys `en`, `hi`, `mr`) and `config.MIN_SCORE: float` (default 0.35, tuned in Task 11)

- [ ] **Step 1: Write failing test** `test_unknown_messages_cover_all_languages`: asserts `set(UNKNOWN_MESSAGES) == {"en","hi","mr"}` and the three strings equal the Global Constraints text.
- [ ] **Step 2: Run** `pytest tests/test_models.py -v`. Expected: FAIL (module missing).
- [ ] **Step 3: Create** the package, dataclasses and config as specified above. Dependencies in `pyproject.toml`: fastapi, uvicorn, httpx, beautifulsoup4, chromadb, anthropic, mcp, pytest.
- [ ] **Step 4: Run** the test. Expected: PASS.
- [ ] **Step 5: Commit** `feat: project scaffold and models`

### Task 2: Recipe parsing from HTML

**Files:**
- Create: `cookbook/ingest/parse.py`, `tests/test_parse.py`, `tests/fixtures/*.html` (one saved page from each of the three sites)

**Interfaces:**
- Consumes: `Recipe` from Task 1
- Produces: `parse_recipe(html: str, url: str) -> Recipe | None` (None when no usable recipe)

- [ ] **Step 1: Save fixtures.** Download one recipe page per site into `tests/fixtures/` (one-off, manual).
- [ ] **Step 2: Write failing tests:** `test_parse_each_fixture_has_ingredients_and_steps` (parametrised over the three fixtures: title non-empty, `len(ingredients) > 0`, `len(steps) > 0`, `source_url == url`); `test_parse_page_without_recipe_returns_none` (plain HTML with no JSON-LD returns `None`); `test_parse_handles_howto_steps_and_graph_wrapper` (JSON-LD where `Recipe` sits inside `@graph` and steps are `HowToStep`/`HowToSection` objects); `test_parse_builds_preconditions_from_times_servings_and_tools` (JSON-LD with `prepTime`, `cookTime`, `totalTime`, `recipeYield`, `tool` gives readable lines such as "Prep time: 10 minutes", "Serves: 4"; a page with none of them gives `preconditions == []`).
- [ ] **Step 3: Run.** Expected: FAIL.
- [ ] **Step 4: Implement** `parse_recipe`: find `<script type="application/ld+json">`, walk `@graph`/lists for `@type == "Recipe"`, flatten `recipeInstructions` (strings, `HowToStep`, `HowToSection`), strip HTML in text. Recipe `id` is a slug of the URL path. Convert ISO-8601 durations (`PT10M`) to plain text. Return `None` if ingredients or steps are empty.
- [ ] **Step 5: Run.** Expected: PASS.
- [ ] **Step 6: Commit** `feat: parse recipes from JSON-LD`

### Task 3: Polite fetcher and the 10 target recipes

**Files:**
- Create: `cookbook/ingest/fetch.py`, `cookbook/ingest/targets.py`, `tests/test_fetch.py`, `tests/test_targets.py`

**Interfaces:**
- Produces:
  - `class PoliteFetcher(min_delay: float = 1.0)` with `get(url: str) -> str | None` (None if robots.txt disallows or request fails)
  - `TARGET_RECIPES: list[TargetRecipe]` where `TargetRecipe(name: str, url: str, extra_preconditions: list[str])` (hand-copied from the page's own text when it says something like "soak the dal for 30 minutes", never invented) has exactly the 10 names from Global Constraints, in that order. Spoken-name aliases (for example "Shakkar para", "Tur dal") are stored as `aliases: list[str]` for later matching.

- [ ] **Step 1: Pick the URLs (manual).** For each of the 10 dishes, open the three approved sites and choose one recipe page, preferring madhurasrecipe.com, then indianhealthyrecipes.com, then vegrecipesofindia.com. Put the URLs in `targets.py`. Confirm "Tur Dal Fry" means tur (arhar) dal fry and "Shankarpali" is the sweet fried snack (also spelt Shakkar Para), and flag it if a site has no match.
- [ ] **Step 2: Write failing tests:** `test_get_blocked_by_robots_returns_none` and `test_get_waits_min_delay_between_requests_to_same_host` (`httpx.MockTransport`, fake clock); `test_targets_has_ten_unique_https_urls_from_approved_sites`.
- [ ] **Step 3: Run.** Expected: FAIL.
- [ ] **Step 4: Implement** `PoliteFetcher` with `urllib.robotparser`, a per-host last-request timestamp, a descriptive User-Agent and a 30 second timeout.
- [ ] **Step 5: Run.** Expected: PASS.
- [ ] **Step 6: Commit** `feat: polite fetcher and 10 target recipes`

### Task 4: Chunking, storage and ingestion CLI

**Files:**
- Create: `cookbook/ingest/chunk.py`, `cookbook/ingest/store.py`, `cookbook/ingest/run.py`, `tests/test_chunk.py`, `tests/test_store.py`

**Interfaces:**
- Consumes: `Recipe`, `Chunk`, `parse_recipe`, `PoliteFetcher`, `TARGET_RECIPES`
- Produces:
  - `chunk_recipe(recipe: Recipe) -> list[Chunk]` (one `overview` chunk with title, one `preconditions` chunk (omitted when empty), one `ingredients` chunk, one `step` chunk per step with `order` = step number from 1, one `tips` chunk if tips exist)
  - `class RecipeStore(path: str)` with `add(recipe: Recipe, chunks: list[Chunk]) -> None`, `get_recipe(recipe_id: str) -> Recipe | None`, `search(query: str, k: int) -> list[tuple[Chunk, float]]` (score is similarity, higher is better, in 0 to 1), `list_titles() -> list[tuple[str, str]]`

- [ ] **Step 1: Write failing tests:** `test_chunk_recipe_creates_ordered_step_chunks` (3 steps give step chunks with orders 1, 2, 3 and chunk text includes recipe title); `test_store_roundtrip_and_search` (add a recipe, `get_recipe` returns an equal object, searching "paneer" finds its chunks); `test_store_is_idempotent` (adding the same recipe twice does not duplicate chunks).
- [ ] **Step 2: Run.** Expected: FAIL.
- [ ] **Step 3: Implement.** Chroma `PersistentClient` under `data/chroma`, collection with cosine distance (score = 1 - distance); full recipes in `data/recipes.json`. `run.py` fetches each URL in `TARGET_RECIPES` (no site crawling), appends each target's `extra_preconditions` to the parsed `preconditions`, logs and skips pages where `parse_recipe` returns `None`, and prints a summary of stored and failed dishes.
- [ ] **Step 4: Run** tests. Expected: PASS.
- [ ] **Step 5: Run** `python -m cookbook.ingest.run`. Expected: log shows all 10 recipes stored. Open `data/recipes.json` and check each has plausible ingredients and steps. A failed dish means swapping its URL in `targets.py`.
- [ ] **Step 6: Commit** `feat: chunking, vector store and ingestion CLI`

### Task 5: Grounded answering with the "I don't know" guard

**Files:**
- Create: `cookbook/rag/retrieve.py`, `cookbook/rag/answer.py`, `tests/test_answer.py`

**Interfaces:**
- Consumes: `RecipeStore.search`, `config.MIN_SCORE`, `UNKNOWN_MESSAGES`
- Produces:
  - `retrieve(store: RecipeStore, query_en: str, k: int = 5) -> list[tuple[Chunk, float]]` (drops hits below `MIN_SCORE`)
  - `answer(question_en: str, hits: list[tuple[Chunk, float]], lang: str, llm: LLMClient) -> Answer` where `Answer(text: str, chunk_ids: list[str], known: bool)`
  - `LLMClient` is a Protocol with `complete(system: str, user: str) -> str`, so tests can use a fake

- [ ] **Step 1: Write failing tests with a fake `LLMClient`:**
  - `test_no_hits_returns_unknown_without_calling_llm` (fake raises if called; result `known=False`, text equals the message for `lang`);
  - `test_llm_unknown_marker_with_extra_text_is_unknown` (fake returns `"UNKNOWN - maybe 2 tsp"`; result is `known=False` with the fixed message);
  - `test_answer_without_citations_is_unknown` (fake returns JSON with empty `chunk_ids`);
  - `test_answer_with_valid_citation_is_known` (JSON `{"answer": "...", "chunk_ids": ["a"]}` where `a` is among the hits);
  - `test_citation_of_unretrieved_chunk_is_unknown`.
- [ ] **Step 2: Run.** Expected: FAIL.
- [ ] **Step 3: Implement.** The system prompt requires answering only from the supplied context, in language `lang`, in at most two short sentences, as JSON `{"answer", "chunk_ids"}`, or exactly `UNKNOWN`. Treat any output that starts with `UNKNOWN`, fails to parse, cites nothing, or cites ids outside the hits as unknown. Provide `AnthropicLLM` using the Anthropic SDK and `ANTHROPIC_API_KEY`.
- [ ] **Step 4: Run.** Expected: PASS.
- [ ] **Step 5: Commit** `feat: grounded answering with unknown guard`

### Task 6: Language handling and recipe selection (Phase 7: Hindi, not before)

> Do not build this until Phase 7. Until then the app is English only. Recipe selection by candidates (`find_recipe_candidates`, `choose_recipe`) is needed earlier by Task 9, so build those two in Phase 3 and leave `to_english_query` for Phase 7.

**Files:**
- Create: `cookbook/rag/language.py`, `tests/test_language.py`

**Interfaces:**
- Consumes: `LLMClient`, `RecipeStore.search`
- Produces:
  - `to_english_query(text: str, lang: str, llm: LLMClient) -> str`
  - `find_recipe_candidates(store: RecipeStore, query_en: str) -> list[tuple[str, str]]` (`(recipe_id, title)`, at most 3, only those above `MIN_SCORE`)
  - `choose_recipe(candidates, reply_text: str, lang: str, llm: LLMClient) -> str | None` (maps "the second one" or a dish name to a `recipe_id`)

- [ ] **Step 1: Write failing tests (fake LLM):** `test_to_english_query_passes_language_and_text_to_llm`; `test_candidates_dedupe_by_recipe` (several chunks of one recipe give one candidate); `test_two_close_matches_returns_both_candidates`.
- [ ] **Step 2: Run.** Expected: FAIL.
- [ ] **Step 3: Implement.** The query rewrite prompt keeps dish and ingredient names as-is and returns only the English query.
- [ ] **Step 4: Run.** Expected: PASS.
- [ ] **Step 5: Commit** `feat: query translation and recipe candidates`

### Task 7: Session state, intent and step navigation

**Files:**
- Create: `cookbook/session.py`, `cookbook/intent.py`, `tests/test_session.py`, `tests/test_intent.py`

**Interfaces:**
- Consumes: `Recipe`
- Produces:
  - `Session(recipe_id: str | None, stage: str, step: int, pending_candidates: list[tuple[str,str]])` where `stage` is `"preconditions" | "ingredients" | "steps"`; `SessionStore.get(session_id: str) -> Session`
  - `navigate(session: Session, recipe: Recipe | None, action: str) -> NavResult(kind: str, text: str | None)` where `action` is `"start" | "next" | "previous" | "repeat" | "goto:<n>"` and `kind` is `"preconditions" | "ingredients" | "step" | "end" | "no_recipe" | "out_of_range"`. `start` selects the recipe and returns its pre-conditions (or "No special preparation needed" when empty). `next` moves pre-conditions, then ingredients, then step 1, step 2 and so on.
  - `classify(text_en: str, session: Session, llm: LLMClient) -> Intent` where `Intent(kind: "find_recipe" | "navigate" | "question", action: str | None)`

- [ ] **Step 1: Write failing tests:** `test_start_returns_preconditions_first`; `test_start_with_no_preconditions_says_no_special_preparation`; `test_next_goes_preconditions_then_ingredients_then_step_1`; `test_next_after_last_step_returns_end` (step unchanged); `test_previous_from_step_1_returns_ingredients` and `test_previous_from_ingredients_returns_preconditions`; `test_goto_step_n_jumps_into_steps_stage`; `test_repeat_returns_same_step`; `test_navigate_without_recipe_returns_no_recipe`; `test_goto_out_of_range`; `test_classify_next_phrases` (rule-based for "next", "repeat", "go back", "step 3", no LLM call); `test_classify_falls_back_to_llm_for_other_text`.
- [ ] **Step 2: Run.** Expected: FAIL.
- [ ] **Step 3: Implement.** Steps are 1-based. The ingredients reply lists all ingredients in one short spoken list. Also treat "ready" and "continue" as `next`. `classify` uses regex for the navigation phrases, and the LLM only for text that is not clearly navigation.
- [ ] **Step 4: Run.** Expected: PASS.
- [ ] **Step 5: Commit** `feat: session state, intent and step navigation`

### Task 8: Our own voice MCP server (English first)

**Files:**
- Create: `voice_server/server.py`, `voice_server/models.py`, `cookbook/voice.py`, `tests/test_voice.py`, `tests/test_voice_server.py`

**Interfaces:**
- Produces:
  - MCP server `voice_server` with tools `speech_to_text(audio_b64: str, language: str) -> str` and `text_to_speech(text: str, language: str) -> str` (base64 WAV). `language` is `"en"` now, `"hi"` in Phase 7, `"mr"` in Phase 8. An unsupported language returns a clear error, not silence.
  - `class VoiceClient(server_command: list[str])` with `async transcribe(audio: bytes, lang: str) -> str` and `async speak(text: str, lang: str) -> bytes`
  - `Voice` Protocol with those two methods, so the app and tests can use a fake

- [ ] **Step 0: Try an existing free MCP server first for English** (for example STT2TTS MCP, which pairs faster-whisper with Piper or Kokoro, or speaches-mcp). If it installs, transcribes an English recording and speaks a reply clearly, use it and keep only `VoiceClient` and its tests. Build `voice_server` ourselves (the steps below) only if it does not fit, and certainly for Hindi and Marathi if no existing server has them.
- [ ] **Step 1: Choose the models (manual, record in `docs/PHASE0_DECISIONS.md`).** Candidates, all free and local: speech-to-text with Whisper (via faster-whisper), which covers English, Hindi and Marathi; text-to-speech with an open-source engine that has an English voice now and Hindi and Marathi voices to test later (for example Piper, or Meta MMS-TTS which lists Hindi and Marathi). Verify the Hindi and Marathi voices exist and sound clear before Phase 7 and Phase 8, not now.
- [ ] **Step 2: Write failing tests:** `test_server_lists_both_tools`; `test_text_to_speech_english_returns_nonempty_wav`; `test_speech_to_text_transcribes_fixture_recording` (a short English WAV in `tests/fixtures/`); `test_unsupported_language_returns_error`; `test_voice_client_passes_language_to_tools` (stub MCP session).
- [ ] **Step 3: Run.** Expected: FAIL.
- [ ] **Step 4: Implement** the server with the official MCP Python SDK (stdio) and the chosen models, and `VoiceClient` over it. Models load once at start-up.
- [ ] **Step 5: Run.** Expected: PASS. Then speak into the phone-to-PC path manually once and listen to the reply.
- [ ] **Step 6: Commit** `feat: own voice MCP server (English)`

### Task 9: Backend pipeline and API

**Files:**
- Create: `cookbook/app.py`, `tests/test_app.py`

**Interfaces:**
- Consumes: Tasks 4, 5, 7 and 8 (Task 6 is added in Phase 7)
- Produces: `POST /ask` with multipart fields `session_id`, `lang` (`en` now, `hi` from Phase 7, `mr` from Phase 8), `audio` file. Returns JSON `{"transcript": str, "reply_text": str, "audio_b64": str, "known": bool}`. `GET /` serves `web/index.html`.

- [ ] **Step 1: Write failing tests** with fakes for voice, LLM and a small in-memory store:
  - `test_empty_transcript_asks_to_repeat_and_does_not_search`;
  - `test_find_recipe_single_match_speaks_preconditions_first_then_ingredients_then_step_1_on_next`;
  - `test_find_recipe_multiple_matches_asks_which_one` (session holds `pending_candidates`, next turn resolves it);
  - `test_next_command_uses_stored_steps_not_llm_answer`;
  - `test_question_outside_recipes_returns_known_false_with_fixed_message_in_session_language`.
- [ ] **Step 2: Run.** Expected: FAIL.
- [ ] **Step 3: Implement** the flow (for `lang == "en"`, skip the English query rewrite and all translation): transcribe, empty check, `to_english_query`, resolve pending candidates, classify, then find recipe / navigate / question. Question answers use `retrieve` limited to the current recipe's chunks when a recipe is active, otherwise all recipes. Step and navigation replies are translated into the cook's language by one LLM call. "Please repeat" and "which recipe?" prompts are fixed strings per language kept in `config.py`.
- [ ] **Step 4: Run.** Expected: PASS.
- [ ] **Step 5: Commit** `feat: backend pipeline and /ask endpoint`

### Task 10: Mobile web UI

**Files:**
- Create: `web/index.html`, `web/app.js`

**Interfaces:**
- Consumes: `POST /ask` from Task 9

- [ ] **Step 1: Build the page.** Large tap-to-talk button (tap to start, tap to stop recording with `MediaRecorder`), "Repeat" button, Hindi/Marathi toggle saved in `localStorage`, conversation transcript, and a visible "current step" line. Play `audio_b64` automatically and always show `reply_text`. Request a screen wake lock while the page is open. Show a clear message if the mic permission is denied.
- [ ] **Step 2: Run** `uvicorn cookbook.app:app --host 0.0.0.0 --port 8000` and open the page from a phone on the same network. Expected: ask for a recipe in Hindi and hear and see the first step.
- [ ] **Step 3: Commit** `feat: mobile web UI`

### Task 11: No-hallucination evaluation and threshold tuning

**Files:**
- Create: `tests/eval/unknown_questions.json`, `tests/eval/test_unknown_eval.py`

- [ ] **Step 1: Write the eval set.** At least 30 questions the library cannot answer (any dish outside the 10, such as biryani, weather, questions about quantities not in the recipe, opinions), in English now (add the Hindi set in Phase 7 and the Marathi set in Phase 8), plus 15 answerable questions about the 10 stored recipes, each with the expected recipe id, **including at least 6 scaling questions whose correct numbers are worked out by hand** (the model's arithmetic must match).
- [ ] **Step 2: Write test** `test_every_unknown_question_gets_fixed_message` (needs real LLM and store, marked `@pytest.mark.live`, skipped without `ANTHROPIC_API_KEY`) and `test_answerable_questions_retrieve_expected_recipe` (retrieval only, top-5).
- [ ] **Step 3: Run** `pytest tests/eval -m live -v`. Tune `MIN_SCORE` until all unknown questions pass and at least 90 percent of answerable ones retrieve the expected recipe. Record the chosen value and results in `DESIGN_SPEC.md`.
- [ ] **Step 4: Commit** `test: no-hallucination evaluation and tuned threshold`

### Task 12: Hindi and Marathi

- [ ] **Hindi (Phase 7):** add Hindi voices to `voice_server`, build Task 6 translation, add Hindi cases to the Task 11 eval, and pass the quality gate in Hindi.
- [ ] **Marathi (Phase 8):** only after Hindi works well. Same steps for Marathi.
- [ ] **Commit** each language separately.

### Task 13: Kitchen trial

- [ ] **Step 1: Ingest** the 10 recipes (`python -m cookbook.ingest.run`) and confirm the count is 10 in the log.
- [ ] **Step 2: Cook trial.** The cook prepares two or three dishes with the app on her phone. Note every misheard word, wrong answer, awkward pause or confusing reply.
- [ ] **Step 3: Triage** the notes into fixes, and add a failing test for each bug before fixing it.
- [ ] **Step 4: Commit** fixes individually.

---

## Self-review notes

- Phase 1 limits ingestion to the 10 listed recipes (Task 3 targets, Task 4 run). Crawling whole sites is deferred.
- Spec coverage: ingestion (Tasks 2 to 4), RAG and the guard (5), languages and recipe selection (6), session and navigation (7), MCP voice (8), pipeline (9), mobile UI (10), testing (11), kitchen test (12). The spec's open items for voice provider, scraping terms and threshold are covered by Task 8 step 1, Task 3 (robots.txt) and Task 11. Hosting is still open and is not planned here.
- Names used across tasks match their Interfaces blocks (`RecipeStore.search`, `LLMClient.complete`, `Voice`, `NavResult`).
