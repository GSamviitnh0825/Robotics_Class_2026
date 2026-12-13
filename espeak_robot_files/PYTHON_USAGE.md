# 🐍 Using robot_controller.py with TTS

Complete examples of using the robot controller in your own Python code!

## 📦 Quick Import

```python
from robot_controller import RobotController
```

## 🚀 Basic Usage

### Initialize Robot:
```python
# Create robot instance
robot = RobotController()

# Robot is now ready to use!
```

### Make Robot Talk:
```python
# Simple speech
robot.speak("Hello!")

# Blocking speech (wait for it to finish)
robot.speak("Mission complete!", blocking=True)
```

## 🎤 TTS Examples

### Speak the 4 Catchphrases:
```python
from robot_controller import RobotController
import random

robot = RobotController()

catchphrases = [
    "Greetings human! I am your robot assistant!",
    "Affirmative. Mission accepted!",
    "Warning! Obstacle detected ahead!",
    "Systems operational. Ready for commands!"
]

# Speak random catchphrase
random_phrase = random.choice(catchphrases)
robot.speak(random_phrase)

robot.close()
```

### Speak User Input:
```python
from robot_controller import RobotController

robot = RobotController()

# Get text from user
text = input("What should the robot say? ")

# Make robot speak it
robot.speak(text, blocking=True)

robot.close()
```

### Speak While Moving:
```python
from robot_controller import RobotController
import time

robot = RobotController()

# Speak without blocking (non-blocking)
robot.speak("I am moving forward now!")

# Move while speaking
robot.forward()
time.sleep(3)
robot.stop_wheels()

robot.close()
```

## 🤖 Complete Example: Interactive Robot

```python
from robot_controller import RobotController
import time

def main():
    # Initialize
    robot = RobotController()
    robot.speak("Robot initialized. Ready for commands!")
    
    while True:
        print("\nRobot Commands:")
        print("1. Forward")
        print("2. Backward")
        print("3. Turn Left")
        print("4. Turn Right")
        print("5. Random Catchphrase")
        print("6. Custom Speech")
        print("7. Exit")
        
        choice = input("\nEnter choice (1-7): ")
        
        if choice == '1':
            robot.speak("Moving forward!")
            robot.forward()
            time.sleep(2)
            robot.stop_wheels()
            
        elif choice == '2':
            robot.speak("Moving backward!")
            robot.backward()
            time.sleep(2)
            robot.stop_wheels()
            
        elif choice == '3':
            robot.speak("Turning left!")
            robot.turn_left()
            time.sleep(2)
            robot.stop_wheels()
            
        elif choice == '4':
            robot.speak("Turning right!")
            robot.turn_right()
            time.sleep(2)
            robot.stop_wheels()
            
        elif choice == '5':
            import random
            phrases = [
                "Greetings human! I am your robot assistant!",
                "Affirmative. Mission accepted!",
                "Warning! Obstacle detected ahead!",
                "Systems operational. Ready for commands!"
            ]
            robot.speak(random.choice(phrases), blocking=True)
            
        elif choice == '6':
            text = input("What should I say? ")
            robot.speak(text, blocking=True)
            
        elif choice == '7':
            robot.speak("Goodbye!")
            robot.close()
            break
        
        else:
            print("Invalid choice!")

if __name__ == "__main__":
    main()
```

## 🎮 All Robot Functions

### Driving:
```python
robot.forward()          # Drive forward
robot.backward()         # Drive backward
robot.turn_left()        # Turn left
robot.turn_right()       # Turn right
robot.stop_wheels()      # Stop wheels
robot.drive(8000, 4000)  # Direct wheel control
```

### Head Control:
```python
robot.head_tilt(8000)    # Look up
robot.head_tilt(4000)    # Look down
robot.head_tilt(6000)    # Center tilt

robot.head_pan(8000)     # Look right
robot.head_pan(4000)     # Look left
robot.head_pan(6000)     # Center pan

robot.head_center()      # Center both
```

### Waist Control:
```python
robot.waist_rotate(8000) # Rotate right
robot.waist_rotate(4000) # Rotate left
robot.waist_rotate(6000) # Center
robot.waist_center()     # Center waist
```

### Text-to-Speech:
```python
robot.speak("Hello!")              # Non-blocking
robot.speak("Hello!", blocking=True)  # Blocking
robot.stop_speaking()              # Stop current speech
robot.set_voice_rate(150)          # Set speed
```

### Utility:
```python
robot.stop_all()         # Emergency stop everything
robot.close()            # Cleanup and close
```

## 📝 Context Manager (Recommended)

```python
from robot_controller import RobotController
import time

# Use 'with' for automatic cleanup
with RobotController() as robot:
    robot.speak("Hello from context manager!")
    robot.forward()
    time.sleep(2)
    robot.stop_wheels()
    
# Robot automatically cleaned up here!
```

## 🔧 Advanced: Custom Speed

```python
from robot_controller import RobotController

robot = RobotController()

# Adjust speech rate
robot.set_voice_rate(120)  # Slower (80-450)
robot.speak("This is slower speech")

robot.set_voice_rate(200)  # Faster
robot.speak("This is faster speech")

robot.close()
```

## 🎯 Real-World Example: Patrol Bot

```python
from robot_controller import RobotController
import time

def patrol():
    """Robot patrols and announces actions."""
    
    with RobotController() as robot:
        robot.speak("Beginning patrol sequence!")
        
        # Forward
        robot.speak("Moving forward")
        robot.forward()
        time.sleep(3)
        robot.stop_wheels()
        time.sleep(1)
        
        # Scan area
        robot.speak("Scanning area")
        robot.head_pan(8000)
        time.sleep(1)
        robot.head_pan(4000)
        time.sleep(1)
        robot.head_center()
        
        # Turn
        robot.speak("Turning around")
        robot.turn_right()
        time.sleep(2)
        robot.stop_wheels()
        
        # Return
        robot.speak("Returning to base")
        robot.forward()
        time.sleep(3)
        robot.stop_wheels()
        
        robot.speak("Patrol complete!")

if __name__ == "__main__":
    patrol()
```

## ✅ Testing Your Code

### Test TTS Only:
```bash
python3 test_simple_tts.py
```

### Test Robot + TTS:
```bash
python3 test_robot_with_tts.py
```

### Test Your Own Code:
```bash
python3 your_script.py
```

## 🐛 Troubleshooting

### "TTS not available"
```bash
sudo apt-get install espeak
```

### "Cannot connect to /dev/ttyACM0"
```bash
sudo usermod -a -G dialout $USER
# Log out and back in
```

### Import Error
```bash
# Make sure files are in same directory:
ls -l
# Should see:
# - robot_controller.py
# - texttospeech.py
# - maestro.py
# - your_script.py
```

## 🎉 That's It!

You now have complete control over your talking robot in Python!

Combine movement and speech for awesome robot behaviors! 🤖🔊
