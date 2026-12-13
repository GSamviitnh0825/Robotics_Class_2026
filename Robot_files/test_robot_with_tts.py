#!/usr/bin/env python3
"""
Test robot_controller.py with TTS
"""

from robot_controller import RobotController
import time

print("=" * 60)
print("Testing Robot Controller with TTS")
print("=" * 60)

# Initialize robot (will try to connect to Maestro)
print("\nInitializing robot controller...")
try:
    robot = RobotController()
    print("✓ Robot controller initialized")
except Exception as e:
    print(f"✗ Could not initialize robot: {e}")
    print("\nNote: Maestro servo controller must be connected.")
    print("If you just want to test TTS, use: python3 test_simple_tts.py")
    exit(1)

# Test TTS with catchphrases
print("\nTesting TTS with 4 catchphrases:")
print("-" * 60)

catchphrases = [
    "Greetings human! I am your robot assistant!",
    "Affirmative. Mission accepted!",
    "Warning! Obstacle detected ahead!",
    "Systems operational. Ready for commands!"
]

for i, phrase in enumerate(catchphrases, 1):
    print(f"\n{i}. Speaking: {phrase}")
    success = robot.speak(phrase, blocking=True)
    if success:
        print("   ✓ Spoke successfully")
    else:
        print("   ✗ TTS failed")
    time.sleep(0.5)

# Test custom text
print("\n" + "-" * 60)
print("\nTesting custom text:")
custom_text = "This is a custom message from your robot!"
print(f"Speaking: {custom_text}")
robot.speak(custom_text, blocking=True)

# Test robot movements (optional - comment out if you don't want movement)
print("\n" + "-" * 60)
print("\nTesting robot movements with speech:")

print("\n1. Speaking and moving forward...")
robot.speak("I am moving forward now!", blocking=False)
robot.forward()
time.sleep(2)
robot.stop_wheels()

print("\n2. Speaking and moving backward...")
robot.speak("Now reversing!", blocking=False)
robot.backward()
time.sleep(2)
robot.stop_wheels()

print("\n3. Speaking and turning...")
robot.speak("Turning left!", blocking=False)
robot.turn_left()
time.sleep(2)
robot.stop_wheels()

print("\n4. Testing head movement with speech...")
robot.speak("Looking up!", blocking=False)
robot.head_tilt(8000)
time.sleep(1)
robot.speak("Looking down!", blocking=False)
robot.head_tilt(4000)
time.sleep(1)
robot.head_center()

print("\n5. Testing waist with speech...")
robot.speak("Rotating waist!", blocking=False)
robot.waist_rotate(8000)
time.sleep(1)
robot.waist_center()

# Cleanup
print("\n" + "-" * 60)
print("\nStopping all servos...")
robot.stop_all()

print("\nCleaning up...")
robot.close()

print("\n" + "=" * 60)
print("Test Complete! ✓")
print("=" * 60)
