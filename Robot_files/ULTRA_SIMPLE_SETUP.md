# 🤖 Ultra-Simple Robot TTS Setup

Uses `os.system` with espeak - **NO pyttsx3 needed!**

## ✨ What You Get

### Robot Controls:
- WASD driving (keyboard + on-screen buttons)
- Joystick for smooth control
- Q/E for waist rotation
- 8/2 for head tilt
- 4/6 for head pan
- Space for emergency stop

### Text-to-Speech:
- **🎲 Random Catchphrase Button** - Picks 1 of 4 phrases
- **Custom Text Input** - Type anything, robot says it!

## 📦 Installation (Super Easy!)

```bash
# Install espeak (that's it!)
sudo apt-get update
sudo apt-get install espeak

# No pyttsx3 needed!
```

## 🚀 Quick Start

```bash
# Test TTS works
python3 test_simple_tts.py

# Start robot server
python3 flask_app.py

# Open browser to:
# http://localhost:5001
```

## 🎤 The 4 Catchphrases

1. "Greetings human! I am your robot assistant!"
2. "Affirmative. Mission accepted!"
3. "Warning! Obstacle detected ahead!"
4. "Systems operational. Ready for commands!"

## 💻 How It Works

### The TTS Code:
```python
import os

def speak(text):
    os.system(f'espeak "{text}"')
```

**That's it!** No complex libraries, no threading issues, just works!

## 🎮 Using the Web Interface

1. **Start Server:**
   ```bash
   python3 flask_app.py
   ```

2. **Open Browser:**
   ```
   http://localhost:5001
   ```

3. **Control Your Robot:**
   - Use WASD keys or click buttons to drive
   - Use joystick for smooth control
   - Scroll down to "🔊 Text-to-Speech" section

4. **Make it Talk:**
   - Click **"🎲 Random Catchphrase"** - Robot picks one randomly
   - Type in the text box and press Enter or click **"🔊 Speak"**

## 🔧 Troubleshooting

### No sound?
```bash
# Test espeak directly
espeak "Hello robot"

# If no sound, check volume
alsamixer

# Test speaker
speaker-test -t wav -c 2
```

### Bluetooth speaker?
```bash
# Connect speaker first
bluetoothctl
> connect AA:BB:CC:DD:EE:FF

# Test
espeak "Testing bluetooth"
```

### Port 5001 in use?
```bash
# Kill process
lsof -ti:5001 | xargs kill -9
```

## 📁 Files You Have

- **texttospeech.py** - Super simple TTS using `os.system`
- **flask_app.py** - Web server (already configured)
- **robot_controller.py** - Robot control (already configured)
- **templates/index.html** - Web interface (already has TTS)
- **test_simple_tts.py** - Quick test script

## ✅ Test Checklist

- [ ] espeak installed: `espeak "test"`
- [ ] Test script works: `python3 test_simple_tts.py`
- [ ] Flask starts: `python3 flask_app.py`
- [ ] Web page loads: `http://localhost:5001`
- [ ] Random catchphrase button works
- [ ] Custom text input works
- [ ] Robot drives with WASD
- [ ] Joystick works

## 🎉 That's It!

**No pyttsx3 problems!**
**No threading issues!**
**No complex dependencies!**

Just simple, reliable robot control with voice! 🤖🔊

---

## 💡 Why This Works Better

| Old Way (pyttsx3) | New Way (os.system + espeak) |
|-------------------|------------------------------|
| Complex threading | Simple single call |
| 200+ lines of code | ~40 lines |
| Cuts off speech | Always complete |
| Hard to debug | Easy to understand |
| Many dependencies | Just espeak |

---

## 🚀 Quick Commands

```bash
# Test TTS alone
python3 test_simple_tts.py

# Start robot
python3 flask_app.py

# Test espeak directly
espeak "Greetings human"

# Adjust speed
espeak -s 120 "Slow speech"
espeak -s 200 "Fast speech"

# Adjust volume/amplitude
espeak -a 50 "Quiet"
espeak -a 200 "Loud"
```

---

Enjoy your talking robot! 🎉
