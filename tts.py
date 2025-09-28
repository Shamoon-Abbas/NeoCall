import os
import shutil
import tempfile
import requests
from dotenv import load_dotenv
import time
import traceback
import subprocess

import simpleaudio as sa
from pydub import AudioSegment

load_dotenv()

ELEVENLABS_API_KEY = os.getenv("ELEVENLABS_API_KEY")
ELEVENLABS_VOICE_ID = os.getenv("ELEVENLABS_VOICE_ID")

if not ELEVENLABS_API_KEY or not ELEVENLABS_VOICE_ID:
    raise ValueError("Missing ELEVENLABS_API_KEY or ELEVENLABS_VOICE_ID in .env")

# Configure ffmpeg paths
ffmpeg_path = shutil.which("ffmpeg") or os.getenv("FFMPEG_PATH")
ffprobe_path = shutil.which("ffprobe") or os.getenv("FFPROBE_PATH")

if ffmpeg_path:
    AudioSegment.converter = ffmpeg_path
    if ffprobe_path:
        AudioSegment.ffprobe = ffprobe_path
    else:
        try:
            guessed = ffmpeg_path.replace("ffmpeg.exe", "ffprobe.exe").replace("ffmpeg", "ffprobe")
            if os.path.exists(guessed):
                AudioSegment.ffprobe = guessed
        except Exception:
            pass


def _play_wav_file_synchronous(filename: str):
    """Play WAV file synchronously using platform-specific methods"""
    if os.name == "nt":  # Windows
        try:
            import winsound
            print("🎵 Playing with winsound...")
            winsound.PlaySound(filename, winsound.SND_FILENAME)
            print("✅ winsound playback successful")
            return True
        except ImportError:
            print("⚠️ winsound not available")
        except Exception as e:
            print(f"⚠️ winsound playback failed: {e}")

        # Fallback to PowerShell with corrected syntax
        try:
            print("🎵 Trying PowerShell SoundPlayer...")
            ps_path = filename.replace('\\', '\\\\')
            ps_command = f'(New-Object Media.SoundPlayer "{ps_path}").PlaySync()'
            subprocess.run(['powershell', '-ExecutionPolicy', 'Bypass', '-Command', ps_command], 
                         check=True, timeout=30, capture_output=True, text=True)
            print("✅ PowerShell playback successful")
            return True
        except Exception as e:
            print(f"⚠️ PowerShell method failed: {e}")

    # Fallback to simpleaudio for all platforms
    try:
        print("🎵 Playing with simpleaudio...")
        wave_obj = sa.WaveObject.from_wave_file(filename)
        play_obj = wave_obj.play()
        start_time = time.time()
        timeout = 30  # 30-second timeout
        while play_obj.is_playing():
            time.sleep(0.1)
            if time.time() - start_time > timeout:
                print("⚠️ simpleaudio playback timeout, stopping...")
                play_obj.stop()
                break
        print("✅ simpleaudio playback successful")
        return True
    except Exception as e:
        print(f"⚠️ simpleaudio playback failed: {e}")

    return False


def _play_wav_bytes_with_simpleaudio(wav_bytes: bytes):
    """Play WAV bytes synchronously with proper cleanup"""
    tf = None
    try:
        tf = tempfile.NamedTemporaryFile(delete=False, suffix=".wav")
        tf.write(wav_bytes)
        tf.flush()
        tf.close()
        print(f"💾 Saved audio to: {tf.name}")

        if _play_wav_file_synchronous(tf.name):
            return
        else:
            raise Exception("All playback methods failed")

    finally:
        if tf:
            try:
                time.sleep(0.5)  # Ensure file is released
                os.unlink(tf.name)
                print(f"🗑️ Cleaned up: {tf.name}")
            except Exception as e:
                print(f"⚠️ Failed to delete {tf.name}: {e}")


def _convert_bytes_to_wav_and_play(bytes_data: bytes, src_format_hint: str = None):
    """Convert audio bytes to WAV and play synchronously"""
    tf_in = None
    tf_out = None
    try:
        print("🔄 Creating temporary input file...")
        tf_in = tempfile.NamedTemporaryFile(delete=False, suffix=".in")
        tf_in.write(bytes_data)
        tf_in.flush()
        tf_in.close()
        print(f"✅ Temporary input file created: {tf_in.name}")

        print("🔄 Converting audio format...")
        if src_format_hint:
            audio = AudioSegment.from_file(tf_in.name, format=src_format_hint)
        else:
            audio = AudioSegment.from_file(tf_in.name)
        print("✅ Audio loaded successfully")

        tf_out = tempfile.NamedTemporaryFile(delete=False, suffix=".wav")
        audio.export(tf_out.name, format="wav")
        tf_out.close()
        print(f"✅ Audio converted to WAV: {tf_out.name}")

        if _play_wav_file_synchronous(tf_out.name):
            return
        else:
            raise Exception("All playback methods failed")

    finally:
        for p in (tf_in.name if tf_in else None, tf_out.name if tf_out else None):
            if p:
                try:
                    time.sleep(0.5)  # Ensure file is released
                    os.unlink(p)
                    print(f"🗑️ Deleted: {p}")
                except Exception as e:
                    print(f"⚠️ Failed to delete {p}: {e}")


def _play_pcm_bytes_synchronous(pcm_bytes: bytes, sample_rate: int = 22050):
    """Play raw PCM audio synchronously using simpleaudio with robust error handling"""
    try:
        print("🎵 Playing PCM audio with simpleaudio...")
        wave_obj = sa.WaveObject(pcm_bytes, num_channels=1, bytes_per_sample=2, sample_rate=sample_rate)
        play_obj = wave_obj.play()
        start_time = time.time()
        timeout = 30  # 30-second timeout
        while play_obj.is_playing():
            time.sleep(0.1)
            if time.time() - start_time > timeout:
                print("⚠️ PCM playback timeout, stopping...")
                play_obj.stop()
                break
        print("✅ PCM playback successful")
        return True
    except Exception as e:
        print(f"⚠️ PCM playback failed: {e}")
        traceback.print_exc()
        return False


def speak(text: str, timeout: int = 30):
    """
    Convert text to speech using ElevenLabs API and play it synchronously.
    Returns after audio playback is complete or failed.
    """
    if not text or not text.strip():
        print("⚠️ Empty text provided to speak()")
        return

    print(f"🔊 Converting text to speech: '{text[:50]}{'...' if len(text) > 50 else ''}'")

    # Try WAV first (more reliable based on tts_simple.py success)
    url = f"https://api.elevenlabs.io/v1/text-to-speech/{ELEVENLABS_VOICE_ID}"
    headers = {
        "xi-api-key": ELEVENLABS_API_KEY,
        "Content-Type": "application/json",
        "Accept": "audio/wav"
    }
    payload = {
        "text": text,
        "model_id": "eleven_monolingual_v1",
        "voice_settings": {
            "stability": 0.75,
            "similarity_boost": 0.75,
            "style": 0.0,
            "use_speaker_boost": True
        }
    }

    try:
        print("📡 Requesting WAV audio from ElevenLabs...")
        resp = requests.post(url, json=payload, headers=headers, timeout=timeout)
    except requests.RequestException as e:
        print(f"⚠️ ElevenLabs WAV request failed: {e}")
        return

    if resp.status_code != 200:
        try:
            err = resp.json()
        except Exception:
            err = resp.text
        print(f"⚠️ ElevenLabs API error ({resp.status_code}): {err}")
        return

    data = resp.content
    if not data:
        print("⚠️ No audio data received from ElevenLabs")
        return

    print(f"✅ Received {len(data)} bytes of audio data")
    ctype = (resp.headers.get("content-type") or "").lower()

    try:
        if (len(data) >= 4 and data[:4] == b"RIFF") or "wav" in ctype:
            print("🎵 Detected WAV format, playing directly...")
            _play_wav_bytes_with_simpleaudio(data)
        elif ffmpeg_path:
            print("🎵 Converting audio (requires ffmpeg)...")
            _convert_bytes_to_wav_and_play(data, src_format_hint="mp3")
        else:
            # Try PCM as a last resort
            print("📡 Falling back to PCM request...")
            url = f"https://api.elevenlabs.io/v1/text-to-speech/{ELEVENLABS_VOICE_ID}?output_format=pcm_22050"
            headers["Accept"] = "audio/pcm"
            try:
                resp = requests.post(url, json=payload, headers=headers, timeout=timeout)
                if resp.status_code != 200:
                    try:
                        err = resp.json()
                    except Exception:
                        err = resp.text
                    print(f"⚠️ ElevenLabs PCM API error ({resp.status_code}): {err}")
                    return
                data = resp.content
                print(f"✅ Received {len(data)} bytes of PCM audio data")
                if _play_pcm_bytes_synchronous(data, sample_rate=22050):
                    return
                else:
                    raise Exception("PCM playback failed")
            except requests.RequestException as e:
                print(f"⚠️ ElevenLabs PCM request failed: {e}")
                raise Exception("No suitable playback method available (ffmpeg not found)")

        print("✅ TTS process completed")

    except Exception as e:
        print(f"⚠️ TTS playback failed: {e}")
        traceback.print_exc()
        print(f"🔊 [TEXT-ONLY FALLBACK]: {text}")
        print("🔄 Continuing without audio...")


# Test function for debugging
def test_speak():
    """Test function to verify TTS is working"""
    try:
        speak("Hello, this is a test of the updated text to speech system. It should play synchronously without terminating the program.")
        print("✅ TTS test completed successfully")
    except Exception as e:
        print(f"❌ TTS test failed: {e}")


if __name__ == "__main__":
    test_speak()