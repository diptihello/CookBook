# Phase 0: De-risk

Date: 2026-12-25

## A. Recipe pages (done, awaiting your confirmation)

Checked on 2026-12-25: every page below loads, has a schema.org `Recipe` block with `recipeInstructions`, and none of the three sites' robots.txt files blocks recipe pages.

| # | Dish | Page | Site |
|---|------|------|------|
| 1 | Rice | https://www.indianhealthyrecipes.com/basmati-rice/ | indianhealthyrecipes |
| 2 | Tur Dal Fry | https://www.vegrecipesofindia.com/arhar-dal-fry-recipe/ | vegrecipesofindia |
| 3 | Paneer Paratha | https://madhurasrecipe.com/stuffed-paneer-paratha | madhurasrecipe |
| 4 | Aloo Sabji | https://madhurasrecipe.com/veg/dry-aloo-sabzi | madhurasrecipe |
| 5 | Bhindi Sabji | https://madhurasrecipe.com/veg-sabzi/bhindi-fry | madhurasrecipe |
| 6 | Gajar Halwa | https://www.indianhealthyrecipes.com/carrot-halwa-recipe-gajar-ka-halwa-recipe/ | indianhealthyrecipes |
| 7 | Shankarpali | https://madhurasrecipe.com/snacks/shankarpali | madhurasrecipe |
| 8 | Aloo Paratha | https://madhurasrecipe.com/breads/aloo-paratha | madhurasrecipe |
| 9 | Dal Tadka | https://www.indianhealthyrecipes.com/dal-tadka/ | indianhealthyrecipes |
| 10 | Jeera Rice | https://www.indianhealthyrecipes.com/jeera-rice-recipe/ | indianhealthyrecipes |

Choices to confirm:
- **Madhura's pages preferred.** Pages from madhurasrecipe.com are used where an English version exists. The pages titled "Marathi Recipe" or "Hindi Recipe" were avoided, because they may be written in Marathi or Hindi and the library must be English.
- **Rice** is basmati rice, plain boiled. Madhura's site has no plain rice page.
- **Aloo Sabji** is the dry version (potatoes with onion, garlic and mustard). The alternative is a tomato-gravy potato curry. Say if she makes the gravy style.
- **Bhindi Sabji** is Madhura's bhindi fry.
- **Tur Dal Fry** is the home-style arhar dal page, not the restaurant-style dal fry.
- **Dal Tadka** and **Tur Dal Fry** are close dishes, so a question like "how to make dal" will need to ask which one she means. That is already in the plan.

## B. Voice: our own free MCP server (decided)

Decision: no paid voice API. We build **one MCP server of our own** (`voice_server`) that runs free open-source models on this PC. It offers speech-to-text and text-to-speech.

Order of languages:
1. **English first.** The whole app is built and tested in English.
2. **Hindi next**, once English works. Hindi voices are added to the same server, and Hindi/English translation is built then.
3. **Marathi last**, only if Hindi works well.

No Hindi/English translation is built until the Hindi phase.

Earlier research (kept for reference): Sarvam AI's official MCP server supports Hindi and Marathi but charges per use, so it is not used now. It stays a fallback if free Marathi voices are not good enough.

Candidate free models (to verify, nothing tested yet):
- Speech-to-text: Whisper (via faster-whisper). It lists English, Hindi and Marathi.
- Text-to-speech: an open-source engine with an English voice now (for example Piper), and Hindi and Marathi voices to check later (for example Meta MMS-TTS).

Risks: free Hindi and especially Marathi voices may sound robotic, and Whisper's Marathi accuracy may be weaker. Both are checked in Phase 7 and Phase 8 with real recordings, and the plan allows stopping there.

No API key or paid account is needed. Sample recordings from the cook are still useful for the Hindi phase.

## Voice as built in Phase 4 (2026-12-25)

- Our own MCP server `voice_server` (run with `python -m voice_server.server`; the app starts it) offers two tools: `speech_to_text` and `text_to_speech`.
- **Speech-to-text:** Groq's hosted Whisper (`whisper-large-v3-turbo`) on the free tier. It also supports Hindi and Marathi for later. A dish-name vocabulary hint is sent with every request.
- **Text-to-speech:** Windows' built-in voices (Microsoft Zira, offline, free). Robotic but clear. A nicer English voice is available by accepting the terms for `canopylabs/orpheus-v1-english` at https://console.groq.com/playground?model=canopylabs%2Forpheus-v1-english and setting `VOICE_TTS=groq` in `.env`.
- No existing MCP voice server was installed: the free hosted Whisper plus Windows voices needed no large downloads and no extra setup, so we kept our own small server.
- **Not done yet:** Hindi and Marathi speech output (Windows has no Hindi or Marathi voice installed here), so those need a different engine in the extended goal.
- **Phase 5 caution:** browsers only allow the microphone on `localhost` or on HTTPS pages. A phone opening `http://<pc-address>:8000` will not be allowed to record, so Phase 5 needs HTTPS (for example a tunnel or a local certificate).
