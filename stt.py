import speech_recognition as sr

def recognize_with_retry(recognizer, mic, retries=2):
    for attempt in range(retries):
        try:
            audio = recognizer.listen(mic, timeout=10, phrase_time_limit=8)
            return recognizer.recognize_google(audio)
        except sr.WaitTimeoutError:
            print("⏳ Listening timed out, no speech detected.")
            if attempt < retries - 1:
                print("🤖 Please try again...")
            else:
                return None
        except sr.UnknownValueError:
            if attempt < retries - 1:
                print("🤖 Sorry, I didn’t catch that — could you repeat?")
            else:
                return None
        except sr.RequestError as e:
            print(f"⚠️ STT service error: {e}")
            return None
    return None
