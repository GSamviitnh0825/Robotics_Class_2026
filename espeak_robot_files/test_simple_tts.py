#!/usr/bin/env python3
"""
Quick test of TTS with os.system espeak
"""

import os

def speak(text):
    """Speak using espeak via os.system."""
    safe_text = text.replace('"', '\\"')
    os.system(f'espeak "{safe_text}"')

# Test the 4 catchphrases
print("Testing TTS with 4 catchphrases...\n")

catchphrases = [
    "Greetings human! I am your robot assistant!",
    "Affirmative. Mission accepted!",
    "Warning! Obstacle detected ahead!",
    "Systems operational. Ready for commands!"
]

for i, phrase in enumerate(catchphrases, 1):
    print(f"{i}. Speaking: {phrase}")
    speak(phrase)
    print()

print("Testing custom text...")
speak("This is a custom message from your robot!")

print("\nTTS test complete! ✓")
