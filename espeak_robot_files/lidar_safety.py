"""
LidarSafety: Continuous background RPLidar A1 scanning for obstacle detection.
Compatible with rplidar 0.9.2 (SkRobo) — pip3 show rplidar

Reads raw 5-byte measurement packets directly from serial after startup,
bypassing iter_measurments() which calls get_health() and corrupts the stream.

Zone definitions (0 degrees = directly in front of robot):
    Front zone: 330-360 AND 0-30 degrees
    Rear zone:  150-210 degrees
"""

import threading
import time
import logging

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------

LIDAR_PORT         = '/dev/ttyUSB0'
LIDAR_BAUDRATE     = 115200
STOP_DISTANCE_MM   = 1000    # stop if obstacle closer than this (mm)
MIN_VALID_DIST_MM  = 165      # ignore readings closer than this (robot body)
FRONT_ZONE_START   = 340    # front zone: 340-360 degrees
FRONT_ZONE_END     = 20     # front zone: 0-20 degrees
REAR_ZONE_START    = 150    # rear zone: 150-190 degrees
REAR_ZONE_END      = 195
RETRY_DELAY        = 3.0    # seconds before reconnecting after error

TRANSIENT_ERRORS = (
    'wrong body size',
    'descriptor length mismatch',
    'wrong response header',
    'incorrect descriptor',
)


class LidarSafety:
    """
    Manages continuous RPLidar A1 scanning in a background thread.
    Exposes front_blocked and rear_blocked for Flask to check before driving.
    """

    # RPLidar A1 protocol constants
    _SYNC_BYTE           = 0xA5
    _SYNC_BYTE2          = 0x5A
    _SCAN_CMD            = 0x20
    _RESP_DESCRIPTOR_LEN = 7
    _MEASUREMENT_LEN     = 5

    def __init__(self,
                 port=LIDAR_PORT,
                 baudrate=LIDAR_BAUDRATE,
                 stop_distance_mm=STOP_DISTANCE_MM,
                 min_valid_distance_mm=MIN_VALID_DIST_MM):

        self.port                  = port
        self.baudrate              = baudrate
        self.stop_distance_mm      = stop_distance_mm
        self.min_valid_distance_mm = min_valid_distance_mm

        self._lock          = threading.Lock()
        self._front_blocked = False
        self._rear_blocked  = False
        self._running       = False
        self._thread        = None
        self._lidar         = None
        self._serial        = None

        self._last_front    = None
        self._last_rear     = None

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    @property
    def front_blocked(self):
        with self._lock:
            return self._front_blocked

    @property
    def rear_blocked(self):
        with self._lock:
            return self._rear_blocked
        
    """def get_scan(self):
        with self._lock:
            return"""

    def get_status(self):
        with self._lock:
            return {
                'front_blocked': self._front_blocked,
                'rear_blocked':  self._rear_blocked,
                'running':       self._running,
            }

    # ------------------------------------------------------------------
    # Lifecycle
    # ------------------------------------------------------------------

    def start(self):
        if self._thread and self._thread.is_alive():
            logger.warning("[LIDAR] Already running")
            return
        self._running = True
        self._thread = threading.Thread(
            target=self._run_loop,
            daemon=True,
            name='LidarSafety'
        )
        self._thread.start()
        logger.info(f"[LIDAR] Started on {self.port}  "
                    f"stop={self.stop_distance_mm}mm  "
                    f"min_valid={self.min_valid_distance_mm}mm")

    def stop(self):
        logger.info("[LIDAR] Stopping...")
        self._running = False
        self._close_lidar()
        if self._thread:
            self._thread.join(timeout=3.0)
        logger.info("[LIDAR] Stopped")

    # ------------------------------------------------------------------
    # Zone helpers
    # ------------------------------------------------------------------

    def _angle_in_front(self, angle):
        return angle >= FRONT_ZONE_START or angle <= FRONT_ZONE_END

    def _angle_in_rear(self, angle):
        return REAR_ZONE_START <= angle <= REAR_ZONE_END

    # ------------------------------------------------------------------
    # Connection
    # ------------------------------------------------------------------

    def _connect(self):
        """
        Connect using rplidar 0.9.2 (SkRobo).

        RPLidar.__init__ calls connect() + start_motor() automatically.
        start_motor() only writes (set_pwm) — no reads — so buffer is clean.
        We wait for spin-up, flush, send SCAN via _send_cmd(), read the
        descriptor ourselves, then read raw 5-byte packets directly.
        This bypasses iter_measurments() which calls get_health() — a serial
        read that corrupts the data stream before scanning begins.
        """
        from rplidar import RPLidar

        print("[LIDAR] Connecting...")
        # __init__ calls connect() + start_motor() — do NOT call them again
        self._lidar = RPLidar(self.port, baudrate=self.baudrate)
        self._serial = self._lidar._serial_port

        print("[LIDAR] Motor starting, waiting for spin-up...")
        time.sleep(3.0)

        # Flush all bytes that arrived during spin-up
        self._serial.read_all()
        time.sleep(0.2)
        self._serial.read_all()

        # Send SCAN command via library framing (builds 0xA5 0x20)
        self._lidar._send_cmd(bytes([self._SCAN_CMD]))

        # Read back the 7-byte response descriptor with generous timeout
        old_timeout = self._serial.timeout
        self._serial.timeout = 3.0
        descriptor = self._serial.read(self._RESP_DESCRIPTOR_LEN)
        self._serial.timeout = old_timeout

        if len(descriptor) != self._RESP_DESCRIPTOR_LEN:
            raise RuntimeError(
                f"Bad descriptor length: {len(descriptor)} "
                f"(expected {self._RESP_DESCRIPTOR_LEN})"
            )
        if descriptor[0] != self._SYNC_BYTE or descriptor[1] != self._SYNC_BYTE2:
            raise RuntimeError(
                f"Bad descriptor header: {list(descriptor[:2])}"
            )

        print("[LIDAR] Ready — starting scan")
        logger.info(f"[LIDAR] Connected on {self.port} — raw scan active")

    def _close_lidar(self):
        """Stop scanning and motor, disconnect cleanly."""
        self._serial = None
        if self._lidar:
            try:
                self._lidar.stop()
            except Exception:
                pass
            try:
                self._lidar.stop_motor()
            except Exception:
                pass
            try:
                self._lidar.disconnect()
            except Exception:
                pass
            self._lidar = None

    # ------------------------------------------------------------------
    # Background scan loop
    # ------------------------------------------------------------------

    def _run_loop(self):
        """
        Main background thread. Reads raw 5-byte measurement packets
        directly from serial. Bypasses iter_measurments() entirely.

        RPLidar A1 packet format (5 bytes):
          byte 0: quality (bits 7-2), S_inv (bit 1), S (bit 0)
                  S=1 means start of new 360 rotation
          byte 1: angle low (bits 7-1), check bit (bit 0)
          byte 2: angle high
          byte 3: distance low
          byte 4: distance high
        """
        while self._running:
            try:
                self._connect()
                current_scan = []

                while self._running:
                    raw = self._serial.read(self._MEASUREMENT_LEN)

                    if len(raw) != self._MEASUREMENT_LEN:
                        continue  # timeout — try again

                    byte0, byte1, byte2, byte3, byte4 = raw

                    # S and S_inv must be complementary — if not, bad packet
                    s     = (byte0 >> 0) & 0x01
                    s_inv = (byte0 >> 1) & 0x01
                    if s == s_inv:
                        self._serial.read_all()  # resync
                        continue

                    new_scan = bool(s)
                    quality  = byte0 >> 2
                    angle    = ((byte2 << 7) | (byte1 >> 1)) / 64.0
                    distance = ((byte4 << 8) | byte3) / 4.0

                    if new_scan and current_scan:
                        self._process_scan(current_scan)
                        current_scan = []

                    current_scan.append((quality, angle, distance))

            except Exception as e:
                if not self._running:
                    break

                error_msg = str(e).lower()
                if any(known in error_msg for known in TRANSIENT_ERRORS):
                    logger.warning(f"[LIDAR] Packet error (reconnecting): {e}")
                else:
                    logger.error(f"[LIDAR] Error: {e}")
                    if self._running:
                        self._set_blocked(front=True, rear=True)

                self._close_lidar()

                if self._running:
                    print(f"[LIDAR] Reconnecting in {RETRY_DELAY}s...")
                    time.sleep(RETRY_DELAY)

    # ------------------------------------------------------------------
    # Scan processing
    # ------------------------------------------------------------------

    def _process_scan(self, scan):
        """Evaluate one full 360 scan for front/rear obstacles."""
        front_blocked = False
        rear_blocked  = False

        for quality, angle, distance in scan:
            if distance is None or distance <= 0:
                continue
            if distance < self.min_valid_distance_mm:
                continue

            if self._angle_in_front(angle) and distance < self.stop_distance_mm:
                front_blocked = True
            if self._angle_in_rear(angle) and distance < self.stop_distance_mm:
                rear_blocked = True

        self._set_blocked(front_blocked, rear_blocked)

    # ------------------------------------------------------------------
    # State update
    # ------------------------------------------------------------------

    def _set_blocked(self, front, rear):
        """Update shared flags and print on state change."""
        with self._lock:
            self._front_blocked = front
            self._rear_blocked  = rear

        if front != self._last_front or rear != self._last_rear:
            front_str = "BLOCKED" if front else "clear"
            rear_str  = "BLOCKED" if rear  else "clear"
            print(f"\n[LIDAR] Front={front_str}  Rear={rear_str}")
            logger.info(f"[LIDAR] Front={front_str}  Rear={rear_str}")
            self._last_front = front
            self._last_rear  = rear
    def is_blocked_for_motion(self, left_speed: int, right_speed: int, neutral: int = 6000) -> str | None:
        """
        Given wheel speeds, determine what kind of motion is requested and
        whether LIDAR should block it.
    
        Returns:
            None            — motion is allowed
            'front_blocked' — forward/pivot-forward motion blocked
            'rear_blocked'  — backward/pivot-backward motion blocked
        """
        left_fwd  = left_speed  > neutral
        left_bwd  = left_speed  < neutral
        right_fwd = right_speed < neutral   # right wheel is inverted
        right_bwd = right_speed > neutral

        # Pure forward or forward-dominant
        if left_fwd and right_fwd:
            return 'front_blocked' if self.front_blocked else None

        # Pure backward or backward-dominant
        if left_bwd and right_bwd:
            return 'rear_blocked' if self.rear_blocked else None

        # Pivot turn in place: one wheel forward, one backward
        # Left pivot (spinning left)  — left wheel back, right wheel forward
        if left_bwd and right_fwd:
            return 'front_blocked' if self.front_blocked else None  # or allow — your call

        # Right pivot — left wheel forward, right wheel backward
        if left_fwd and right_bwd:
            return 'rear_blocked' if self.rear_blocked else None   # or allow — your call

        return None  # neutral / stopped

# ---------------------------------------------------------------------------
# Standalone test: python lidar_safety.py
# ---------------------------------------------------------------------------

if __name__ == '__main__':
    import sys
    logging.basicConfig(level=logging.INFO, format='%(levelname)s: %(message)s')

    port = sys.argv[1] if len(sys.argv) > 1 else LIDAR_PORT
    print(f"RPLidar Safety Test on {port}")
    print(f"Front zone: {FRONT_ZONE_START}-360 and 0-{FRONT_ZONE_END} deg")
    print(f"Rear zone:  {REAR_ZONE_START}-{REAR_ZONE_END} deg")
    print(f"Stop dist:  {STOP_DISTANCE_MM} mm")
    print("Press Ctrl+C to stop\n")

    lidar = LidarSafety(port=port)
    lidar.start()

    try:
        while True:
            s = lidar.get_status()
            print(f"  front={s['front_blocked']}  rear={s['rear_blocked']}", end='\r')
            time.sleep(0.2)
    except KeyboardInterrupt:
        print("\nStopping...")
    finally:
        lidar.stop()
