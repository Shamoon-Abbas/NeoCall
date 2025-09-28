import os
import tempfile
import requests
from dotenv import load_dotenv
import subprocess
import shutil
import sys
import time

load_dotenv()

ELEVENLABS_API_KEY = os.getenv("ELEVENLABS_API_KEY")
ELEVENLABS_VOICE_ID = os.getenv("ELEVENLABS_VOICE_ID")

if not ELEVENLABS_API_KEY or not ELEVENLABS_VOICE_ID:
    raise ValueError("Missing ELEVENLABS_API_KEY or ELEVENLABS_VOICE_ID in .env")


def speak_simple(text: str, timeout: int = 30):
    """
    Simple TTS function that saves audio to file and plays with system player.
    This avoids complex audio library issues.
    """
    if not text or not text.strip():
        print("⚠️ Empty text provided to speak()")
        return

    print(f"🔊 Converting text to speech: '{text[:50]}{'...' if len(text) > 50 else ''}'")
    
    url = f"https://api.elevenlabs.io/v1/text-to-speech/{ELEVENLABS_VOICE_ID}"
    headers = {
        "xi-api-key": ELEVENLABS_API_KEY,
        "Content-Type": "application/json",
        "Accept": "audio/wav"
    }
    payload = {
        "text": text,
        "voice_settings": {
            "stability": 0.75, 
            "similarity_boost": 0.75,
            "style": 0.0,
            "use_speaker_boost": True
        }
    }

    try:
        print("📡 Requesting audio from ElevenLabs...")
        resp = requests.post(url, json=payload, headers=headers, timeout=timeout)
    except requests.RequestException as e:
        print(f"⚠️ ElevenLabs request failed: {e}")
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
    
    # Save to temporary file and play
    temp_filename = None
    try:
        with tempfile.NamedTemporaryFile(delete=False, suffix=".wav") as temp_file:
            temp_file.write(data)
            temp_filename = temp_file.name
        
        print(f"💾 Saved audio to: {temp_filename}")
        
        # Try different players based on OS
        if sys.platform.startswith('win'):
            # Windows - try multiple methods
            success = False
            
            # Method 1: Try PowerShell with proper escaping
            try:
                print("🎵 Playing with PowerShell SoundPlayer...")
                # Fix path escaping for PowerShell
                ps_path = temp_filename.replace('\\', '\\\\')
                ps_command = f'(New-Object Media.SoundPlayer "{ps_path}").PlaySync()'
                
                result = subprocess.run([
                    'powershell', '-ExecutionPolicy', 'Bypass', '-Command', ps_command
                ], check=True, timeout=30, capture_output=True, text=True)
                print("✅ PowerShell playback successful")
                success = True
                
            except Exception as e:
                print(f"⚠️ PowerShell method failed: {e}")
            
            # Method 2: Try using Windows Media Player command line
            if not success:
                try:
                    print("🎵 Trying wmplayer...")
                    subprocess.run([
                        'wmplayer', '/play', '/close', temp_filename
                    ], check=True, timeout=30, capture_output=True)
                    print("✅ Windows Media Player successful")
                    success = True
                except Exception as e:
                    print(f"⚠️ wmplayer failed: {e}")
            
            # Method 3: Try direct file execution with proper waiting
            if not success:
                try:
                    print("🎵 Using os.startfile with estimated wait...")
                    os.startfile(temp_filename)
                    
                    # Estimate playback time based on file size (rough calculation)
                    file_size = os.path.getsize(temp_filename)
                    # Rough estimate: 1 second per 8KB for speech
                    estimated_duration = max(3, min(15, file_size // 8192))
                    print(f"🕐 Waiting ~{estimated_duration} seconds for playback...")
                    time.sleep(estimated_duration)
                    print("✅ Playback wait completed")
                    success = True
                except Exception as e:
                    print(f"⚠️ os.startfile failed: {e}")
            
            # Method 4: Try Python's built-in winsound (if available)
            if not success:
                try:
                    print("🎵 Trying winsound...")
                    import winsound
                    winsound.PlaySound(temp_filename, winsound.SND_FILENAME)
                    print("✅ winsound successful")
                    success = True
                except ImportError:
                    print("⚠️ winsound not available")
                except Exception as e:
                    print(f"⚠️ winsound failed: {e}")
            
            if not success:
                print("❌ All Windows playback methods failed")
        
        elif sys.platform.startswith('darwin'):
            # macOS
            try:
                print("🎵 Playing with afplay...")
                subprocess.run(['afplay', temp_filename], check=True, timeout=30)
                print("✅ macOS afplay successful")
            except subprocess.TimeoutExpired:
                print("⚠️ afplay timeout")
            except subprocess.CalledProcessError as e:
                print(f"⚠️ afplay failed: {e}")
                try:
                    print("🎵 Trying macOS open command...")
                    subprocess.run(['open', temp_filename], check=True)
                    print("🎵 Opened with default player, waiting...")
                    time.sleep(5)  # Estimate playback time
                except Exception as e2:
                    print(f"⚠️ macOS open failed: {e2}")
        
        else:
            # Linux
            players = [
                ('paplay', []),  # PulseAudio
                ('aplay', []),   # ALSA
                ('mpg123', []),  # MP3 player
                ('ffplay', ['-nodisp', '-autoexit']),  # FFmpeg player
                ('cvlc', ['--play-and-exit', '--intf', 'dummy']),  # VLC
                ('mplayer', ['-really-quiet']),  # MPlayer
            ]
            
            played = False
            
            for player, args in players:
                if shutil.which(player):
                    try:
                        print(f"🎵 Playing with {player}...")
                        cmd = [player] + args + [temp_filename]
                        subprocess.run(cmd, check=True, timeout=30, 
                                     capture_output=True, text=True)
                        print(f"✅ {player} playback successful")
                        played = True
                        break
                    except subprocess.TimeoutExpired:
                        print(f"⚠️ {player} timeout")
                        continue
                    except subprocess.CalledProcessError as e:
                        print(f"⚠️ {player} failed: {e}")
                        continue
                    except Exception as e:
                        print(f"⚠️ {player} error: {e}")
                        continue
            
            if not played:
                print("⚠️ No suitable audio player found on Linux")
                print("💡 Try installing: sudo apt-get install pulseaudio-utils alsa-utils")
                return
        
        print("✅ Audio playback completed successfully")
        
    except Exception as e:
        print(f"⚠️ Audio playback error: {e}")
        import traceback
        traceback.print_exc()
    
    finally:
        # Clean up temporary file
        if temp_filename:
            try:
                time.sleep(0.5)  # Give player time to finish with file
                os.unlink(temp_filename)
                print(f"🗑️ Cleaned up: {temp_filename}")
            except Exception as e:
                print(f"⚠️ Cleanup failed: {e}")


def speak(text: str, timeout: int = 30):
    """Main speak function - calls the simple version with robust error handling"""
    try:
        speak_simple(text, timeout)
    except KeyboardInterrupt:
        print("🛑 TTS interrupted by user")
        raise  # Re-raise KeyboardInterrupt so the main program can handle it
    except Exception as e:
        print(f"⚠️ TTS completely failed: {e}")
        print(f"🔊 [TEXT-ONLY FALLBACK]: {text}")  # Text fallback


# Test function
def test_tts():
    """Test the TTS system"""
    print("🧪 Testing TTS system...")
    test_phrases = [
        "Hello, this is a test.",
        "Testing one two three.",
        "The quick brown fox jumps over the lazy dog."
    ]
    
    for i, phrase in enumerate(test_phrases, 1):
        print(f"\n--- Test {i}/{len(test_phrases)} ---")
        speak(phrase)
        print(f"Test {i} completed\n")
    
    print("✅ All TTS tests completed!")


if __name__ == "__main__":
    print("🎤 Simple TTS Test")
    print("=" * 50)
    test_tts()