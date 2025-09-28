# nlp.py
import os
import re
import time
import traceback
from dotenv import load_dotenv
from cache import get_cached, set_cached

load_dotenv()

# Configuration
GEMINI_API_KEY = os.getenv("GOOGLE_API_KEY")
if not GEMINI_API_KEY:
    raise ValueError("❌ GOOGLE_API_KEY not found in .env file")

# Allow user override for exact model (if available in account)
_model_env = os.getenv("GEMINI_MODEL")

# Choose a cheap default candidate (you can change GEMINI_MODEL in .env)
# "mini" / "small" models generally cost less (subject to your account)
DEFAULT_MODEL = _model_env or "gemini-1.5-mini"

# Keep counters for NLU health
_nlu_failure_count = 0
_nlu_failure_threshold = 3
_nlu_available = True

# SDK support (try new genai then legacy)
_use_new_sdk = False
_client_new = None
_legacy_genai = None
_legacy_model_obj = None
_legacy_model_name = None
_model_name = DEFAULT_MODEL

# Attempt to import SDKs (graceful fallback)
try:
    from google import genai as genai_new
    _client_new = genai_new.Client(api_key=GEMINI_API_KEY)
    _use_new_sdk = True
    print(f"NLU: new genai SDK available; model candidate '{_model_name}'")
except Exception:
    try:
        import google.generativeai as genai_legacy
        genai_legacy.configure(api_key=GEMINI_API_KEY)
        _legacy_genai = genai_legacy
        _use_new_sdk = False
        print(f"NLU: legacy generativeai SDK available; model candidate '{_model_name}'")
    except Exception as e:
        raise RuntimeError("No Google GenAI SDK found. Install 'google-genai' or 'google-generativeai'") from e

# Load KB
KB_PATH = "knowledge_base.md"
try:
    with open(KB_PATH, "r", encoding="utf-8") as f:
        knowledge_base = f.read()
except FileNotFoundError:
    knowledge_base = ""
    print(f"Warning: {KB_PATH} not found — local KB fallback will be empty.")


# ---------- Local KB helpers ----------
def _first_paragraph_after_heading(heading_regex: str) -> str | None:
    if not knowledge_base:
        return None
    m = re.search(heading_regex, knowledge_base, flags=re.I)
    if not m:
        return None
    start = m.end()
    rest = knowledge_base[start:].lstrip()
    para = re.split(r'\n\s*\n', rest, maxsplit=1)[0].strip()
    return para or None

def _find_line_field(field_name: str) -> str | None:
    if not knowledge_base:
        return None
    pattern = rf'^\s*{re.escape(field_name)}\s*:\s*(.+)$'
    m = re.search(pattern, knowledge_base, flags=re.I | re.M)
    if m:
        return m.group(1).strip()
    return None

def _extract_pricing_snippet() -> str | None:
    if not knowledge_base:
        return None
    m = re.search(r'^\s*(?:\d+\.\s*)?Pricing\b.*$', knowledge_base, flags=re.I | re.M)
    if not m:
        m = re.search(r'Pricing & Plans', knowledge_base, flags=re.I)
    if not m:
        return None
    start = m.end()
    rest = knowledge_base[start:].lstrip()
    para = re.split(r'\n\s*\n', rest, maxsplit=1)[0].strip()
    if para:
        lines = [ln.strip() for ln in para.splitlines() if ln.strip()]
        snippet = " ".join(lines)[:700]
        return snippet
    return None

def _kb_lookup_short_answer(user_text: str) -> str | None:
    """
    Targeted KB lookups for common intents (CEO, CTO, pricing, overview, simple FAQs).
    Returns a short human-friendly string or None if not confident.
    """
    if not knowledge_base:
        return None
    ut = (user_text or "").strip().lower()

    # CEO
    if re.search(r'\b(ceo|who is the ceo|who is .*ceo)\b', ut):
        ceo = _find_line_field("CEO")
        if ceo:
            return f"NeoCall's CEO is {ceo}."
        m = re.search(r"(maher muhammad shamoon abbas|maher|shamoon|abbas)", knowledge_base, flags=re.I)
        if m:
            return f"NeoCall's CEO is {m.group(0).strip()}."

    # CTO
    if re.search(r'\b(cto|who is the cto)\b', ut):
        cto = _find_line_field("CTO")
        if cto:
            return f"NeoCall's CTO is {cto}."

    # Pricing / Plans
    if re.search(r'\b(price|pricing|plan|plans|cost)\b', ut):
        pricing = _extract_pricing_snippet()
        if pricing:
            return f"Pricing: {pricing}"

    # Company overview
    if re.search(r'\b(neocall|new call|what is neocall|tell me about neocall)\b', ut):
        overview = _first_paragraph_after_heading(r'^\s*\d+\.\s*Company Overview\b')
        if not overview:
            m = re.search(r'(NeoCall.*?)(\n\s*\n|\Z)', knowledge_base, flags=re.I | re.S)
            if m:
                overview = m.group(1).strip()
        if overview:
            sentences = re.split(r'(?<=[.!?])\s+', overview.strip())
            return " ".join(sentences[:2]).strip()

    # FAQ-ish: try token matching
    if re.search(r'\b(what|how|why|when|where|does)\b', ut):
        kb_sentences = re.split(r'(?<=[.!?])\s+', knowledge_base)
        tokens = [t for t in re.findall(r'\w+', ut) if len(t) > 3][:6]
        if tokens:
            best = None
            best_score = 0
            for s in kb_sentences:
                s_low = s.lower()
                score = sum(1 for t in tokens if t in s_low)
                if score > best_score and len(s_low) > 10:
                    best_score = score
                    best = s.strip()
            if best_score > 0 and best:
                return best[:500]

    return None


# ---------- SDK call wrappers ----------
def _call_new_sdk(prompt: str, model_name: str) -> str:
    resp = _client_new.models.generate_content(model=model_name, contents=prompt)
    # try common fields:
    if hasattr(resp, "text") and resp.text:
        return resp.text
    if isinstance(resp, dict):
        return resp.get("text") or resp.get("output") or str(resp)
    if hasattr(resp, "candidates") and resp.candidates:
        return " ".join(getattr(c, "text", str(c)) for c in resp.candidates)
    return str(resp)

def _call_legacy_sdk(prompt: str, model_name: str) -> str:
    global _legacy_model_obj, _legacy_model_name
    if _legacy_model_obj is None or _legacy_model_name != model_name:
        _legacy_model_obj = _legacy_genai.GenerativeModel(model_name)
        _legacy_model_name = model_name
    resp = _legacy_model_obj.generate_content(prompt)
    if hasattr(resp, "text"):
        return resp.text
    if isinstance(resp, dict):
        return resp.get("text") or str(resp)
    return str(resp)


def _generate_with_retries(prompt: str, model_name: str, retries: int = 2, backoff: float = 1.0) -> str:
    global _nlu_failure_count, _nlu_available
    attempt = 0
    while True:
        attempt += 1
        try:
            if _use_new_sdk:
                return _call_new_sdk(prompt, model_name)
            else:
                return _call_legacy_sdk(prompt, model_name)
        except Exception as e:
            err_txt = str(e).lower()
            # Rate-limit / quota errors
            if ("429" in err_txt) or ("quota" in err_txt) or ("rate limit" in err_txt) or ("exceeded" in err_txt):
                if attempt <= retries:
                    sleep_for = backoff * (2 ** (attempt - 1))
                    print(f"[NLU] rate-limited (attempt {attempt}/{retries}). Backing off {sleep_for}s and retrying...")
                    time.sleep(sleep_for)
                    continue
                # mark NLU as unhealthy for this session
                _nlu_failure_count += 1
                print(f"[NLU ERROR] quota/rate error: {e}")
                if _nlu_failure_count >= _nlu_failure_threshold:
                    _nlu_available = False
                raise
            # Model not found or unsupported -> re-raise so caller can fallback
            if ("404" in err_txt) or ("not found" in err_txt) or ("unsupported" in err_txt):
                print(f"[NLU ERROR] model not found or unsupported: {e}")
                # increment failure flag but do not keep trying forever
                _nlu_failure_count += 1
                if _nlu_failure_count >= _nlu_failure_threshold:
                    _nlu_available = False
                raise
            # other errors -> re-raise
            raise


# ---------- Public functions ----------
def correct_transcription(raw_text: str) -> str:
    """
    Attempt KB quick matches first (cheap), otherwise ask NLU to autocorrect.
    If NLU unavailable or fails, return normalized raw text.
    """
    if not raw_text:
        return raw_text
    local_normalized = raw_text.replace("new call", "NeoCall")
    # KB quick answer: if this is effectively a KB question, return KB short answer here
    kb_quick = _kb_lookup_short_answer(local_normalized)
    if kb_quick:
        return kb_quick

    if not _nlu_available:
        # fallback: return normalized raw text (reduce extra calls)
        return local_normalized

    prompt = f"""
You are an ASR autocorrector for short customer-service style utterances.
- Fix mistakes introduced by speech recognition.
- Normalize informal language.
- If the phrase "new call" appears, replace it with "NeoCall".
- Return only the corrected text (single line).
Input: {local_normalized}
"""
    try:
        out = _generate_with_retries(prompt, _model_name, retries=2, backoff=1.0)
        return out.strip()
    except Exception as e:
        print(f"[NLU ERROR] Autocorrect failed: {e}")
        return local_normalized


def generate_response(user_text: str, state: dict) -> str:
    """
    Main response entry. Uses caching and KB-first logic to avoid unnecessary NLU calls.
    """
    if not user_text or not user_text.strip():
        return "Sorry, I didn't catch that."

    # Check disk cache first
    cached = get_cached(user_text)
    if cached:
        return cached

    # KB-first: cheap local answer
    kb = _kb_lookup_short_answer(user_text)
    if kb:
        set_cached(user_text, kb)
        return kb

    # If NLU is disabled for this session, fallback to a helpful apology / KB fallback
    if not _nlu_available:
        kb_fallback = _kb_lookup_short_answer(user_text)
        if kb_fallback:
            set_cached(user_text, f"(NLU-unavailable) {kb_fallback}")
            return f"(NLU-unavailable) {kb_fallback}"
        return "Sorry, I couldn't process that right now. Please try again."

    # update state for simple intents
    if "price" in user_text.lower() or "plan" in user_text.lower():
        state["intent"] = "pricing"

    try:
        from state_manager import extract_entities
        state = extract_entities(user_text, state)
    except Exception:
        pass

    # Persona + brevity instruction
    persona = ("You are NeoCall's concise virtual agent. Speak like a friendly human agent: "
               "use contractions where natural, be polite, and keep replies to 1–2 short sentences. "
               "If uncertain, ask one clarifying question.")

    prompt = f"""
{persona}

Always prioritize knowledge from this business context:
---
{knowledge_base}
---
Current state: {state}
User said: "{user_text}"
"""
    try:
        out = _generate_with_retries(prompt, _model_name, retries=2, backoff=1.0)
        # Trim to 2 short sentences
        sentences = re.split(r'(?<=[.!?])\s+', out.strip())
        answer = " ".join(sentences[:2]).strip()
        if answer:
            set_cached(user_text, answer)
            return answer
    except Exception as e:
        print(f"[NLU ERROR] model '{_model_name}' failed: {e}")
        # fallback to KB answer if helpful
        kb_fallback = _kb_lookup_short_answer(user_text)
        if kb_fallback:
            set_cached(user_text, f"(NLU unavailable) {kb_fallback}")
            return f"(NLU unavailable) {kb_fallback}"
        # final apology
        return "Sorry, I couldn't process that right now. Please try again."
