"""Voice command mode - main entry point for voice control."""
import sys
import os
import signal
import time
import threading
import pyaudio
import wave
import logging
from dotenv import load_dotenv

# Add parent directory to path for imports
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from google import genai
from commands.config import CommandConfig
from commands.executor import get_executor
from commands.actions.audio import AudioController

load_dotenv()

# Configure logger
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Audio recording parameters (optimized for low latency)
FORMAT = pyaudio.paInt16
CHANNELS = 1
RATE = 8000
AUDIO_FILE = "/tmp/stt_command.wav"

# Global variables
recording = False
record_thread = None


def signal_handler(signum, frame):
    """Handle shutdown signals gracefully"""
    global recording
    recording = False
    print("\n⏹️  Processing...")


def record_audio():
    """Record audio until stopped."""
    global recording

    audio = pyaudio.PyAudio()

    try:
        stream = audio.open(
            format=FORMAT,
            channels=CHANNELS,
            rate=RATE,
            input=True,
            frames_per_buffer=1024
        )

        frames = []

        while recording:
            data = stream.read(1024)
            frames.append(data)

        # Save recorded audio to file
        with wave.open(AUDIO_FILE, 'wb') as wf:
            wf.setnchannels(CHANNELS)
            wf.setsampwidth(audio.get_sample_size(FORMAT))
            wf.setframerate(RATE)
            wf.writeframes(b''.join(frames))

    except Exception as e:
        logger.error(f"Error during recording: {e}")
    finally:
        if 'stream' in locals():
            stream.stop_stream()
            stream.close()
        audio.terminate()


def transcribe_and_execute():
    """Transcribe audio and execute matched command."""
    if not os.path.exists(AUDIO_FILE):
        return

    # Get API key
    api_key = os.getenv("GOOGLE_API_KEY")
    if not api_key:
        print("❌ Error: GOOGLE_API_KEY not set in .env")
        return

    try:
        print("📤 Transcribing...")
        client = genai.Client(api_key=api_key)

        myfile = client.files.upload(file=AUDIO_FILE)

        # Use flash-lite for fastest response
        response = client.models.generate_content(
            model="gemini-2.5-flash-lite",
            contents=["Extract the voice command from this transcript. Return ONLY the command text verbatim, without any explanation. Do not add punctuation or change words. For example, if user says 'connect bluetooth', return 'connect bluetooth'. If user says 'open youtube', return 'open youtube'.", myfile]
        )

        if not response.text:
            print("❌ No transcription received")
            return

        transcript = response.text.strip()
        print(f"🎤 Heard: \"{transcript}\"")

        # Execute command
        executor = get_executor()
        result = executor.parse_and_execute(transcript)

        if result:
            print("✅ Command executed successfully")
        elif result is None:
            print("❓ No matching command found")
            print("💡 Say 'list commands' to see available commands")
        else:
            print("❌ Command execution failed")

    except Exception as e:
        print(f"❌ Error: {e}")
        logger.error(f"Error in transcription/execution: {e}")
    finally:
        # Clean up audio file
        try:
            if os.path.exists(AUDIO_FILE):
                os.remove(AUDIO_FILE)
        except:
            pass


def main():
    global recording, record_thread

    print("\n🎤 Voice Command Mode")
    print("=" * 40)
    print("Speak a command, then press Ctrl+C")
    print("💡 Say 'list commands' to see all options")
    print("=" * 40)
    print()

    # Set up signal handlers
    signal.signal(signal.SIGINT, signal_handler)
    signal.signal(signal.SIGTERM, signal_handler)

    # Check API key
    if not os.getenv("GOOGLE_API_KEY"):
        print("❌ Error: GOOGLE_API_KEY not set")
        print("Get your key from: https://aistudio.google.com/app/apikey")
        sys.exit(1)

    # Main loop
    while True:
        # Clean up any existing audio file
        try:
            if os.path.exists(AUDIO_FILE):
                os.remove(AUDIO_FILE)
        except:
            pass

        # Start recording
        recording = True
        record_thread = threading.Thread(target=record_audio)
        record_thread.start()
        print("🎙️  Recording... (Press Ctrl+C to stop)")

        # Wait for user to stop recording
        record_thread.join()

        # Small delay for user to see feedback
        time.sleep(0.3)

        # Transcribe and execute
        transcribe_and_execute()

        print()
        print("-" * 40)
        print("Ready for next command...")
        print("-" * 40)
        print()

        time.sleep(1)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\n👋 Exiting voice command mode")
        sys.exit(0)
