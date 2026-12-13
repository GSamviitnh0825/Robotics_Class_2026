"""
WallFollower: Autonomous wall-following controller.

Reads all LIDAR data from a shared LidarSafety instance — no serial
connection of its own. LidarSafety.get_scan() provides the full 360°
{angle_int: dist_mm} dict; LidarSafety.front_blocked drives obstacle avoidance.

Behavior:
  - Follow wall on chosen side at TARGET_DIST_MM
  - Turn away from wall when front blocked, resume when clear
  - Correct steering when wall is too close or too far
  - Search gently when wall is lost

Angle zones (0 = directly forward, clockwise):
  RIGHT: front 340-20, front-right 290-340, right 250-290, back-right 200-250
  LEFT:  front 340-20, front-left  20-70,  left  70-110,  back-left  110-160

Usage:
    follower = WallFollower(robot, lidar_safety=lidar)
    follower.start(side='right')
    follower.stop()
    follower.active
"""

import threading
import time
import logging

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Tuning parameters
# ---------------------------------------------------------------------------

TARGET_DIST_MM    = 400 #was 350
DEADBAND_MM       = 60
TOO_CLOSE_MM      = TARGET_DIST_MM - DEADBAND_MM
TOO_FAR_MM        = TARGET_DIST_MM + DEADBAND_MM
WALL_LOST_MM      = 800 #was 800
MIN_VALID_MM      = 165

LIDAR_OFFSET_MM   = 100

SPEED_FORWARD     = 7000
SPEED_SLOW        = 6900
SPEED_NEUTRAL     = 6000

STEER_GENTLE      = 150
STEER_HARD        = 500

OBSTACLE_TURN_SEC = 0.5

LOOP_HZ           = 10
LOOP_DELAY        = 1.0 / LOOP_HZ


# ---------------------------------------------------------------------------
# Zone helpers
# ---------------------------------------------------------------------------

def _zone_min(readings: dict, start: int, end: int) -> float:
    if not readings:
        return float('inf')
    results = []
    for angle, dist in readings.items():
        if dist < MIN_VALID_MM:
            continue
        if start <= end:
            if start <= angle <= end:
                results.append(dist)
        else:
            if angle >= start or angle <= end:
                results.append(dist)
    return min(results) if results else float('inf')


def _zone_avg(readings: dict, start: int, end: int) -> float:
    if not readings:
        return float('inf')
    results = []
    for angle, dist in readings.items():
        if dist < MIN_VALID_MM:
            continue
        if start <= end:
            if start <= angle <= end:
                results.append(dist)
        else:
            if angle >= start or angle <= end:
                results.append(dist)
    return sum(results) / len(results) if results else float('inf')


# ---------------------------------------------------------------------------
# States
# ---------------------------------------------------------------------------

class State:
    IDLE           = 'IDLE'
    FOLLOWING      = 'FOLLOWING'
    TOO_CLOSE      = 'TOO_CLOSE'
    TOO_FAR        = 'TOO_FAR'
    SEARCHING      = 'SEARCHING'
    OBSTACLE_AVOID = 'OBSTACLE_AVOID'


# ---------------------------------------------------------------------------
# WallFollower
# ---------------------------------------------------------------------------

class WallFollower:
    """
    Autonomous wall-following controller.
    Requires a LidarSafety instance — does NOT open its own serial connection.
    """

    def __init__(self, robot, lidar_safety):
        self.robot           = robot
        self._lidar          = lidar_safety
        self._side           = 'right'
        self._running        = False
        self._active         = False
        self._thread         = None
        self._state          = State.IDLE
        self._obstacle_until = 0.0

    @property
    def active(self) -> bool:
        return self._active

    @property
    def state(self) -> str:
        return self._state

    @property
    def side(self) -> str:
        return self._side

    # ------------------------------------------------------------------
    # Public control
    # ------------------------------------------------------------------

    def start(self, side: str = 'right'):
        if self._active:
            logger.warning("[WF] Already running")
            return
        if self._lidar is None:
            logger.error("[WF] No LidarSafety instance — cannot start")
            return
        self._side    = side.lower()
        self._running = True
        self._active  = True
        self._state   = State.FOLLOWING
        self._thread  = threading.Thread(
            target=self._control_loop, daemon=True, name='WallFollower'
        )
        self._thread.start()
        logger.info(f"[WF] Started — {self._side} wall  "
                    f"target={TARGET_DIST_MM}mm  deadband=±{DEADBAND_MM}mm")
        print(f"[WF] Wall follower started ({self._side} wall)")

    def stop(self):
        logger.info("[WF] Stopping...")
        self._running = False
        self._active  = False
        self._state   = State.IDLE
        self.robot.stop_wheels()
        if self._thread:
            self._thread.join(timeout=5.0)
        logger.info("[WF] Stopped")
        print("[WF] Wall follower stopped")

    # ------------------------------------------------------------------
    # Control loop
    # ------------------------------------------------------------------

    def _control_loop(self):
        while self._running:
            time.sleep(LOOP_DELAY)
            # get_scan() returns {angle_int: dist_mm} — needed by zone helpers.
            # get_status() only returns blocked flags — do NOT use it here.
            scan = self._lidar.get_scan()
            if not scan:
                continue
            self._run_behavior(scan)

    # ------------------------------------------------------------------
    # Behavior
    # ------------------------------------------------------------------

    def _run_behavior(self, scan: dict):
        side = self._side

        if side == 'left':
            wall_dist       = _zone_avg(scan, 250, 290)
            front_side_dist = _zone_min(scan, 290, 340)
            back_side_dist  = _zone_avg(scan, 200, 250)
        else:
            wall_dist       = _zone_avg(scan, 70, 110)
            front_side_dist = _zone_min(scan, 20, 70)
            back_side_dist  = _zone_avg(scan, 110, 160)
        if wall_dist != float('inf'):
            if side == 'right':
                wall_dist -= LIDAR_OFFSET_MM
            else:
                wall_dist += LIDAR_OFFSET_MM
        if back_side_dist != float('inf'):
            if side == 'right':
                back_side_dist -= LIDAR_OFFSET_MM
            else:
                back_side_dist += LIDAR_OFFSET_MM
        front_zone_readings = {a: d for a, d in scan.items()
                               if a >= 340 or a <= 20}
        print(f"\n[DEBUG] front_zone={front_zone_readings}")
        print(f"\n[DEBUG] wall_dist={wall_dist:.0f}  front_side={front_side_dist:.0f}  front_blocked={self._lidar.front_blocked}")
        print(f"\n[DEBUG] state={self._state}")
        
        if wall_dist == float('inf') and back_side_dist != float('inf'):
            wall_dist = back_side_dist
        elif wall_dist != float('inf') and back_side_dist != float('inf'):
            wall_dist = (wall_dist + back_side_dist) / 2.0

        front_blocked = self._lidar.front_blocked

        print(f"[WF] state={self._state:15s}  "
              f"wall={wall_dist:6.0f}  "
              f"front_side={front_side_dist:6.0f}  "
              f"front={'BLK' if front_blocked else 'ok '}",
              end='\r')

        # Case 1: front blocked.
        # Each loop tick re-evaluates front_blocked from LidarSafety.
        # OBSTACLE_AVOID state sends the turn command; the loop naturally
        # keeps calling this until the front clears and the timer expires.
        if front_blocked:
            if self._state != State.OBSTACLE_AVOID:
                self._obstacle_until = time.time() + OBSTACLE_TURN_SEC
            self._state          = State.OBSTACLE_AVOID
            #self._obstacle_until = time.time() + OBSTACLE_TURN_SEC
            self._set_drive_state()
            return

        if self._state == State.OBSTACLE_AVOID:
            #if time.time() < self._obstacle_until:
                #self._set_drive_state()
                #return
            if time.time() < self._obstacle_until or front_blocked:
                self._set_drive_state()
                return
            self._state = State.FOLLOWING

        # Case 4: wall lost
        if wall_dist > WALL_LOST_MM:
            if self._state != State.SEARCHING:
                print(f"\n[WF] Wall lost — searching")
                self._state = State.SEARCHING
            self._set_drive_state()
            return

        # Case 2/3: distance correction
        if wall_dist < TOO_CLOSE_MM:
            self._state = State.TOO_CLOSE
        elif wall_dist > TOO_FAR_MM:
            self._state = State.TOO_FAR
        else:
            self._state = State.FOLLOWING
        
        if scan:
            closest_angle = min(scan, key=scan.get)
            closest_dist = scan[closest_angle]
            print(f"[DEBUG] closest reading: {closest_dist:.0f}mm at {closest_angle} degrees")
        
        self._set_drive_state()

    # ------------------------------------------------------------------
    # Drive commands
    # ------------------------------------------------------------------

    def _set_drive_state(self):
        side  = self._side
        state = self._state
        half = STEER_GENTLE // 2
        if state == State.FOLLOWING:
            L = SPEED_FORWARD
            R = 12000 - SPEED_FORWARD

        elif state == State.TOO_CLOSE:
            # Steer away from wall
            if side == 'left':
                L = SPEED_SLOW + 100
                R = 12000 - (SPEED_SLOW - 100)
            else:
                L = SPEED_SLOW - 200
                R = 12000 - (SPEED_SLOW + 200)

        elif state == State.TOO_FAR:
            # Steer toward wall
            if side == 'right':
                L = SPEED_SLOW - STEER_GENTLE
                R = 12000 - (SPEED_SLOW + STEER_GENTLE)
            else:
                L = SPEED_SLOW + STEER_GENTLE - 50
                R = 12000 - (SPEED_SLOW - STEER_GENTLE) + 50

        elif state == State.SEARCHING:
            # Turn toward wall side
            if side == 'left':
                L = SPEED_SLOW + STEER_GENTLE
                R = 12000 - (SPEED_SLOW - STEER_GENTLE - 200)
            else:
                L = SPEED_SLOW - STEER_GENTLE
                R = 12000 - (SPEED_SLOW + STEER_GENTLE + 200)

        elif state == State.OBSTACLE_AVOID:
            # Turn away from wall (left wall = turn rightt, right wall = turn left)
            if side == 'left':
                L = 5200 #testing so far 5300 + 250 has worked
                R = 5400
            else:
                L = 6850
                R = 6700
            
        else:  # IDLE
            L = SPEED_NEUTRAL
            R = SPEED_NEUTRAL
            
        '''seconds = 2
        if state == State.TOO_FAR and not front_blocked:
            for count in range(seconds, 0, -1):
                if seconds == 0 and side == 'left':
                    L = 5500
                    R = 5000
                elif seconds == 0 and side == 'right':
                    L = 6500
                    R = 7000
                else:
                    continue'''
            

        L = max(4000, min(8000, int(L)))
        R = max(4000, min(8000, int(R)))
        print(f"[WF] DRIVE L= {L} R= {R} state={state}")
        self.robot.drive(L, R)


# ---------------------------------------------------------------------------
# Standalone test
# ---------------------------------------------------------------------------

if __name__ == '__main__':
    logging.basicConfig(level=logging.INFO, format='%(levelname)s: %(message)s')
    print("Run via flask_app.py — WallFollower requires a shared LidarSafety instance.")
