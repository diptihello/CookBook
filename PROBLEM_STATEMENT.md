# My CookBook: Voice Recipe Assistant for the Cook

## 1. Problem Statement

My cook needs to prepare dishes but does not know the recipes. She cannot search YouTube or recipe websites to find them. She needs a hands-free, easy way to get a recipe and follow it while cooking.

We will build an **interactive voice-based app** that she can talk to. She asks for a recipe by voice and the app answers by voice. While she cooks, she can keep asking for the next step or ask any related question. The app answers only from a curated set of our favourite recipes. If the answer is not in those recipes, it says **"I don't know"** and does not make anything up.

## 2. Users

| User | Needs |
|------|-------|
| Home cook / housewife (primary): knows English, does not know recipes | Talk to the app, hear recipes and steps, ask questions with wet or busy hands. No typing, no browsing. |
| Owner (me) | Control which recipes the cook relies on, and trust that she gets no invented instructions. |

## 3. Goals

1. The cook asks for a recipe by voice and receives it by voice.
2. Each recipe is told in three parts, in this order: **pre-conditions**, **ingredients**, **steps**.
3. The cook can interact mid-cooking, for example "What is the next step?", "Repeat that", "How much salt?", "Can I use curd instead?" (if covered by the recipe).
4. All answers are grounded in our stored recipes (RAG).
5. The app never hallucinates. Missing information gets an "I don't know" answer.
6. The recipe library is built from our favourite recipe sources.

## 3a. Scope Note

The app is for **housewives who know English but do not know recipes**. So the project works in **English**, and that is enough for this audience. Hindi and Marathi are only an optional extended goal, done last if wanted, for cooks who do not know English (such as our own cook).

## 4. Non-Goals (initial version)

- Searching the live web or YouTube at question time.
- Meal planning, grocery lists, nutrition tracking.
- Multi-user accounts or a recipe-editing UI.
- Recipes outside the scraped and approved library.

## 5. Proposed Approach

### 5.1 Knowledge base (RAG)
- Scrape recipes from:
  - https://madhurasrecipe.com/
  - https://www.indianhealthyrecipes.com/
  - https://www.vegrecipesofindia.com/recipes/
- Clean and chunk recipes (title, ingredients, steps, tips) and store them as embeddings in a vector store.
- At question time, retrieve the relevant chunks and pass them to the LLM as the only source of truth.

### 5.2 Voice (MCP)
- Use MCP tools for **Speech-to-Text** (cook's question to text) and **Text-to-Speech** (answer to audio).

### 5.2a Languages and device
- The cook speaks **Hindi or Marathi**. The app should detect or let her choose the language, and reply in the same one.
- Recipes are in English. Options: translate at answer time, or store translated versions too (to be decided in the design).
- Runs on a **mobile phone**, with one big tap-to-talk button and no typing.

### 5.3 Conversation
- Keep session memory (current recipe and current step), so "next step" and "repeat" work.
- Answer in short, spoken-friendly sentences, one step at a time.

### 5.4 Anti-hallucination rule
- If retrieval returns nothing relevant, or the answer is not supported by the retrieved text, the app replies: *"I don't know. This is not in my recipes."*
- The prompt tells the LLM to answer only from the provided context.

## 6. Flow

```
Cook speaks -> STT (MCP) -> question text
   -> Retrieve from recipe vector DB (RAG)
   -> LLM answers using ONLY retrieved context (or "I don't know")
   -> TTS (MCP) -> Cook hears the answer
   -> Cook asks follow-up ("next step?") -> loop
```

## 7. Success Criteria

- The cook can get a full recipe and follow it step by step, using voice only.
- Questions about a recipe's content are answered correctly from the stored data.
- Questions outside the library get "I don't know" in testing, with no invented answers.
- Spoken responses are clear and short enough to follow while cooking.

## 8. Risks and Open Questions

| Risk / Question | Note |
|-----------------|------|
| Scraping permissions | Check each site's terms and robots.txt. Use the content for personal use only. |
| Language | Decided: the cook speaks **Hindi and Marathi**. STT/TTS must support both. Recipe sources are in English, so questions and answers need translation, and recipes could be translated at ingestion or at answer time. Needs a decision. |
| Noisy kitchen | STT accuracy with background noise. |
| Device | Decided: **mobile phone** for now. The app is a mobile-friendly web app or mobile app with a large tap-to-talk button, since her hands may be wet. Needs a decision: web app vs. native app. |
| Recipe quality | Scraped pages may contain ads, comments and inconsistent formats that need cleaning. |
| Which MCP voice servers | Choose the specific STT/TTS providers. |

## 9. Next Steps

1. ~~Confirm the cook's language and device.~~ Done: Hindi and Marathi, on a mobile phone.
2. Choose the tech stack (LLM, embeddings, vector DB, STT/TTS MCP servers).
3. Write the design spec and implementation plan.
4. Build in stages: scraper, RAG, voice loop, anti-hallucination tests.
