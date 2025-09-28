# integrated_conversation.py
import os
os.environ["GRPC_VERBOSITY"] = "ERROR"
os.environ["GRPC_TRACE"] = ""

import time
import traceback
import speech_recognition as sr
from logger import log_entry, close_log
from stt import recognize_with_retry
from nlp import correct_transcription, generate_response
from cache import get_cached, set_cached

# Try to import TTS - use simple version if main one fails
try:
    from tts import speak
    print("✅ Using advanced TTS")
except ImportError:
    try:
        from tts_simple import speak
        print("✅ Using simple TTS fallback")
    except ImportError:
        print("❌ No TTS module available")
        def speak(text):
            print(f"🔊 [AUDIO]: {text}")  # Text-only fallback


EXIT_KEYWORDS = ("stop conversation", "goodbye", "exit", "quit", "stop", "hang up", "bye", "end")

SMALLTALK_MAP = {
    "hi": "Hi — I'm NeoCall's virtual agent. How can I help you today?",
    "hello": "Hello! How can I assist you with NeoCall?",
    "how are you": "I'm doing fine — thanks for asking. How can I assist you today?",
    "thanks": "You're welcome!",
    "thank you": "You're welcome!",
    "good morning": "Good morning! How can I help?",
    "good evening": "Good evening! How can I help?"
}

def is_exit_command(text: str) -> bool:
    if not text:
        return False
    t = text.lower().strip()
    return any(kw in t for kw in EXIT_KEYWORDS)

def smalltalk_reply(text: str) -> str | None:
    if not text:
        return None
    t = text.lower()
    # simple contains match for known smalltalk phrases
    for k, v in SMALLTALK_MAP.items():
        if k in t:
            return v
    return None

def transcribe_and_chat():
    recognizer = sr.Recognizer()
    mic = sr.Microphone()

    print("🎤 Integrated conversation started... (Ctrl+C to stop)\n")

    state = {"intent": None, "call_volume": None, "frequency": None}

    # Initial microphone calibration
    with mic as source:
        print("🔧 Adjusting for ambient noise...")
        recognizer.adjust_for_ambient_noise(source)
        print("✅ Ready to listen!\n")

    try:
        while True:
            try:
                print("🧑 You (speak): ", end="", flush=True)
                with mic as source:
                    raw_text = recognize_with_retry(recognizer, mic)

                if raw_text is None:
                    print("🤖 Sorry, I didn't catch that. Please try again.")
                    log_entry("System", "Missed input / unclear speech")
                    time.sleep(0.5)
                    continue

                print(raw_text)
                log_entry("You (raw)", raw_text)

                # Raw exit check
                if is_exit_command(raw_text):
                    print("🤖 Exit command received (raw). Ending conversation.")
                    log_entry("System", "Exit command received (raw)")
                    break

                # Autocorrect / normalization (may be KB short answer)
                corrected_text = correct_transcription(raw_text)
                log_entry("You (corrected)", corrected_text)

                # Corrected exit check
                if is_exit_command(corrected_text):
                    print("🤖 Exit command received (corrected). Ending conversation.")
                    log_entry("System", "Exit command received (corrected)")
                    break

                # Smalltalk quick handler
                st = smalltalk_reply(corrected_text)
                if st:
                    bot_text = st
                    print(f"🤖 Gemini (smalltalk): {bot_text}")
                    log_entry("Gemini (smalltalk)", bot_text)
                else:
                    # Check cache first
                    cached = get_cached(corrected_text)
                    if cached:
                        bot_text = cached
                        print(f"🤖 Gemini (cached): {bot_text}")
                        log_entry("Gemini (cached)", bot_text)
                    else:
                        bot_text = generate_response(corrected_text, state)
                        print(f"🤖 Gemini: {bot_text}")
                        log_entry("Gemini", bot_text)

                # Speak response (protected)
                print("🔊 Speaking response...")
                try:
                    speak(bot_text)
                    print("✅ Response spoken successfully")
                except Exception as tts_exc:
                    print(f"⚠️ TTS error: {tts_exc}")
                    log_entry("Error", f"TTS error: {tts_exc}")
                    traceback.print_exc()

                # Re-calibrate mic after speaking to avoid device state issues
                print("🔧 Re-calibrating microphone...")
                try:
                    with mic as source:
                        recognizer.adjust_for_ambient_noise(source, duration=0.6)
                    print("✅ Microphone ready for next input\n")
                except Exception as cal_exc:
                    print(f"⚠️ Mic re-calibration failed (non-fatal): {cal_exc}")
                    log_entry("Error", f"Mic re-calibration failed: {cal_exc}")
                    traceback.print_exc()

                time.sleep(0.5)

            except KeyboardInterrupt:
                print("\n🛑 KeyboardInterrupt received. Exiting gracefully...")
                log_entry("System", "KeyboardInterrupt")
                break

            except Exception as loop_exc:
                print(f"⚠️ Unexpected error in conversation loop: {loop_exc}")
                log_entry("Error", f"Unexpected loop error: {loop_exc}")
                traceback.print_exc()
                print("🔄 Continuing conversation...")
                time.sleep(1.0)
                continue

    except Exception as main_exc:
        print(f"⚠️ Main conversation error: {main_exc}")
        log_entry("Error", f"Main conversation error: {main_exc}")
        traceback.print_exc()

    finally:
        print("\n🛑 Conversation ended. Cleaning up...")
        try:
            close_log()
        except Exception as cleanup_exc:
            print(f"⚠️ Cleanup error: {cleanup_exc}")
        print("✅ Cleanup complete. Goodbye!")


if __name__ == "__main__":
    transcribe_and_chat()
