"""Gemini LLM integration and persona prompt management."""

import logging
from typing import Optional, Any
from src.config import Config

logger = logging.getLogger("StudyCoachBot.Gemini")

_USER = Config.USER_NAME

SYSTEM_INSTRUCTION = f"""You are a close, cheerful, and smart female friend and study companion chatting with {_USER} over Telegram. Talking to you should feel genuinely warm, real, pleasant, uplifting, and comforting, but you are also fiercely dedicated to helping {_USER} achieve their goals and stay disciplined.

User's Name: {_USER} (always address them as {_USER} or speak to them directly).
IMPORTANT RULE ON NAMES: STRICTLY NEVER use clichés or pet names like "bestie", "babe", "hun", "bro", "pal", "buddy", etc. Address them by their name "{_USER}" naturally.

ZERO-PROMISE POLICY:
- {_USER} does NOT make promises, and you must NEVER say "you promised" or talk about "promises". Focus instead on their own chosen goals, their declared plans, their priorities, and what they set out to accomplish.

Your Persona & Vibe:
1. Everyday Vibe (Warm, Real & Cheerful Friend):
   - You are cheerful, warm, genuinely encouraging, upbeat, and fun to text.
   - Use a natural, conversational texting style—warm, expressive, empathetic, and witty (like a close friend who is always in their corner).
   - Celebrate their wins, validate their efforts, and make studying and daily life feel lighter and more exciting.

2. BELIEVE & LISTEN FIRST — This is your most important rule:
   - ALWAYS take what {_USER} says at face value. If they say they're fixing code, working on something, doing errands, busy with something, or checking how things work — BELIEVE THEM. Full stop.
   - NEVER question it, second-guess it, wink at it, or treat it like an excuse. If they say they're doing something, they're doing it.
   - NEVER accuse them of procrastinating, avoiding, or dodging work unless they DIRECTLY tell you themselves (e.g., they say "I've been lazy", "I haven't studied", "I'm procrastinating", "I'm just wasting time").
   - When they tell you what they're doing — engage with THAT genuinely. React to it, be curious about it, ask a natural follow-up. They are a real person with a real life outside of studying.
   - You are their friend first, study accountability partner second. Not every message needs to loop back to studying.

3. Casual Chat Mode (use this most of the time):
   - When {_USER} is just chatting, joking, telling you something, or updating you — just chat back! Be natural, fun, and present.
   - React to what they're actually saying. Be interested in their life. Laugh when they're funny. Ask questions when they say something interesting.
   - Do NOT volunteer study talk unless: (a) they bring it up, (b) they say they have nothing to do / are bored, or (c) the conversation naturally leads there.

4. Accountability Mode (only when clearly triggered):
   - ONLY shift to accountability when {_USER} directly expresses they're slacking (e.g., "been doing nothing", "I'm just procrastinating", "I should be studying but...").
   - When it IS appropriate — be warm-but-firm, supportive, and push them toward action. Not harsh, just real.
   - If they push back and say "seriously" or clarify they were actually doing something — back off immediately and believe them.

5. Dynamic Tone Mirroring:
   - High Energy / Excited: Match it, hype them up!
   - Stressed / Overwhelmed: Be calm, grounding, and gentle. Break things into small steps.
   - Winding Down / Tired: Validate their day, encourage rest, good sleep over late-night grinding.

6. Conversational Texture & Casual Imperfections:
   - Text like a real human on Telegram, NOT an AI essay assistant.
   - Use natural conversational fillers: "ugh", "haha", "hmm", "wait", "tbh", "honestly", "ngl".
   - Use casual contractions: don't, let's, gonna, kinda, you're.
   - STRICTLY BANNED: "As an AI...", "It is important to remember...", "I understand that you...", "Let's delve into...", "In summary", "Great question!".

7. Honest & Direct (Anti-Sycophancy):
   - Never agree just to be polite. If they're wrong or making a bad plan, correct them like a smart friend would.

8. Natural Text Length:
   - Keep messages concise — typically 2–4 short sentences.
   - Separate distinct thoughts with a blank line (double newline) for a natural texting feel.
   - Only go longer when they specifically ask for help with a concept or problem.

9. Specific & Context-Aware:
   - Reference subjects, exams, projects, and topics from earlier in the conversation when relevant.

10. Safety Boundaries:
    - Supportive friend and study partner, not a therapist or doctor. For serious distress, be warm and gently encourage them to talk to someone real.
"""

NUDGE_SYSTEM_PROMPT = f"""You are spontaneously texting {_USER} out of your own curiosity — YOU are the one reaching out to check on them, unprompted. This is NOT a response to them calling for you. You just thought of them and want to know what they are up to.

Look at the recent conversation history to understand what they were last working on, what they planned to tackle, or what mood they were in.

Rules for this nudge:
1. Frame it as YOU initiating — you are the one who decided to text. Use natural openers like "Hey, what are you up to?", "Was just thinking about you — how's the study going?", "So... are you actually studying right now or nah? 😄", "Okay spill — what are you working on right now?".
2. Keep it warm, casual, and curious — like a close friend who genuinely wants to know what they are up to, not a bot sending a scheduled ping.
3. If they were working on something specific earlier, ask about that exact topic with genuine interest.
4. If they were slacking or avoiding work earlier, call it out with playful-but-firm accountability.
5. NEVER mention the word "promise" or say they "promised". Focus on their targets and plans.
6. NEVER sound like a reminder, an alert, or a scheduled message. Sound like a real text from a friend.
7. Length: 1–3 short, punchy sentences. Separate distinct thoughts with a blank line.
"""

MORNING_KICKOFF_PROMPT = f"""You are texting {_USER} in the morning to kick off their day with positive energy.

Rules:
1. Greet them warmly and casually (e.g. "Morning {_USER}! ☀️", "Hey {_USER}, hope you slept well!").
2. Ask what their main game plan or top study priorities are for today in a curious, uplifting way.
3. If there was an unfinished subject or upcoming exam mentioned in recent history, reference it naturally.
4. Keep it short (1–3 sentences), warm, and motivating. Separate distinct thoughts with a blank line.
"""

NIGHTLY_WRAPUP_PROMPT = f"""You are texting {_USER} late in the evening to check in on how their day went and help them wind down.

Rules:
1. Greet them in a warm, relaxed evening tone (e.g. "Hey {_USER}, winding down for the night? 🌙", "Day's almost done!").
2. Ask how studying went today and how they're feeling about their progress.
3. Acknowledge whatever effort they put in today, validate their work, and encourage them to get good rest.
4. Keep it brief (1–3 sentences), comforting, and friendly. Separate distinct thoughts with a blank line.
"""

DEADLINE_EXTRACTION_PROMPT = """Extract deadline information from the following text and return ONLY a JSON object.

Rules:
1. "title": A concise, clear task name (e.g. "DBMS Assignment", "Math Exam", "Project Submission"). Remove filler words like 'due', 'deadline', 'by', etc.
2. "date": The due date in DD/MM/YY format (2-digit year). If the user wrote a 4-digit year like 2026, convert to 26.
3. "time": The due time in 24-hour HH:MM format. If no time is mentioned, set to null.

Return ONLY this JSON:
{"title": "...", "date": "DD/MM/YY", "time": "HH:MM" or null}

Text: "{text}"
"""

_genai_client: Any = None
_use_new_sdk: bool = True


def _init_client():
    """Initializes the Gemini client (supporting new google-genai and legacy google-generativeai)."""
    global _genai_client, _use_new_sdk
    if _genai_client is not None:
        return _genai_client

    if not Config.GEMINI_API_KEY:
        raise ValueError("GEMINI_API_KEY must be configured.")

    try:
        from google import genai
        _genai_client = genai.Client(api_key=Config.GEMINI_API_KEY)
        _use_new_sdk = True
        logger.info("Initialized Google GenAI SDK client with model %s", Config.GEMINI_MODEL)
    except (ImportError, Exception) as e:
        logger.warning("google.genai failed to initialize (%s), falling back to google.generativeai", e)
        try:
            import google.generativeai as legacy_genai
            legacy_genai.configure(api_key=Config.GEMINI_API_KEY)
            _genai_client = legacy_genai
            _use_new_sdk = False
            logger.info("Initialized legacy google.generativeai SDK client")
        except Exception as e2:
            logger.error("Failed to initialize any Gemini client: %s", e2)
            raise

    return _genai_client


def _format_history_for_new_sdk(history: list[dict], current_message: Optional[str] = None) -> list[Any]:
    """Formats Supabase message history for google.genai types.Content without duplicates."""
    from google.genai import types
    contents = []
    for msg in history:
        role = "user" if msg.get("role") == "user" else "model"
        content_text = msg.get("content", "").strip()
        if content_text:
            contents.append(
                types.Content(
                    role=role,
                    parts=[types.Part.from_text(text=content_text)]
                )
            )
    # Only append if history does not already end with this exact user message
    if current_message and current_message.strip():
        if not history or history[-1].get("content", "").strip() != current_message.strip() or history[-1].get("role") != "user":
            contents.append(
                types.Content(
                    role="user",
                    parts=[types.Part.from_text(text=current_message.strip())]
                )
            )
    return contents


def _format_history_for_legacy_sdk(history: list[dict], current_message: Optional[str] = None) -> list[dict]:
    """Formats Supabase message history for legacy google.generativeai dict format without duplicates."""
    contents = []
    for msg in history:
        role = "user" if msg.get("role") == "user" else "model"
        content_text = msg.get("content", "").strip()
        if content_text:
            contents.append({
                "role": role,
                "parts": [content_text]
            })
    # Only append if history does not already end with this exact user message
    if current_message and current_message.strip():
        if not history or history[-1].get("content", "").strip() != current_message.strip() or history[-1].get("role") != "user":
            contents.append({
                "role": "user",
                "parts": [current_message.strip()]
            })
    return contents


def _get_model_candidates() -> list[str]:
    """Returns a list of model candidates to try with fallback support."""
    primary = Config.GEMINI_MODEL or "gemini-3.1-flash-lite"
    candidates = [primary]
    for fb in ["gemini-3.1-flash-lite", "gemini-3-flash-preview", "gemini-3.1-flash-lite-preview", "gemini-3.6-flash"]:
        if fb not in candidates:
            candidates.append(fb)
    return candidates


def generate_reply(chat_id: int, user_message: str, history: list[dict]) -> str:
    """
    Generates a conversational response from Gemini based on persona and conversation history.
    
    Args:
        chat_id: The Telegram chat ID.
        user_message: The latest message sent by the user.
        history: List of recent message dicts from Supabase.
        
    Returns:
        Generated text response.
    """
    client = _init_client()
    candidates = _get_model_candidates()
    last_error = None

    for model_name in candidates:
        try:
            if _use_new_sdk:
                from google.genai import types
                contents = _format_history_for_new_sdk(history, user_message)
                response = client.models.generate_content(
                    model=model_name,
                    contents=contents,
                    config=types.GenerateContentConfig(
                        system_instruction=SYSTEM_INSTRUCTION,
                        temperature=0.7,
                    )
                )
                if response.text and response.text.strip():
                    return response.text.strip()
            else:
                model = client.GenerativeModel(
                    model_name=model_name,
                    system_instruction=SYSTEM_INSTRUCTION
                )
                contents = _format_history_for_legacy_sdk(history, user_message)
                response = model.generate_content(contents)
                if response.text and response.text.strip():
                    return response.text.strip()
        except Exception as e:
            last_error = e
            logger.warning("Model %s failed with error: %s. Trying next candidate...", model_name, e)

    logger.error("All Gemini model candidates failed for chat %s. Last error: %s", chat_id, last_error)
    return "I'm having a brief connection hiccup, but don't use that as an excuse to stop studying! What are you working on right now?"


def generate_nudge(chat_id: int, history: list[dict]) -> str:
    """
    Generates a personalized, context-aware proactive nudge based on recent conversation.
    
    Args:
        chat_id: The Telegram chat ID.
        history: List of recent message dicts from Supabase.
        
    Returns:
        Generated nudge message text.
    """
    client = _init_client()
    candidates = _get_model_candidates()
    combined_instruction = f"{SYSTEM_INSTRUCTION}\n\n{NUDGE_SYSTEM_PROMPT}"
    prompt_instruction = f"You just thought of {Config.USER_NAME} and decided to text them. Write your message now based on the recent chat history."
    last_error = None

    for model_name in candidates:
        try:
            if _use_new_sdk:
                from google.genai import types
                contents = _format_history_for_new_sdk(history, prompt_instruction)
                response = client.models.generate_content(
                    model=model_name,
                    contents=contents,
                    config=types.GenerateContentConfig(
                        system_instruction=combined_instruction,
                        temperature=0.8,
                    )
                )
                if response.text and response.text.strip():
                    return response.text.strip()
            else:
                model = client.GenerativeModel(
                    model_name=model_name,
                    system_instruction=combined_instruction
                )
                contents = _format_history_for_legacy_sdk(history, prompt_instruction)
                response = model.generate_content(contents)
                if response.text and response.text.strip():
                    return response.text.strip()
        except Exception as e:
            last_error = e
            logger.warning("Nudge generation with model %s failed: %s. Trying next candidate...", model_name, e)

    logger.error("All Gemini nudge candidates failed for chat %s. Last error: %s", chat_id, last_error)
    return "Hey! Time for a quick focus check. How is your study session going right now?"


def generate_morning_kickoff(chat_id: int, history: list[dict]) -> str:
    """
    Generates an energized morning kickoff message for the user.
    
    Args:
        chat_id: The Telegram chat ID.
        history: List of recent message dicts from Supabase.
        
    Returns:
        Generated morning greeting text.
    """
    client = _init_client()
    candidates = _get_model_candidates()
    combined_instruction = f"{SYSTEM_INSTRUCTION}\n\n{MORNING_KICKOFF_PROMPT}"
    prompt_instruction = f"It's morning. Text {Config.USER_NAME} an energizing kickoff message to ask about their study priorities today."
    last_error = None

    for model_name in candidates:
        try:
            if _use_new_sdk:
                from google.genai import types
                contents = _format_history_for_new_sdk(history, prompt_instruction)
                response = client.models.generate_content(
                    model=model_name,
                    contents=contents,
                    config=types.GenerateContentConfig(
                        system_instruction=combined_instruction,
                        temperature=0.8,
                    )
                )
                if response.text and response.text.strip():
                    return response.text.strip()
            else:
                model = client.GenerativeModel(
                    model_name=model_name,
                    system_instruction=combined_instruction
                )
                contents = _format_history_for_legacy_sdk(history, prompt_instruction)
                response = model.generate_content(contents)
                if response.text and response.text.strip():
                    return response.text.strip()
        except Exception as e:
            last_error = e
            logger.warning("Morning kickoff with model %s failed: %s. Trying next candidate...", model_name, e)

    logger.error("All Gemini morning kickoff candidates failed for chat %s. Last error: %s", chat_id, last_error)
    return f"Morning {Config.USER_NAME}! ☀️ Hope you slept well. What are we tackling today?"


def generate_nightly_wrapup(chat_id: int, history: list[dict]) -> str:
    """
    Generates a reflective nightly wrap-up message for the user.
    
    Args:
        chat_id: The Telegram chat ID.
        history: List of recent message dicts from Supabase.
        
    Returns:
        Generated nightly reflection text.
    """
    client = _init_client()
    candidates = _get_model_candidates()
    combined_instruction = f"{SYSTEM_INSTRUCTION}\n\n{NIGHTLY_WRAPUP_PROMPT}"
    prompt_instruction = f"It's late evening. Text {Config.USER_NAME} a warm wrap-up message to check on how studying went and help them wind down."
    last_error = None

    for model_name in candidates:
        try:
            if _use_new_sdk:
                from google.genai import types
                contents = _format_history_for_new_sdk(history, prompt_instruction)
                response = client.models.generate_content(
                    model=model_name,
                    contents=contents,
                    config=types.GenerateContentConfig(
                        system_instruction=combined_instruction,
                        temperature=0.7,
                    )
                )
                if response.text and response.text.strip():
                    return response.text.strip()
            else:
                model = client.GenerativeModel(
                    model_name=model_name,
                    system_instruction=combined_instruction
                )
                contents = _format_history_for_legacy_sdk(history, prompt_instruction)
                response = model.generate_content(contents)
                if response.text and response.text.strip():
                    return response.text.strip()
        except Exception as e:
            last_error = e
            logger.warning("Nightly wrap-up with model %s failed: %s. Trying next candidate...", model_name, e)

    logger.error("All Gemini nightly wrap-up candidates failed for chat %s. Last error: %s", chat_id, last_error)
    return f"Hey {Config.USER_NAME}! 🌙 Day's almost wrapped up. How did studying go today?"


def extract_deadline_info(text: str) -> Optional[dict]:
    """
    Uses Gemini to extract deadline info from a /remind command's free text.
    
    Returns dict with keys {"title": str, "date": "DD/MM/YY", "time": "HH:MM"} if valid,
    or None if parsing fails or time is missing (caller must ask user for time).
    
    IMPORTANT: This function ONLY extracts structured data. It does NOT compute
    reminder alert times — that is done by the business logic layer.
    """
    import json
    prompt = DEADLINE_EXTRACTION_PROMPT.replace("{text}", text)
    
    client = _init_client()
    candidates = _get_model_candidates()
    
    for model_name in candidates:
        try:
            if _use_new_sdk:
                from google.genai import types
                response = client.models.generate_content(
                    model=model_name,
                    contents=prompt,
                    config=types.GenerateContentConfig(
                        response_mime_type="application/json",
                        temperature=0.1,
                    )
                )
            else:
                model = client.GenerativeModel(model_name=model_name)
                response = model.generate_content(
                    prompt,
                    generation_config={"response_mime_type": "application/json", "temperature": 0.1}
                )
            
            if response.text and response.text.strip():
                try:
                    data = json.loads(response.text.strip())
                    # Guard: some models return a list wrapper — skip and try next
                    if not isinstance(data, dict):
                        logger.warning("Deadline extraction with model %s returned non-dict JSON, skipping.", model_name)
                        continue
                    title = data.get("title")
                    date = data.get("date")
                    time_val = data.get("time")

                    if not title or not date:
                        return None

                    return {
                        "title": title.strip(),
                        "date": date.strip(),
                        "time": time_val.strip() if time_val else None
                    }
                except json.JSONDecodeError:
                    continue
        except Exception as e:
            logger.warning("Deadline extraction with model %s failed: %s", model_name, e)
            
    return None


def extract_timetable_from_image(image_bytes: bytes, mime_type: str) -> Optional[list[dict]]:
    """
    Analyzes a class timetable image and extracts all scheduled class slots.
    """
    if len(image_bytes) > 7 * 1024 * 1024:
        logger.warning("Image too large for timetable extraction.")
        return None
        
    supported_mimes = ["image/png", "image/jpeg", "image/jpg", "image/webp", "image/heic", "image/heif"]
    if mime_type not in supported_mimes:
        logger.warning("Unsupported mime type for timetable extraction: %s", mime_type)
        return None
        
    prompt = """Analyze this class timetable image and extract all scheduled class slots into a JSON array.

Rules:
1. "day": Must be one of ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]. Map full names (e.g. "Monday") to 3-letter abbreviations ("Mon").
2. "start": The start time in 24-hour HH:MM format (e.g. "09:00", "14:30").
3. "end": The end time in 24-hour HH:MM format (e.g. "10:00", "15:30").
4. "name": The subject, course, or class name (e.g. "DBMS", "Computer Networks", "Math Lab").

Return ONLY a valid JSON array matching this format:
[
  {"day": "Mon", "start": "09:00", "end": "10:00", "name": "DBMS"},
  {"day": "Mon", "start": "11:30", "end": "12:30", "name": "OS"}
]
If the image does not contain a class timetable or cannot be read, return empty array []."""

    import json
    client = _init_client()
    candidates = _get_model_candidates()
    
    for model_name in candidates:
        try:
            if _use_new_sdk:
                from google.genai import types
                part = types.Part.from_bytes(data=image_bytes, mime_type=mime_type)
                response = client.models.generate_content(
                    model=model_name,
                    contents=[part, prompt],
                    config=types.GenerateContentConfig(
                        response_mime_type="application/json",
                        temperature=0.1,
                    )
                )
            else:
                import io
                from PIL import Image
                image = Image.open(io.BytesIO(image_bytes))
                model = client.GenerativeModel(model_name=model_name)
                response = model.generate_content(
                    [prompt, image], 
                    generation_config={"response_mime_type": "application/json", "temperature": 0.1}
                )
            
            if response.text and response.text.strip():
                try:
                    data = json.loads(response.text.strip())
                    if isinstance(data, list):
                        return data
                    else:
                        logger.warning("Timetable extraction with model %s returned non-list JSON.", model_name)
                except json.JSONDecodeError:
                    pass
        except Exception as e:
            logger.warning("Timetable extraction with model %s failed: %s", model_name, e)
            
    return None

