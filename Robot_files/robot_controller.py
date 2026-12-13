"""
Robot Control Layer for Maestro Servo Controller
Provides safe, reusable functions for robot control
Independent of Flask - can be tested directly
"""

import maestro
import time
from typing import Tuple, Optional

# Import simple TTS
try:
    from texttospeech import TextToSpeech
    TTS_AVAILABLE = True
except ImportError:
    TTS_AVAILABLE = False
    print("Warning: TTS module not available. Install espeak: sudo apt-get install espeak")


class RobotController:
    """
    Control layer for robot with wheels, head, and waist servos.
    Enforces safe limits and provides clear API.
    """
    
    # Servo channel assignments
    L_WHEEL = 0
    R_WHEEL = 1
    WAIST = 2      # Waist rotation
    HEAD_TILT = 3  # Head tilt (up/down)
    HEAD_PAN = 4   # Head pan (left/right)
    
    # Standard positions (in quarter-microseconds)
    STOP = 6000
    NEUTRAL = 6000
    
    # Safe limits for each servo (min, max in quarter-microseconds)
    LIMITS = {
        L_WHEEL: (4000, 8000),     # Continuous rotation servo
        R_WHEEL: (4000, 8000),     # Continuous rotation servo
        WAIST: (2000, 10000),       # Waist rotation limits
        HEAD_TILT: (4000, 8000),   # Head tilt limits
        HEAD_PAN: (4000, 8000),    # Head pan limits
    }
    
    def __init__(self, tty_port='/dev/ttyACM0', device=0x0c):
        """
        Initialize robot controller.
        
        Args:
            tty_port: Serial port for Maestro (default: /dev/ttyACM0)
            device: Maestro device number (default: 0x0c)
        """
        self.servo = maestro.Controller(ttyStr=tty_port, device=device)
        
        # Set safe speeds for wheel servos
        self.servo.setSpeed(self.L_WHEEL, 100)
        self.servo.setSpeed(self.R_WHEEL, 100)
        
        # Initialize TTS if available
        if TTS_AVAILABLE:
            self.tts = TextToSpeech()
        else:
            self.tts = None
        
        # Initialize all servos to neutral/stop position
        self.stop_all()
        
    def _enforce_limits(self, channel: int, target: int) -> int:
        """
        Enforce safe limits on servo positions.
        
        Args:
            channel: Servo channel number
            target: Desired target position
            
        Returns:
            Constrained target position within safe limits
        """
        if channel not in self.LIMITS:
            return target
            
        min_val, max_val = self.LIMITS[channel]
        return max(min_val, min(max_val, target))
    
    def _set_servo(self, channel: int, target: int):
        """
        Set servo position with limit enforcement.
        
        Args:
            channel: Servo channel number
            target: Target position in quarter-microseconds
        """
        safe_target = self._enforce_limits(channel, target)
        self.servo.setTarget(channel, safe_target)
    
    # ==================== DRIVING FUNCTIONS ====================
    
    def drive(self, left_speed: int, right_speed: int):
        """
        Set wheel speeds directly.
        
        Args:
            left_speed: Left wheel speed (4000=backward, 6000=stop, 8000=forward)
            right_speed: Right wheel speed (4000=forward, 6000=stop, 8000=backward)
                        Note: Right wheel is reversed mechanically
        """
        self._set_servo(self.L_WHEEL, left_speed)
        self._set_servo(self.R_WHEEL, right_speed)
    
    def forward(self, speed: int = 8000):
        """
        Drive forward.
        
        Args:
            speed: Speed value (6000-8000, where 6000=stop, 8000=full forward)
        """
        speed = self._enforce_limits(self.L_WHEEL, speed)
        # Left wheel forward, right wheel backward (due to mechanical reverse)
        self.drive(speed, 12000 - speed)  # 12000 - 8000 = 4000
    
    def backward(self, speed: int = 4000):
        
        """
        Drive backward.
        
        Args:
            speed: Speed value (4000-6000, where 6000=stop, 4000=full backward)
        """
        speed = self._enforce_limits(self.L_WHEEL, speed)
        # Left wheel backward, right wheel forward
        self.drive(speed, 10000 - speed)  # 10000 - 4000 = 6000
    
    def turn_left(self, speed: int = 8000):
        """
        Turn left (both wheels forward).
        
        Args:
            speed: Turn speed (6000-8000)
        """
        speed = self._enforce_limits(self.L_WHEEL, speed)
        self.drive(speed, speed)
    
    def turn_right(self, speed: int = 4000):
        """
        Turn right (both wheels backward).
        
        Args:
            speed: Turn speed (4000-6000)
        """
        speed = self._enforce_limits(self.L_WHEEL, speed)
        self.drive(speed, speed)
    
    def stop_wheels(self):
        """Stop both wheels."""
        self.drive(self.STOP, self.STOP)
    
    # ==================== HEAD CONTROL FUNCTIONS ====================
    
    def head_tilt(self, position: int):
        """
        Set head tilt position.
        
        Args:
            position: Tilt position (4000=down, 6000=center, 8000=up)
        """
        self._set_servo(self.HEAD_TILT, position)
    
    def head_pan(self, position: int):
        """
        Set head pan position.
        
        Args:
            position: Pan position (4000=left, 6000=center, 8000=right)
        """
        self._set_servo(self.HEAD_PAN, position)
    
    def head_center(self):
        """Center both head tilt and pan."""
        self.head_tilt(self.NEUTRAL)
        self.head_pan(self.NEUTRAL)
    
    # ==================== WAIST CONTROL FUNCTIONS ====================
    
    def waist_rotate(self, position: int):
        """
        Set waist rotation position.
        
        Args:
            position: Rotation position (4000=left, 6000=center, 8000=right)
        """
        self._set_servo(self.WAIST, position)
    
    def waist_center(self):
        """Center waist rotation."""
        self.waist_rotate(self.NEUTRAL)
    
    # ==================== UTILITY FUNCTIONS ====================
    
    def stop_all(self):
        """
        EMERGENCY STOP - Set all servos to neutral/stop position.
        This is the safe state for the robot.
        """
        self.stop_wheels()
        self.head_center()
        self.waist_center()
    
    def set_all_servos_neutral(self):
        """
        Initialize all 17 servos to safe neutral positions.
        Matches your initialization code from Project1Controller.
        """
        for i in range(0, 17):
            if i <= 4:
                self.servo.setTarget(i, 6000)
            elif (5 < i <= 10 or i > 11):
                self.servo.setTarget(i, 6000)
            elif i == 11:
                self.servo.setTarget(i, 8000)
            else:
                self.servo.setTarget(i, 4000)
    
    def close(self):
        """
        Cleanup: Stop all servos and close serial connection.
        """
        self.stop_all()
        if self.tts:
            self.tts.stop()
        self.servo.close()
    
    # ==================== TEXT-TO-SPEECH FUNCTIONS ====================
    
    def speak(self, text: str, blocking: bool = False) -> bool:
        """
        Make the robot speak text.
        
        Args:
            text: Text to speak
            blocking: If True, wait for speech to complete
            
        Returns:
            True if successful, False otherwise
        """
        if not self.tts:
            print("TTS not available - install espeak: sudo apt-get install espeak")
            return False
        
        return self.tts.speak(text, blocking=blocking)
    
    def stop_speaking(self):
        """Stop current speech output."""
        if self.tts:
            self.tts.stop()
    
    def set_voice_rate(self, rate: int):
        """
        Set speech rate.
        
        Args:
            rate: Words per minute (typical range: 100-300)
        """
        if self.tts:
            self.tts.set_rate(rate)
    
    def set_voice_volume(self, volume: float):
        """
        Set speech volume.
        
        Args:
            volume: Volume level (0.0 to 1.0)
        """
        if self.tts:
            self.tts.set_volume(volume)
    
    def __enter__(self):
        """Context manager entry."""
        return self
    
    def __exit__(self, exc_type, exc_val, exc_tb):
        """Context manager exit - ensures cleanup."""
        self.close()


# ==================== TESTING FUNCTIONS ====================

def test_basic_movements():
    """
    Test basic robot movements.
    Run this directly to test without Flask.
    """
    print("Initializing robot controller...")
    
    with RobotController() as robot:
        print("Testing forward...")
        robot.forward()
        time.sleep(2)
        
        print("Testing backward...")
        robot.backward()
        time.sleep(2)
        
        print("Testing left turn...")
        robot.turn_left()
        time.sleep(2)
        
        print("Testing right turn...")
        robot.turn_right()
        time.sleep(2)
        
        print("Stopping wheels...")
        robot.stop_wheels()
        time.sleep(1)
        
        print("Testing head movements...")
        robot.head_tilt(8000)
        time.sleep(1)
        robot.head_tilt(4000)
        time.sleep(1)
        robot.head_center()
        time.sleep(1)
        
        robot.head_pan(8000)
        time.sleep(1)
        robot.head_pan(4000)
        time.sleep(1)
        robot.head_center()
        time.sleep(1)
        
        print("Testing waist rotation...")
        robot.waist_rotate(8000)
        time.sleep(1)
        robot.waist_rotate(4000)
        time.sleep(1)
        robot.waist_center()
        
        print("Test complete - stopping all servos")


if __name__ == "__main__":
    test_basic_movements()
