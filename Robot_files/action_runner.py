"""
ActionRunner: Background action executor for robot dialog actions.

Maps action tag names -> RobotController primitives.
Runs in a background thread so Flask routes never block.
Enforces hard time caps on every action.
Provides global interrupt (stops mid-sequence immediately).

Required actions:
  <head_yes>  - nod yes (tilt down, up, center)
  <head_no>   - shake no (pan left, right, center)
  <arm_raise> - raise arm, hold, return neutral
  <dance90>   - rotate left ~90°, right ~90°, return center

Safety:
  - Each action has a hard cap (head <=3s, arm_raise <=4s, dance90 <=6s)
  - Wheel deadman: wheels always stopped after any move action even on error
  - Interrupt clears the queue and stops current action mid-execution
"""

import threading
import queue
import time
import logging

logger = logging.getLogger(__name__)

# Hard caps in seconds per action type
ACTION_CAPS = {
    'head_yes':  3.0,
    'head_no':   3.0,
    'arm_raise': 4.0,
    'dance90':   6.0,
}

# Servo channels (matching robot_controller.py)
L_WHEEL    = 0
R_WHEEL    = 1
WAIST      = 2
HEAD_TILT  = 3
HEAD_PAN   = 4
ARM_SERVO  = 5   # Shoulder/arm servo — adjust if your wiring differs

NEUTRAL    = 6000
STOP       = 6000


class ActionRunner:
    """
    Manages a background worker thread that executes robot actions from a queue.

    Usage:
        runner = ActionRunner(robot_controller)
        runner.enqueue_actions(['head_yes', 'arm_raise'])
        runner.interrupt()   # stops everything immediately
    """

    def __init__(self, robot):
        self.robot = robot
        self._queue = queue.Queue()
        self._interrupt_event = threading.Event()
        self._running = True
        self._worker = threading.Thread(target=self._worker_loop, daemon=True, name='ActionRunner')
        self._worker.start()
        logger.info("ActionRunner started")

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    KNOWN_ACTIONS = {'head_yes', 'head_no', 'arm_raise', 'dance90'}

    def enqueue_actions(self, actions: list):
        """Add a list of action names to the execution queue. Unknown tags are warned and skipped."""
        for action in actions:
            if action not in self.KNOWN_ACTIONS:
                logger.warning(f"[ActionRunner] WARNING: Unknown action tag <{action}> — ignoring (non-fatal)")
                continue
            self._queue.put(action)
            logger.info(f"[ActionRunner] Enqueued: {action}")

    def interrupt(self):
        """
        Immediately interrupt any running action and clear the queue.
        Wheels are stopped as a safety measure.
        """
        logger.info("[ActionRunner] INTERRUPT requested")
        self._interrupt_event.set()
        # Drain queue
        while not self._queue.empty():
            try:
                self._queue.get_nowait()
            except queue.Empty:
                break
        # Stop wheels as deadman safety
        try:
            self.robot.stop_wheels()
        except Exception as e:
            logger.error(f"Error stopping wheels on interrupt: {e}")
        # Clear interrupt so future actions can run
        threading.Timer(0.2, self._interrupt_event.clear).start()

    def stop(self):
        """Shutdown the worker thread cleanly."""
        self._running = False
        self._queue.put(None)  # Sentinel to unblock worker
        self._worker.join(timeout=2)

    # ------------------------------------------------------------------
    # Worker
    # ------------------------------------------------------------------

    def _worker_loop(self):
        """Background thread: pull actions from queue and execute them."""
        while self._running:
            try:
                action = self._queue.get(timeout=1.0)
            except queue.Empty:
                continue

            if action is None:
                break  # Shutdown sentinel

            if self._interrupt_event.is_set():
                logger.info(f"[ActionRunner] Skipping {action} (interrupted)")
                self._queue.task_done()
                continue

            logger.info(f"[ActionRunner] Executing: {action}")
            try:
                self._execute(action)
            except Exception as e:
                logger.error(f"[ActionRunner] Error executing {action}: {e}")
                # Deadman: ensure wheels stopped
                try:
                    self.robot.stop_wheels()
                except Exception:
                    pass

            self._queue.task_done()

    def _execute(self, action: str):
        """Dispatch action name to the correct implementation."""
        cap = ACTION_CAPS.get(action, 5.0)
        dispatch = {
            'head_yes':  self._action_head_yes,
            'head_no':   self._action_head_no,
            'arm_raise': self._action_arm_raise,
            'dance90':   self._action_dance90,
        }

        fn = dispatch.get(action)
        if fn is None:
            logger.warning(f"[ActionRunner] WARNING: Unknown action tag <{action}> — ignoring (non-fatal)")
            return

        # Run with hard time cap via a separate thread + join with timeout
        t = threading.Thread(target=fn, daemon=True)
        t.start()
        t.join(timeout=cap)
        if t.is_alive():
            logger.warning(f"[ActionRunner] Action {action} exceeded cap {cap}s — forcing stop")
            # Deadman: stop wheels if alive
            try:
                self.robot.stop_wheels()
                self.robot.head_center()
                self.robot.waist_center()
            except Exception:
                pass

    # ------------------------------------------------------------------
    # Interrupt-aware sleep helper
    # ------------------------------------------------------------------

    def _sleep(self, seconds: float, step: float = 0.05) -> bool:
        """
        Sleep for `seconds` but wake up immediately if interrupted.
        Returns True if completed normally, False if interrupted.
        """
        elapsed = 0.0
        while elapsed < seconds:
            if self._interrupt_event.is_set():
                return False
            time.sleep(step)
            elapsed += step
        return True

    # ------------------------------------------------------------------
    # Action implementations
    # ------------------------------------------------------------------

    def _action_head_yes(self):
        """Nod yes: tilt down, up, center."""
        logger.info("[Action] head_yes START")
        try:
            self.robot.head_tilt(4500)   # tilt down
            if not self._sleep(0.5): return
            self.robot.head_tilt(7500)   # tilt up
            if not self._sleep(0.5): return
            self.robot.head_tilt(4500)   # down again
            if not self._sleep(0.4): return
            self.robot.head_center()     # return center
            if not self._sleep(0.3): return
        finally:
            self.robot.head_center()
        logger.info("[Action] head_yes END")

    def _action_head_no(self):
        """Shake no: pan left, right, left, center."""
        logger.info("[Action] head_no START")
        try:
            self.robot.head_pan(4500)    # left
            if not self._sleep(0.5): return
            self.robot.head_pan(7500)    # right
            if not self._sleep(0.5): return
            self.robot.head_pan(4500)    # left again
            if not self._sleep(0.4): return
            self.robot.head_center()     # center
            if not self._sleep(0.3): return
        finally:
            self.robot.head_center()
        logger.info("[Action] head_no END")

    def _action_arm_raise(self):
        """
        Raise arm/shoulder servo to a clearly visible position,
        hold briefly, then return to neutral.
        Uses channel ARM_SERVO (channel 5).
        """
        logger.info("[Action] arm_raise START")
        try:
            # Raise arm servo
            self.robot._set_servo(ARM_SERVO, 8000)  # Up position
            if not self._sleep(1.0): return
            # Hold
            if not self._sleep(0.8): return
            # Lower back to neutral
            self.robot._set_servo(ARM_SERVO, NEUTRAL)
            if not self._sleep(0.5): return
        finally:
            self.robot._set_servo(ARM_SERVO, NEUTRAL)
        logger.info("[Action] arm_raise END")

    def _action_dance90(self):
        """
        Excited dance: rotate left ~90°, right ~90°, return to start (net zero).
        Uses waist servo for rotation effect.
        For wheel-based rotation: spin left 90°, then spin right 90°.
        """
        logger.info("[Action] dance90 START")
        try:
            # --- Waist left ---
            #self.robot.waist_rotate(4000)
            if not self._sleep(0.6): return

            # --- Spin wheels left (turn in place) ---
            self.robot.turn_left(7500)
            if not self._sleep(0.8): return
            self.robot.stop_wheels()
            if not self._sleep(0.2): return

            # --- Waist right ---
            #self.robot.waist_rotate(8000)
            if not self._sleep(0.6): return

            # --- Spin wheels right (turn in place, back to start) ---
            self.robot.turn_right(4500)
            if not self._sleep(0.8): return
            self.robot.stop_wheels()
            if not self._sleep(0.2): return

            # --- Return waist center ---
            #self.robot.waist_center()
            if not self._sleep(0.4): return

        finally:
            # Deadman: always stop wheels
            self.robot.stop_wheels()
            self.robot.waist_center()
        logger.info("[Action] dance90 END")