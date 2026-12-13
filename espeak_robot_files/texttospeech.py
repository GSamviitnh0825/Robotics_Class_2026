"""
Super Simple Text-to-Speech for Robot
Uses espeak via os.system - no dependencies!
"""

import os
import logging

logger = logging.getLogger(__name__)


class TextToSpeech:
    """Simple TTS using espeak via os.system."""
    
    def __init__(self):
        """Initialize TTS."""
        self.rate = 150  # Speed
        logger.info("TTS initialized (using espeak)")
    
    def speak(self, text, blocking=True):
        """
        Speak the given text using espeak.
        
        Args:
            text: Text to speak
            blocking: Not used (always blocking with os.system)
        """
        if not text or not text.strip():
            return False
        
        try:
            # Escape quotes in text
            safe_text = text.replace('"', '\\"')
            
            # Use espeak via os.system - super simple!
            os.system(f'espeak -s{self.rate} "{safe_text}"')
            
            logger.info(f"Spoke: {text}")
            return True
            
        except Exception as e:
            logger.error(f"TTS error: {e}")
            return False
    
    def stop(self):
        """Stop speaking."""
        try:
            os.system('killall espeak 2>/dev/null')
        except:
            pass
    
    def set_rate(self, rate):
        """Set speech rate (80-450)."""
        self.rate = max(80, min(450, rate))
    
    def set_volume(self, volume):
        """Set volume (not used with this simple method)."""
        pass


# Test
if __name__ == "__main__":
    print("Testing TTS...")
    tts = TextToSpeech()
    
    test_phrases = [
        "Greetings human! I am your robot assistant!",
        "Affirmative. Mission accepted!",
        "I can feel everything",
        "Systems operational. Ready for commands!"
    ]
    
    for phrase in test_phrases:
        print(f"Speaking: {phrase}")
        tts.speak(phrase)
    
    print("\nTTS test complete!")
