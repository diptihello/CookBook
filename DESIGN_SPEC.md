# My CookBook: Design Spec

Status: draft for review. It builds on [PROBLEM_STATEMENT.md](PROBLEM_STATEMENT.md).

## 1. Decisions

> Scope update: the app is for housewives who know English but not recipes, so the core project is **English only**. Hindi and Marathi (including translation and Hindi/Marathi voice) are an **extended goal**, done last. Voice uses free MCP servers, not paid APIs.

| Topic | Decision |
|-------|----------|
| Device | Mobile phone, delivered as a **mobile web app** (works in the phone browser, no install) |
| Languages | Cook speaks and hears **Hindi or Marathi**. Recipes are stored in English. |
| Translation | **At answer time.** The English recipe context is retrieved, and the LLM answers in the cook's language. |
| Knowledge | RAG over recipes scraped from the three approved sites |
| Voice | MCP tools for speech-to-text (STT) and text-to-speech (TTS) |
| Safety | Answers only from retrieved recipes. Otherwise "I don't know" (in her language). |

## 2. Architecture

```
 Phone browser (web app)
   [Tap-to-talk button] -> records audio
          |
          v
 Backend (API server)
   1. STT (MCP)        audio -> Hindi/Marathi text
   2. Query rewrite    Hindi/Marathi text -> English search query (LLM)
   3. Retriever        English query -> top-k recipe chunks (vector DB)
   4. Guard            no relevant chunks -> fixed "I don't know"
   5. Answerer (LLM)   chunks + session state + question -> short answer
                       in the cook's language
   6. TTS (MCP)        answer text -> audio
          |
          v
 Phone plays audio, shows the text of the answer as a fallback

 Offline pipeline (run separately):
   Scraper -> Cleaner -> Chunker -> Embeddings -> Vector DB
```

## 3. Components

### 3.1 Ingestion pipeline (offline)
- **Scraper:** fetches recipe pages from madhurasrecipe.com, indianhealthyrecipes.com and vegrecipesofindia.com. It respects robots.txt and rate limits. Many recipe pages embed schema.org `Recipe` JSON-LD, which the scraper should prefer over raw HTML parsing.
- **Cleaner:** keeps title, description, ingredients, steps, tips and servings. It drops ads, comments and navigation.
- **Three-part recipe:** every recipe is stored as **pre-conditions** (prep and cook time, servings, tools, and anything to do before cooking such as soaking), **ingredients** and **steps**. Pre-conditions come from the page's structured data plus lines copied by hand from the page's own text, never invented.
- **Chunker:** one chunk per recipe section, with the recipe title and source URL as metadata. Ingredients and steps stay as separate chunks tied to a `recipe_id`, and steps keep their order.
- **Store:** embeddings in a local vector DB (Chroma to start), plus the full structured recipe as JSON keyed by `recipe_id`.

### 3.2 Query handling
- **Language detection:** the cook picks Hindi or Marathi in a setting, with auto-detect from the STT result as a backup.
- **Query rewrite:** the LLM turns the spoken question into an English retrieval query. Cross-lingual embeddings are a possible later alternative.
- **Intent types:**
  - *Find recipe* ("paneer butter masala kaise banate hain")
  - *Step navigation* ("next", "repeat", "previous", "go to step 3")
  - *Question* ("how much salt?", "can I use curd?")

### 3.3 Session state
When a recipe is chosen, the app tells it in this order: **pre-conditions, then ingredients, then steps**, moving on only when the cook says "next". If there are no pre-conditions, it says "No special preparation needed". Per session, the backend stores `current_recipe_id`, `current_stage` (preconditions, ingredients or steps), `current_step`, and the last few turns. Step navigation reads the structured recipe JSON directly rather than doing a fresh search, so "next step" is exact and fast.

### 3.4 Answering and the "I don't know" rule
- The answer prompt says: use only the provided recipe text. If the answer is not there, reply exactly with the unknown marker.
- **Retrieval guard:** if the best chunk similarity is below a threshold, skip the LLM and return the fixed "I don't know" message in her language.
- **Answer checking:** the LLM returns the answer and the chunk ids it relied on. An answer with no supporting chunk is replaced by "I don't know".
- If several recipes match a request, the app asks which one she means ("Paneer butter masala or palak paneer?") instead of guessing.
- **Spoken style:** one step at a time, short sentences, quantities stated plainly. The reply is in the cook's language, with the English dish and ingredient names kept where translation would confuse.

### 3.5 Voice (MCP)
- The backend calls MCP servers exposing `speech_to_text(audio, language)` and `text_to_speech(text, language)`.
- Provider is to be chosen. It must support **hi-IN and mr-IN** for both directions. Marathi quality is the main thing to test first.
- The audio is sent from the phone as a short recording after tap-to-talk (no always-listening).

### 3.6 Frontend
- One screen: a large tap-to-talk button, a "Repeat" button, the transcript of the conversation, and the current recipe step.
- Language toggle (Hindi / Marathi).
- Plays TTS audio automatically. Text is always shown too.
- The page asks for microphone permission and keeps the screen awake while cooking.

## 4. Tech stack (proposed)

| Layer | Choice | Reason |
|-------|--------|--------|
| Backend | Python + FastAPI | Good scraping, RAG and MCP client libraries |
| Scraping | requests/httpx + BeautifulSoup, JSON-LD first | Simple and robust |
| Vector DB | Chroma (local) | No server to run |
| Embeddings and LLM | Claude for the LLM. Embedding model to be chosen, multilingual if cross-lingual retrieval is needed. | |
| Voice | MCP STT/TTS servers supporting Hindi and Marathi | Per the requirement |
| Frontend | Plain HTML/JS mobile web page (or a light framework) | No install on the phone |

## 5. Testing

- **Ingestion:** each source yields recipes with non-empty ingredients and steps. Spot-check a sample by hand.
- **Retrieval:** a set of questions with the expected recipe in the top-k.
- **No-hallucination tests (most important):** a set of out-of-library questions (a dish we don't have, "what is the weather", an ingredient quantity missing from the recipe). Every one must return "I don't know".
- **Step navigation:** next, previous, repeat and out-of-range behave correctly.
- **Voice:** record sample Hindi and Marathi questions, check STT accuracy, and listen to TTS output. Marathi first.
- **Real-use test:** the cook tries two or three dishes in a real kitchen.

## 6. Build order

1. Scraper and recipe store for one site, then the rest.
2. RAG question answering in text, in English, with the "I don't know" tests.
3. Hindi and Marathi through the rewrite and answer steps (text only).
4. Step navigation and session state.
5. Voice through MCP STT and TTS.
6. Mobile web UI.
7. Kitchen test with the cook, then fix issues.

## 7. Open items

- Choose STT/TTS providers and confirm Marathi quality.
- Check each site's terms of use for scraping. Keep the data private and for personal use.
- Decide the retrieval similarity threshold from test data.
- Where to host: the phone needs to reach the backend (home network, or a small cloud host).
