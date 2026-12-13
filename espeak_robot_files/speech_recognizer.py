"""
SpeechRecognizer: Listens for a single spoken command and returns it as text.
Uses Google Speech Recognition via the SpeechRecognition library.

Install dependencies:
    pip3 install SpeechRecognition --break-system-packages
    pip3 install pyaudio --break-system-packages
    sudo apt-get install portaudio19-dev python3-pyaudio flac

Usage:
    recognizer = SpeechRecognizer()
    result = recognizer.listen()   # blocks until speech is heard
    # result is 'bathroom', 'lab', or None if not understood
"""

import speech_recognition as sr
import logging

import os
import ctypes

# Suppress ALSA error spam
ERROR_HANDLER_FUNC = ctypes.CFUNCTYPE(None, ctypes.c_char_p, ctypes.c_int,
                                       ctypes.c_char_p, ctypes.c_int, ctypes.c_char_p)
def _py_error_handler(filename, line, function, err, fmt):
    pass
c_error_handler = ERROR_HANDLER_FUNC(_py_error_handler)
try:
    asound = ctypes.cdll.LoadLibrary('libasound.so.2')
    asound.snd_lib_error_set_handler(c_error_handler)
except:
    pass

logger = logging.getLogger(__name__)

# Keywords to match against — order matters, first match wins
KEYWORD_MAP = {
    'bathroom': 'bathroom',
    'restroom': 'bathroom',
    'lab':      'lab',
    'robot':    'lab',
}


class SpeechRecognizer:
    """
    Wraps Google Speech Recognition for single-command listening.
    Designed for Pi 4 with Bluetooth microphone.
    """

    def __init__(self, device_name=None, device_index = None, timeout=10, phrase_limit=5):
        """
        Args:
            device_index: Microphone device index. None = system default.
                          Run list_microphones() to find your Bluetooth mic index.
            timeout:      Seconds to wait for speech to start before giving up.
            phrase_limit: Max seconds of speech to capture per listen attempt.
        """
        self.recognizer   = sr.Recognizer()
        self.device_index = device_index
        self.timeout      = timeout
        self.phrase_limit = phrase_limit

        # Tune for typical indoor environment
        self.recognizer.energy_threshold        = 300
        self.recognizer.dynamic_energy_threshold = True
        self.recognizer.pause_threshold          = 0.8
        
        if device_name:
            found = self._find_device(device_name)
            if found is not None:
                self.device_index = found
                print(f"[STT] Found '{device_name}' at device index {self.device_index}")
            else:
                print(f"[STT] WARNING: '{device_name}' not found — falling back to default mic")
                print("[STT] Available devices:")
                for i, name in enumerate(sr.Microphone.list_microphone_names()):
                    print(f"  [{i}] {name}")
                    
    def _find_device(self, name_fragment: str) -> int | None:
        for i, name in enumerate(sr.Microphone.list_microphone_names()):
            if name_fragment.lower() in name.lower():
                return i
        return None
    

    def calibrate(self, duration=2):
        """
        Calibrate microphone for ambient noise.
        Call once at startup before listening.
        """
        print("[STT] Calibrating microphone for ambient noise...")
        with sr.Microphone(device_index=self.device_index) as source:
            self.recognizer.adjust_for_ambient_noise(source, duration=duration)
        print(f"[STT] Calibrated — energy threshold: {self.recognizer.energy_threshold:.0f}")

    def listen(self) -> str | None:
        """
        Listen for one spoken command and return the matched keyword.

        Returns:
            'bathroom' — user said bathroom or restroom
            'lab'      — user said lab or robot
            None       — could not understand or no speech detected
        """
        print("[STT] Listening...")
        try:
            with sr.Microphone(device_index=self.device_index) as source:
                audio = self.recognizer.listen(
                    source,
                    timeout=self.timeout,
                    phrase_time_limit=self.phrase_limit
                )

            print("[STT] Processing speech...")
            text = self.recognizer.recognize_google(audio).lower()
            print(f"[STT] Heard: '{text}'")

            # Match against keywords
            for keyword, command in KEYWORD_MAP.items():
                if keyword in text:
                    print(f"[STT] Matched command: '{command}'")
                    return command

            print(f"[STT] No keyword matched in: '{text}'")
            return None

        except sr.WaitTimeoutError:
            print("[STT] No speech detected within timeout")
            return None
        except sr.UnknownValueError:
            print("[STT] Could not understand speech")
            return None
        except sr.RequestError as e:
            logger.error(f"[STT] Google API error: {e}")
            print("[STT] API error — check internet connection")
            return None

    def listen_with_retry(self, max_attempts=3, robot_tts=None) -> str | None:
        """
        Keep listening until a valid command is heard or max_attempts reached.

        Args:
            max_attempts: How many times to retry before giving up.
            robot_tts:    RobotController instance — if provided, robot will
                          prompt the user again on failed attempts.

        Returns:
            'bathroom', 'lab', or None if all attempts failed.
        """
        for attempt in range(1, max_attempts + 1):
            print(f"[STT] Attempt {attempt}/{max_attempts}")
            result = self.listen()
            if result:
                return result

            if attempt < max_attempts:
                if robot_tts:
                    robot_tts.speak(
                        "Sorry, I didn't catch that. Please say bathroom or robot lab.",
                        blocking=True
                    )
                else:
                    print("[STT] Retrying...")

        print("[STT] Max attempts reached — giving up")
        return None


# ---------------------------------------------------------------------------
# Utility: find your Bluetooth mic device index
# ---------------------------------------------------------------------------

def list_microphones():
    """Print all available microphone devices with their index numbers."""
    print("Available microphone devices:")
    for i, name in enumerate(sr.Microphone.list_microphone_names()):
        print(f"  [{i}] {name}")


# ---------------------------------------------------------------------------
# Standalone test
# ---------------------------------------------------------------------------

if __name__ == '__main__':
    import sys
    logging.basicConfig(level=logging.INFO)

    if '--list' in sys.argv:
        list_microphones()
        sys.exit(0)

    # Optionally pass device index as argument: python3 speech_recognizer.py 2
    #device_index = int(sys.argv[1]) if len(sys.argv) > 1 else None

    print("Speech Recognition Test")
    print("Say 'bathroom' or 'robot lab'")
    print("Ctrl+C to quit\n")

    rec = SpeechRecognizer(device_name='BTS0011')
    rec.calibrate()

    while True:
        result = rec.listen_with_retry(max_attempts=3)
        if result:
            print(f"\n>>> Command: {result}\n")
        else:
            print("\n>>> No command understood\n")
