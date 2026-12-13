"""
greeter_fsm.py — Autonomous Greeter FSM
Integrates with flask_app.py via /api/greeter endpoint.

States:
    WAITING          — idle, watching for human in front zone
    GREETING         — human detected, robot says hello
    LISTENING        — waiting for speech command (bathroom/lab)
    TURNING_AROUND   — executing 180 turn (two 90° timed turns)
    MOVING_TO_T      — wall following left wall to T-intersection
    TURNING_TO_DEST  — turning right (bathroom) or left (lab)
    FINAL_MOVEMENT   — driving straight for 5 seconds
    STOPPED          — arrived, announce destination

Transitions:
    WAITING        → GREETING        : front zone reading < HUMAN_DETECT_MM
    GREETING       → LISTENING       : after speaking greeting
    LISTENING      → TURNING_AROUND  : valid command received
    LISTENING      → LISTENING       : retry if no command
    TURNING_AROUND → MOVING_TO_T     : turn timer complete
    MOVING_TO_T    → TURNING_TO_DEST : T-intersection detected
    TURNING_TO_DEST→ FINAL_MOVEMENT  : turn timer complete
    FINAL_MOVEMENT → STOPPED         : drive timer complete
    STOPPED        → WAITING         : reset after announce
"""

import threading
import time
import logging

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Tuning
# ---------------------------------------------------------------------------

HUMAN_DETECT_MM     = 1500   # front zone distance to trigger greeting
TURN_90_SEC         = 1.8    # seconds for one 90° turn
TURN_180_SEC        = 4.0  # 6 seconds for 180°
FINAL_DRIVE_SEC     = 3.0    # seconds to drive after destination turn
F_DRIVE_SEC         = 3.0
T_FRONT_MM          = 880    # front wall closer than this = at T-intersection
T_SIDE_OPEN_MM      = 880   # side wall farther than this = opening detected

TURN_LEFT_L         = 6850   # both wheels same value for turns
TURN_LEFT_R         = 6850
TURN_RIGHT_L        = 5150
TURN_RIGHT_R        = 5150
FORWARD_L           = 7000
FORWARD_R           = 5000   # 12000 - 7000


class GreeterState:
    WAITING           = 'WAITING'
    GREETING          = 'GREETING'
    LISTENING         = 'LISTENING'
    TURNING_AROUND    = 'TURNING_AROUND'
    MOVING_FORWARD	  = 'MOVING_FORWARD'
    MOVING_TO_T       = 'MOVING_TO_T'
    TURNING_TO_DEST   = 'TURNING_TO_DEST'
    FINAL_MOVEMENT    = 'FINAL_MOVEMENT'
    STOPPED           = 'STOPPED'



class GreeterFSM:
    """
    Autonomous greeter state machine.
    Runs in its own background thread when started.
    """

    def __init__(self, robot, lidar, wall_follower, speech_recognizer):
        """
        Args:
            robot:             RobotController instance
            lidar:             LidarSafety instance
            wall_follower:     WallFollower instance
            speech_recognizer: SpeechRecognizer instance
        """
        self.robot      = robot
        self.lidar      = lidar
        self.wf         = wall_follower
        self.stt        = speech_recognizer

        self._state     = GreeterState.WAITING
        self._command   = None   # 'bathroom' or 'lab'
        self._running   = False
        self._active    = False
        self._thread    = None
        self._timer     = 0.0    # generic timer for timed states
        self._side = None

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    @property
    def state(self):
        return self._state

    @property
    def active(self):
        return self._active

    def start(self):
        if self._active:
            logger.warning("[GREETER] Already running")
            return
        self._running = True
        self._active  = True
        self._state   = GreeterState.WAITING
        self._command = None
        self._thread  = threading.Thread(
            target=self._run, daemon=True, name='GreeterFSM'
        )
        self._thread.start()
        logger.info("[GREETER] Started")
        print("[GREETER] Started — waiting for human")

    def stop(self):
        logger.info("[GREETER] Stopping...")
        self._running = False
        self._active  = False
        self._state   = GreeterState.WAITING
        if self.wf.active:
            self.wf.stop()
        self.robot.stop_all()
        if self._thread:
            self._thread.join(timeout=5.0)
        logger.info("[GREETER] Stopped")

    # ------------------------------------------------------------------
    # Main FSM loop
    # ------------------------------------------------------------------

    def _run(self):
        while self._running:
            time.sleep(0.1)
            state = self._state

            if state == GreeterState.WAITING:
                self._do_waiting()

            elif state == GreeterState.GREETING:
                self._do_greeting()

            elif state == GreeterState.LISTENING:
                self._do_listening()

            elif state == GreeterState.TURNING_AROUND:
                self._do_turning_around()

            elif state == GreeterState.MOVING_TO_T:
                self._do_moving_to_t()

            elif state == GreeterState.TURNING_TO_DEST:
                self._do_turning_to_dest()

            elif state == GreeterState.FINAL_MOVEMENT:
                self._do_final_movement()

            elif state == GreeterState.STOPPED:
                self._do_stopped()
                
            elif state == GreeterState.MOVING_FORWARD:
                self._do_forward()
    # ------------------------------------------------------------------
    # State handlers
    # ------------------------------------------------------------------
    
    def _do_forward(self):
        """Drive straight for F_DRIVE_SEC seconds."""
        if self._timer == 0.0:
            # Shouldn't happen but safety reset
            self._timer = time.time() + F_DRIVE_SEC

        # Keep driving forward
        self.robot.drive(FORWARD_L, FORWARD_R)

        if time.time() >= self._timer:
            self.robot.stop_wheels()
            self._timer = 0.0
            self.wf.start(side=self._side)
            self._transition(GreeterState.MOVING_TO_T)
    
    def _do_waiting(self):
        """Watch front zone for a human approaching."""
        scan = self.lidar.get_scan()
        if not scan:
            return

        # Check front zone 333-360 and 0-35 degrees
        front_readings = [
            dist for angle, dist in scan.items()
            if (angle >= 333 or angle <= 35)
            and dist > 165   # ignore robot body
        ]

        if front_readings and min(front_readings) < HUMAN_DETECT_MM:
            closest = min(front_readings)
            print(f"\n[GREETER] Human detected at {closest:.0f}mm — transitioning to GREETING")
            self._transition(GreeterState.GREETING)

    def _do_greeting(self):
        """Greet the human — blocking speak then transition."""
        print("[GREETER] Greeting human")
        self.robot.speak("Hello, how can I help you?", blocking=True)
        self._transition(GreeterState.LISTENING)

    def _do_listening(self):
        """Listen for bathroom or lab command."""
        print("[GREETER] Listening for command...")
        result = self.stt.listen_with_retry(max_attempts=3, robot_tts=self.robot)
        
        

        if result:
            self._command = result
            print(f"[GREETER] Command received: {result}")
            self.robot.speak("Follow me.", blocking=True)
            self._transition(GreeterState.TURNING_AROUND)
        else:
            # All retries failed — ask again
            self.robot.speak(
                "I'm sorry, I didn't understand. Please say bathroom or robot lab.",
                blocking=True
            )
            # Stay in LISTENING — loop will call this again

    def _do_turning_around(self):
        """
        Execute 180° turn using two timed 90° turns.
        First entry starts the timer and begins turning.
        """
        if self._timer == 0.0:
            # First entry — start turn
            print("[GREETER] Turning 180°...")
            self._timer = time.time() + TURN_180_SEC
            # Turn left in place (both wheels high)
            self.robot.drive(TURN_LEFT_L, TURN_LEFT_R)
            return

        if time.time() >= self._timer:
            # Turn complete
            self.robot.stop_wheels()
            self._timer = 0.0
            print("[GREETER] 180° turn complete — starting push")
            # Start wall follower on left wall for bathroom right for lab
            wall_side = 'left' if self._command == 'bathroom' else 'right'
            self._side = wall_side
            self._timer = time.time() + F_DRIVE_SEC
            self._transition(GreeterState.MOVING_FORWARD)

    def _do_moving_to_t(self):
        """
        Wall follow wall until T-intersection detected.
        T detected when: front wall close AND side opens up.
        """
        scan = self.lidar.get_scan()
        if not scan:
            return
        
        #self.wf.start(side=self._side)
        
        # Front wall distance (333-360 and 0-35)
        front_readings = [
            dist for angle, dist in scan.items()
            if (angle >= 333 or angle <= 35) and dist > 165
        ]
        
        # Left side distance (70-110)
        if self._command == 'bathroom':
            side_readings = [dist for angle, dist in scan.items()
                             if 70 <= angle <= 110 and dist > 165]
        else:
            side_readings = [dist for angle, dist in scan.items()
                             if 250 <= angle <= 290 and dist > 165]

        front_dist = min(front_readings) if front_readings else float('inf')
        side_dist  = min(side_readings)  if side_readings  else float('inf')

        print(f"[GREETER] MOVING_TO_T — front={front_dist:.0f}  side={side_dist:.0f}", end='\r')

        # T-intersection: wall in front AND opening on the left
        if front_dist < T_FRONT_MM and side_dist > T_SIDE_OPEN_MM:
            print(f"\n[GREETER] T-intersection detected! front={front_dist:.0f} side={side_dist:.0f}")
            #self.wf.set_state(IDLE)
            self._stop_wf()
            self._transition(GreeterState.TURNING_TO_DEST)
        
        #this is a test statement to test the above if statement
        #self.wf.stop()
            

    def _do_turning_to_dest(self):
        """
        Turn toward destination.
        Bathroom = right (both LOW), Lab = left (both HIGH).
        """
        
        if self._timer == 0.0:
            if self._command == 'bathroom':
                print("[GREETER] Turning RIGHT for bathroom")
                self.robot.drive(TURN_RIGHT_L, TURN_RIGHT_R)
            else:
                print("[GREETER] Turning LEFT for lab")
                self.robot.drive(TURN_LEFT_L, TURN_LEFT_R)

            self._timer = time.time() + TURN_90_SEC
            return

        if time.time() >= self._timer:
            self.robot.stop_wheels()
            self._timer = 0.0
            print("[GREETER] Destination turn complete — final drive")
            self._timer = time.time() + FINAL_DRIVE_SEC
            self._transition(GreeterState.FINAL_MOVEMENT)

    def _do_final_movement(self):
        """Drive straight for FINAL_DRIVE_SEC seconds."""
        if self._timer == 0.0:
            # Shouldn't happen but safety reset
            self._timer = time.time() + FINAL_DRIVE_SEC

        # Keep driving forward
        self.robot.drive(FORWARD_L, FORWARD_R)

        if time.time() >= self._timer:
            self.robot.stop_wheels()
            self._timer = 0.0
            print("[GREETER] Final drive complete")
            self._transition(GreeterState.STOPPED)

    def _do_stopped(self):
        """Announce arrival then reset to WAITING."""
        destination = "bathroom" if self._command == 'bathroom' else "robot lab"
        phrase = f"We have arrived at the {destination}."
        print(f"[GREETER] {phrase}")
        self.robot.speak(phrase, blocking=True)

        # Reset for next run
        self._command = None
        self._transition(GreeterState.WAITING)
        print("[GREETER] Reset — waiting for next human")

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------
    
    def _stop_wf(self, timeout=3.0):
        if not self.wf.active:
            return
        self.wf.stop()
        deadline = time.time() + timeout
        while self.wf.active and time.time() < deadline:
            time.sleep(0.05)
        if self.wf.active:
            print("[GREETER] WARNING: Wall follower did not stop cleanly; trying again")
            self._stop_wf()
        self.robot.stop_wheels()
        time.sleep(0.1)

    def _transition(self, new_state):
        print(f"[GREETER] {self._state} → {new_state}")
        self._state = new_state
