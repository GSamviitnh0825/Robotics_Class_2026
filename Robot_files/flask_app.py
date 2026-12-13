"""
Flask Control Server for Robot
Serves web interface and accepts control commands
Runs entirely on local network - no cloud services
"""

from flask import Flask, render_template, request, jsonify, Response
from robot_controller import RobotController
import logging
from dialog_engine import DialogEngine
from action_runner import ActionRunner
from lidar_safety import LidarSafety
from wall_follower import WallFollower
import argparse
import random


# Initialize Flask app
app = Flask(__name__)

robot = None
engine = None
action_runner = None
lidar = None
wall_follower = None
greeter = None

h = """<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Robot Controller - WASD/Joystick</title>
    <style>
        * {
            margin: 0;
            padding: 0;
            box-sizing: border-box;
        }
        
        body {
            font-family: 'Segoe UI', Tahoma, Geneva, Verdana, sans-serif;
            background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
            min-height: 100vh;
            display: flex;
            flex-direction: column;
            align-items: center;
            padding: 20px;
        }
        
        h1 {
            color: white;
            text-align: center;
            margin-bottom: 30px;
            text-shadow: 2px 2px 4px rgba(0,0,0,0.3);
        }
        
        .container {
            background: white;
            border-radius: 20px;
            padding: 30px;
            box-shadow: 0 10px 40px rgba(0,0,0,0.3);
            max-width: 900px;
            width: 100%;
        }
        
        .status {
            background: #f0f0f0;
            padding: 15px;
            border-radius: 10px;
            margin-bottom: 20px;
            text-align: center;
            font-weight: bold;
        }
        
        .status.connected {
            background: #d4edda;
            color: #155724;
        }
        
        .status.error {
            background: #f8d7da;
            color: #721c24;
        }
        
        .controls-wrapper {
            display: grid;
            grid-template-columns: 1fr 1fr;
            gap: 20px;
            margin-bottom: 20px;
        }
        
        .control-section {
            padding: 20px;
            background: #f8f9fa;
            border-radius: 10px;
        }
        
        .control-section h2 {
            margin-bottom: 15px;
            color: #333;
            text-align: center;
            border-bottom: 2px solid #667eea;
            padding-bottom: 10px;
            font-size: 18px;
        }
        
        .keyboard-grid {
            display: grid;
            gap: 8px;
            max-width: 280px;
            margin: 0 auto;
        }
        
        .wasd-grid {
            grid-template-columns: repeat(3, 80px);
            grid-template-rows: repeat(3, 80px);
        }
        
        .numpad-grid {
            grid-template-columns: repeat(3, 60px);
            grid-template-rows: repeat(3, 60px);
        }
        
        .qe-grid {
            grid-template-columns: repeat(2, 100px);
            grid-template-rows: 80px;
        }
        
        .key-button {
            font-size: 24px;
            font-weight: bold;
            border: 2px solid #ccc;
            border-radius: 8px;
            cursor: pointer;
            transition: all 0.1s;
            color: white;
            display: flex;
            flex-direction: column;
            align-items: center;
            justify-content: center;
            user-select: none;
            position: relative;
        }
        
        .key-button .key-label {
            font-size: 28px;
            font-weight: bold;
        }
        
        .key-button .key-desc {
            font-size: 10px;
            margin-top: 4px;
            opacity: 0.9;
        }
        
        .key-button:hover {
            transform: translateY(-2px);
            box-shadow: 0 4px 12px rgba(0,0,0,0.3);
        }
        
        .key-button:active, .key-button.pressed {
            transform: translateY(1px);
            box-shadow: 0 2px 4px rgba(0,0,0,0.2);
            filter: brightness(0.9);
        }
        
        .drive-key { background: linear-gradient(145deg, #667eea, #5568d3); }
        .waist-key { background: linear-gradient(145deg, #fd7e14, #e66a00); }
        .head-tilt-key { background: linear-gradient(145deg, #28a745, #218838); }
        .head-pan-key { background: linear-gradient(145deg, #17a2b8, #138496); }
        .stop-key { background: linear-gradient(145deg, #dc3545, #c82333); }
        
        .joystick-container {
            position: relative;
            width: 200px;
            height: 200px;
            margin: 20px auto;
        }
        
        .joystick-base {
            width: 200px;
            height: 200px;
            border-radius: 50%;
            background: linear-gradient(145deg, #e0e0e0, #f5f5f5);
            box-shadow: inset 0 4px 8px rgba(0,0,0,0.1);
            position: relative;
        }
        
        .joystick-stick {
            width: 80px;
            height: 80px;
            border-radius: 50%;
            background: linear-gradient(145deg, #667eea, #5568d3);
            position: absolute;
            top: 60px;
            left: 60px;
            cursor: grab;
            box-shadow: 0 4px 12px rgba(0,0,0,0.3);
            transition: all 0.05s;
        }
        
        .joystick-stick:active {
            cursor: grabbing;
            box-shadow: 0 2px 6px rgba(0,0,0,0.3);
        }
        
        .joystick-center {
            width: 20px;
            height: 20px;
            border-radius: 50%;
            background: #999;
            position: absolute;
            top: 90px;
            left: 90px;
            pointer-events: none;
        }
        
        .joystick-info {
            text-align: center;
            margin-top: 10px;
            font-size: 14px;
            color: #666;
            font-weight: bold;
        }
        
        .emergency {
            background: linear-gradient(145deg, #dc3545, #bd2130);
            color: white;
            font-size: 20px;
            font-weight: bold;
            padding: 20px;
            margin-top: 20px;
            width: 100%;
            border: none;
            border-radius: 10px;
            cursor: pointer;
            transition: all 0.2s;
        }
        
        .emergency:hover {
            transform: translateY(-2px);
            box-shadow: 0 6px 20px rgba(220, 53, 69, 0.4);
        }
        
        .keyboard-hint {
            background: #e7f3ff;
            padding: 15px;
            border-radius: 8px;
            margin-top: 20px;
            border-left: 4px solid #667eea;
        }
        
        .keyboard-hint h3 { margin-bottom: 10px; color: #333; }
        .keyboard-hint p { margin: 5px 0; color: #555; font-size: 14px; }
        
        .tts-section {
            background: #f8f9fa;
            padding: 20px;
            border-radius: 10px;
            margin-top: 20px;
        }
        
        .tts-section h2 {
            margin-bottom: 15px;
            color: #333;
            text-align: center;
            border-bottom: 2px solid #667eea;
            padding-bottom: 10px;
            font-size: 18px;
        }
        
        .catchphrase-btn {
            background: linear-gradient(145deg, #ffc107, #ff9800);
            color: white;
            font-size: 18px;
            font-weight: bold;
            padding: 15px;
            border: none;
            border-radius: 8px;
            cursor: pointer;
            transition: all 0.2s;
        }
        
        .catchphrase-btn:hover {
            transform: translateY(-2px);
            box-shadow: 0 4px 12px rgba(255, 152, 0, 0.4);
        }
        
        .catchphrase-btn:active { transform: translateY(0); }
        
        .custom-tts { display: flex; gap: 10px; }
        
        .custom-tts input {
            flex: 1;
            padding: 12px;
            font-size: 16px;
            border: 2px solid #ccc;
            border-radius: 8px;
            outline: none;
        }
        
        .custom-tts input:focus { border-color: #667eea; }
        
        .speak-btn {
            background: linear-gradient(145deg, #667eea, #5568d3);
            color: white;
            font-size: 16px;
            font-weight: bold;
            padding: 12px 25px;
            border: none;
            border-radius: 8px;
            cursor: pointer;
            transition: all 0.2s;
            white-space: nowrap;
        }
        
        .speak-btn:hover {
            transform: translateY(-2px);
            box-shadow: 0 4px 12px rgba(102, 126, 234, 0.4);
        }

        /* Greeter state badge */
        .greeter-state-badge {
            display: inline-block;
            padding: 4px 12px;
            border-radius: 20px;
            font-size: 13px;
            font-weight: bold;
            background: #e9ecef;
            color: #495057;
            margin-top: 8px;
            letter-spacing: 0.5px;
        }
        
        @media (max-width: 768px) {
            .controls-wrapper { grid-template-columns: 1fr; }
            .container { padding: 15px; }
            .custom-tts { flex-direction: column; }
        }
    </style>
</head>
<body>
    <h1>🤖 Robot Control Panel</h1>
    
    <div class="container">
        <div id="status" class="status">Connecting to robot...</div>
        <div id="lidar-status" class="status" style="margin-top:8px;font-size:14px;">
            🔄 LIDAR: Checking...
        </div>
        
        <div class="controls-wrapper">
            <!-- WASD DRIVING -->
            <div class="control-section">
                <h2>🚗 Drive (WASD)</h2>
                <div class="keyboard-grid wasd-grid">
                    <div></div>
                    <button class="key-button drive-key" id="key-w" data-key="w">
                        <div class="key-label">W</div>
                        <div class="key-desc">FORWARD</div>
                    </button>
                    <div></div>
                    <button class="key-button drive-key" id="key-a" data-key="a">
                        <div class="key-label">A</div>
                        <div class="key-desc">LEFT</div>
                    </button>
                    <button class="key-button stop-key" id="key-s" data-key="s">
                        <div class="key-label">S</div>
                        <div class="key-desc">BACK</div>
                    </button>
                    <button class="key-button drive-key" id="key-d" data-key="d">
                        <div class="key-label">D</div>
                        <div class="key-desc">RIGHT</div>
                    </button>
                    <div></div><div></div><div></div>
                </div>
            </div>
            
            <!-- JOYSTICK -->
            <div class="control-section">
                <h2>🕹️ Joystick Drive</h2>
                <div class="joystick-container">
                    <div class="joystick-base">
                        <div class="joystick-center"></div>
                        <div class="joystick-stick" id="joystick"></div>
                    </div>
                </div>
                <div class="joystick-info" id="joystick-info">Center (Stop)</div>
            </div>
            
            <!-- WAIST QE -->
            <div class="control-section">
                <h2>🔄 Waist (Q/E)</h2>
                <div class="keyboard-grid qe-grid">
                    <button class="key-button waist-key" id="key-q" data-key="q">
                        <div class="key-label">Q</div>
                        <div class="key-desc">LEFT</div>
                    </button>
                    <button class="key-button waist-key" id="key-e" data-key="e">
                        <div class="key-label">E</div>
                        <div class="key-desc">RIGHT</div>
                    </button>
                </div>
            </div>
            
            <!-- HEAD TILT 8/2 -->
            <div class="control-section">
                <h2>👀 Head Tilt (8/2)</h2>
                <div class="keyboard-grid numpad-grid">
                    <div></div>
                    <button class="key-button head-tilt-key" id="key-8" data-key="8">
                        <div class="key-label">8</div>
                        <div class="key-desc">UP</div>
                    </button>
                    <div></div>
                    <div></div><div></div><div></div>
                    <div></div>
                    <button class="key-button head-tilt-key" id="key-2" data-key="2">
                        <div class="key-label">2</div>
                        <div class="key-desc">DOWN</div>
                    </button>
                    <div></div>
                </div>
            </div>
            
            <!-- HEAD PAN 4/6 -->
            <div class="control-section">
                <h2>👁️ Head Pan (4/6)</h2>
                <div class="keyboard-grid numpad-grid">
                    <div></div><div></div><div></div>
                    <button class="key-button head-pan-key" id="key-4" data-key="4">
                        <div class="key-label">4</div>
                        <div class="key-desc">LEFT</div>
                    </button>
                    <div></div>
                    <button class="key-button head-pan-key" id="key-6" data-key="6">
                        <div class="key-label">6</div>
                        <div class="key-desc">RIGHT</div>
                    </button>
                    <div></div><div></div><div></div>
                </div>
            </div>
        </div>
        
        <!-- EMERGENCY STOP -->
        <button class="emergency" onclick="emergencyStop()">
            🛑 EMERGENCY STOP (SPACE)
        </button>
        
        <!-- KEYBOARD HINTS -->
        <div class="keyboard-hint">
            <h3>⌨️ Keyboard Controls Active</h3>
            <p><strong>WASD:</strong> Drive (W=Forward, S=Back, A=Left, D=Right)</p>
            <p><strong>Q/E:</strong> Waist Rotation (Q=Left, E=Right)</p>
            <p><strong>8/2:</strong> Head Tilt (8=Up, 2=Down)</p>
            <p><strong>4/6:</strong> Head Pan (4=Left, 6=Right)</p>
            <p><strong>Space:</strong> Emergency Stop All</p>
            <p><strong>R:</strong> Reset all servos to center (6000)</p>
        </div>
        
        <!-- TEXT-TO-SPEECH SECTION -->
        <div class="tts-section">
            <h2>🔊 Text-to-Speech</h2>
            <button class="catchphrase-btn" onclick="speakCatchphrase()" style="width:100%;margin-bottom:20px;">
                🎲 Random Catchphrase
            </button>
            <h3 style="margin-bottom:10px;color:#666;font-size:14px;">Custom Message:</h3>
            <div class="custom-tts">
                <input type="text" id="customText" placeholder="Type what you want the robot to say..."
                       onkeypress="if(event.key==='Enter') speakCustomText()">
                <button class="speak-btn" onclick="speakCustomText()">🔊 Speak</button>
            </div>
        </div>

        <!-- DIALOG SECTION -->
        <div class="tts-section">
            <h2>💬 Dialog System (Text Input)</h2>
            <div style="margin-bottom:15px;">
                <input type="text" id="dialogInput"
                    placeholder="Type what you would say to the robot..."
                    style="width:100%;padding:12px;font-size:16px;border-radius:8px;border:2px solid #ccc;"
                    onkeypress="if(event.key==='Enter') sendDialog()">
            </div>
            <button class="speak-btn" style="width:100%;" onclick="sendDialog()">
                🤖 Send To Dialog Engine
            </button>
            <div id="dialogOutput" style="margin-top:15px;padding:10px;background:#f0f0f0;border-radius:8px;min-height:40px;">
                <strong>Robot:</strong> <span id="dialogText">...</span>
            </div>
        </div>

        <!-- WALL FOLLOWER SECTION -->
        <div class="tts-section" style="border-left:4px solid #28a745;">
            <h2 style="border-bottom-color:#28a745;">🤖 Autonomous Wall Follower</h2>
            <div id="wf-status" class="status" style="margin-bottom:15px;font-size:14px;">
                🔄 Wall follower: Idle
            </div>
            <div style="display:flex;gap:10px;margin-bottom:12px;">
                <select id="wf-side" style="flex:1;padding:10px;font-size:16px;border-radius:8px;border:2px solid #ccc;">
                    <option value="right">Follow Right Wall</option>
                    <option value="left">Follow Left Wall</option>
                </select>
                <button id="wf-toggle-btn"
                    style="background:linear-gradient(145deg,#28a745,#1e7e34);color:white;font-size:16px;font-weight:bold;padding:12px 25px;border:none;border-radius:8px;cursor:pointer;white-space:nowrap;"
                    onclick="toggleWallFollower()">▶ Start</button>
            </div>
            <p style="font-size:13px;color:#888;">⚠️ Manual drive is disabled while autonomous mode is active.</p>
        </div>

        <!-- GREETER FSM SECTION -->
        <div class="tts-section" style="border-left:4px solid #764ba2;">
            <h2 style="border-bottom-color:#764ba2;">👋 Autonomous Greeter</h2>
            <div id="greeter-status" class="status" style="margin-bottom:15px;font-size:14px;">
                🔄 Greeter: Idle
            </div>
            <button id="greeter-toggle-btn"
                style="width:100%;background:linear-gradient(145deg,#764ba2,#5a3780);color:white;font-size:16px;font-weight:bold;padding:15px;border:none;border-radius:8px;cursor:pointer;transition:all 0.2s;margin-bottom:10px;"
                onclick="toggleGreeter()">▶ Start Greeter</button>
            <div style="text-align:center;">
                <span id="greeter-state-badge" class="greeter-state-badge">State: WAITING</span>
            </div>
            <p style="font-size:13px;color:#888;margin-top:10px;">
                ⚠️ Greeter controls wall follower automatically. Stop greeter before using manual controls.
            </p>
        </div>

    </div><!-- end .container -->
    
    <script>
        const API_URL    = '/api/command';
        const STATUS_URL = '/api/status';
        
        const keysPressed = new Set();
        let joystickActive = false;
        let joystickInterval = null;
        
        // ── ROBOT STATUS ──────────────────────────────────────────
        async function checkStatus() {
            try {
                const response = await fetch(STATUS_URL);
                const data = await response.json();
                const statusDiv = document.getElementById('status');
                if (data.robot_initialized) {
                    statusDiv.className = 'status connected';
                    statusDiv.textContent = '✅ Robot Connected - Keyboard & Joystick Active';
                } else {
                    statusDiv.className = 'status error';
                    statusDiv.textContent = '❌ Robot Not Initialized';
                }
            } catch (error) {
                const statusDiv = document.getElementById('status');
                statusDiv.className = 'status error';
                statusDiv.textContent = '❌ Cannot connect to server';
            }
        }
        
        // ── COMMAND ───────────────────────────────────────────────
        async function sendCommand(action, value = null) {
            try {
                const payload = { action };
                if (value !== null) payload.value = value;
                const response = await fetch(API_URL, {
                    method: 'POST',
                    headers: { 'Content-Type': 'application/json' },
                    body: JSON.stringify(payload)
                });
                const data = await response.json();
                if (!data.success) console.error('Command failed:', data.error);
            } catch (error) {
                console.error('Error sending command:', error);
            }
        }
        
        async function sendServoCommand(channel, value) {
            sendCommand('set_servo', { channel, value });
        }
        
        function emergencyStop() {
            sendCommand('emergency_stop');
            keysPressed.clear();
            updateButtonStates();
        }
        
        function resetToNeutral() {
            sendCommand('emergency_stop');
            keysPressed.clear();
            updateButtonStates();
        }
        
        // ── KEYBOARD ──────────────────────────────────────────────
        function setupKeyboard() {
            document.addEventListener('keydown', handleKeyDown);
            document.addEventListener('keyup', handleKeyUp);
            document.querySelectorAll('.key-button').forEach(button => {
                button.addEventListener('mousedown', () => {
                    const key = button.dataset.key;
                    if (key) handleKeyAction(key, true);
                });
                button.addEventListener('mouseup', () => {
                    const key = button.dataset.key;
                    if (key) handleKeyAction(key, false);
                });
                button.addEventListener('mouseleave', () => {
                    const key = button.dataset.key;
                    if (key && keysPressed.has(key)) handleKeyAction(key, false);
                });
            });
        }
        
        function handleKeyDown(e) {
            if (e.repeat) return;
            handleKeyAction(e.key.toLowerCase(), true);
        }
        
        function handleKeyUp(e) {
            handleKeyAction(e.key.toLowerCase(), false);
        }
        
        function handleKeyAction(key, isPressed) {
            if (isPressed) {
                keysPressed.add(key);
                if      (key === 'w') sendCommand('drive', { left: 8000, right: 4000 });
                else if (key === 'a') sendCommand('drive', { left: 8000, right: 8000 });
                else if (key === 'd') sendCommand('drive', { left: 4000, right: 4000 });
                else if (key === 'q') sendServoCommand(2, 4000);
                else if (key === 'e') sendServoCommand(2, 8000);
                else if (key === '8') sendServoCommand(3, 8000);
                else if (key === '2') sendServoCommand(3, 4000);
                else if (key === '4') sendServoCommand(4, 4000);
                else if (key === '6') sendServoCommand(4, 8000);
                else if (key === ' ') emergencyStop();
                else if (key === 'r') resetToNeutral();
            } else {
                keysPressed.delete(key);
                if (['w','s','a','d'].includes(key))   sendCommand('drive', { left: 6000, right: 6000 });
                else if (['q','e'].includes(key))       sendServoCommand(2, 6000);
                else if (['8','2'].includes(key))       sendServoCommand(3, 6000);
                else if (['4','6'].includes(key))       sendServoCommand(4, 6000);
            }
            updateButtonStates();
        }
        
        function updateButtonStates() {
            document.querySelectorAll('.key-button').forEach(button => {
                const key = button.dataset.key;
                if (key && keysPressed.has(key)) button.classList.add('pressed');
                else button.classList.remove('pressed');
            });
        }
        
        // ── JOYSTICK ──────────────────────────────────────────────
        function setupJoystick() {
            const joystick = document.getElementById('joystick');
            const base = joystick.parentElement;
            const info = document.getElementById('joystick-info');
            let isDragging = false;
            let baseRect = null;
            
            joystick.addEventListener('mousedown', startDrag);
            joystick.addEventListener('touchstart', startDrag);
            
            function startDrag(e) {
                e.preventDefault();
                isDragging = true;
                baseRect = base.getBoundingClientRect();
                joystickActive = true;
                document.addEventListener('mousemove', drag);
                document.addEventListener('mouseup', stopDrag);
                document.addEventListener('touchmove', drag);
                document.addEventListener('touchend', stopDrag);
                joystickInterval = setInterval(updateJoystickCommand, 100);
            }
            
            function drag(e) {
                if (!isDragging) return;
                const touch = e.touches ? e.touches[0] : e;
                const centerX = baseRect.left + baseRect.width / 2;
                const centerY = baseRect.top + baseRect.height / 2;
                let deltaX = touch.clientX - centerX;
                let deltaY = touch.clientY - centerY;
                const distance = Math.sqrt(deltaX * deltaX + deltaY * deltaY);
                const maxDistance = 60;
                if (distance > maxDistance) {
                    const angle = Math.atan2(deltaY, deltaX);
                    deltaX = Math.cos(angle) * maxDistance;
                    deltaY = Math.sin(angle) * maxDistance;
                }
                joystick.style.left = (60 + deltaX) + 'px';
                joystick.style.top  = (60 + deltaY) + 'px';
                updateJoystickInfo(deltaX, deltaY);
            }
            
            function stopDrag() {
                isDragging = false;
                joystickActive = false;
                document.removeEventListener('mousemove', drag);
                document.removeEventListener('mouseup', stopDrag);
                document.removeEventListener('touchmove', drag);
                document.removeEventListener('touchend', stopDrag);
                if (joystickInterval) { clearInterval(joystickInterval); joystickInterval = null; }
                joystick.style.left = '60px';
                joystick.style.top  = '60px';
                info.textContent = 'Center (Stop)';
                sendCommand('drive', { left: 6000, right: 6000 });
            }
            
            function updateJoystickInfo(deltaX, deltaY) {
                const threshold = 20;
                let direction = '';
                if (deltaY < -threshold) direction = 'Forward';
                else if (deltaY > threshold) direction = 'Backward';
                if (deltaX < -threshold) direction = direction ? direction + ' Left' : 'Left';
                else if (deltaX > threshold) direction = direction ? direction + ' Right' : 'Right';
                if (!direction) direction = 'Center';
                info.textContent = direction;
            }
            
            function updateJoystickCommand() {
                if (!joystickActive) return;
                const rect = joystick.getBoundingClientRect();
                const bRect = base.getBoundingClientRect();
                const deltaX = (rect.left + rect.width / 2)  - (bRect.left + bRect.width / 2);
                const deltaY = (rect.top  + rect.height / 2) - (bRect.top  + bRect.height / 2);
                const forwardSpeed = -deltaY;
                const turnSpeed    = deltaX;
                let leftSpeed  = Math.max(5000, Math.min(7000, Math.round(6000 + (forwardSpeed * 16.67) + (turnSpeed * 16.67))));
                let rightSpeed = Math.max(5000, Math.min(7000, Math.round(6000 - (forwardSpeed * 16.67) + (turnSpeed * 16.67))));
                sendCommand('drive', { left: leftSpeed, right: rightSpeed });
            }
        }
        
        // ── TTS ───────────────────────────────────────────────────
        const catchphrases = [
            "Greetings human! I am your robot assistant!",
            "Affirmative. Mission accepted!",
            "Warning! Obstacle detected ahead!",
            "Systems operational. Ready for commands!"
        ];
        
        function speakCatchphrase() {
            speakText(catchphrases[Math.floor(Math.random() * catchphrases.length)]);
        }
        
        function speakCustomText() {
            const textInput = document.getElementById('customText');
            const text = textInput.value.trim();
            if (text) { speakText(text); textInput.value = ''; }
            else alert('Please enter some text first!');
        }
        
        function speakText(text) {
            sendCommand('speak', { text });
        }
        
        // ── DIALOG ────────────────────────────────────────────────
        const DIALOG_URL = '/api/dialog';

        async function sendDialog() {
            const inputBox = document.getElementById('dialogInput');
            const text = inputBox.value.trim();
            if (!text) { alert("Please type something first!"); return; }
            try {
                const response = await fetch(DIALOG_URL, {
                    method: 'POST',
                    headers: { 'Content-Type': 'application/json' },
                    body: JSON.stringify({ text })
                });
                const data = await response.json();
                if (data.success) {
                    document.getElementById('dialogText').textContent = data.text;
                    console.log("Dialog state:", data.state);
                    console.log("Scope level:", data.scope_level);
                    console.log("Actions triggered:", data.actions);
                } else {
                    document.getElementById('dialogText').textContent = "Error: " + data.error;
                }
            } catch (error) {
                document.getElementById('dialogText').textContent = "Server error.";
                console.error(error);
            }
            inputBox.value = "";
        }

        // ── LIDAR STATUS ──────────────────────────────────────────
        async function checkLidarStatus() {
            const el = document.getElementById('lidar-status');
            try {
                const r = await fetch('/api/lidar_status');
                const d = await r.json();
                if (!d.success) { el.className='status error'; el.textContent='🔴 LIDAR: Not connected'; return; }
                const f = d.front_blocked, bk = d.rear_blocked;
                if (f && bk)  { el.className='status error';     el.textContent='⛔ LIDAR: FRONT + REAR BLOCKED'; }
                else if (f)   { el.className='status error';     el.textContent='⛔ LIDAR: FRONT BLOCKED'; }
                else if (bk)  { el.className='status error';     el.textContent='⛔ LIDAR: REAR BLOCKED'; }
                else          { el.className='status connected'; el.textContent='✅ LIDAR: Connected — Path clear'; }
            } catch(e) { el.className='status error'; el.textContent='🔴 LIDAR: Not connected'; }
        }

        // ── WALL FOLLOWER ─────────────────────────────────────────
        let wfActive = false;

        async function toggleWallFollower() {
            const side   = document.getElementById('wf-side').value;
            const action = wfActive ? 'stop' : 'start';
            try {
                const resp = await fetch('/api/wall_follower', {
                    method: 'POST',
                    headers: { 'Content-Type': 'application/json' },
                    body: JSON.stringify({ action, side })
                });
                const d = await resp.json();
                if (d.success) { wfActive = (action === 'start'); updateWfUI(wfActive ? 'FOLLOWING' : 'IDLE'); }
                else alert('Wall follower error: ' + (d.error || 'unknown'));
            } catch(e) { console.error(e); }
        }

        function updateWfUI(state) {
            const btn    = document.getElementById('wf-toggle-btn');
            const status = document.getElementById('wf-status');
            const sel    = document.getElementById('wf-side');
            if (wfActive) {
                btn.textContent = '■ Stop';
                btn.style.background = 'linear-gradient(145deg,#dc3545,#bd2130)';
                sel.disabled = true;
                status.className = 'status connected';
                status.textContent = '🤖 ACTIVE — state: ' + (state || 'FOLLOWING');
            } else {
                btn.textContent = '▶ Start';
                btn.style.background = 'linear-gradient(145deg,#28a745,#1e7e34)';
                sel.disabled = false;
                status.className = 'status';
                status.textContent = '🔄 Wall follower: Idle';
            }
        }

        // ── GREETER FSM ───────────────────────────────────────────
        let greeterActive = false;

        async function toggleGreeter() {
            const action = greeterActive ? 'stop' : 'start';
            try {
                const resp = await fetch('/api/greeter', {
                    method: 'POST',
                    headers: { 'Content-Type': 'application/json' },
                    body: JSON.stringify({ action })
                });
                const d = await resp.json();
                if (d.success) {
                    greeterActive = (action === 'start');
                    updateGreeterUI(d.state);
                } else {
                    alert('Greeter error: ' + (d.error || 'unknown'));
                }
            } catch(e) { console.error(e); }
        }

        function updateGreeterUI(state) {
            const btn    = document.getElementById('greeter-toggle-btn');
            const status = document.getElementById('greeter-status');
            const badge  = document.getElementById('greeter-state-badge');

            badge.textContent = 'State: ' + (state || 'WAITING');

            if (greeterActive) {
                btn.textContent = '■ Stop Greeter';
                btn.style.background = 'linear-gradient(145deg,#dc3545,#bd2130)';
                status.className = 'status connected';
                status.textContent = '🟢 Greeter ACTIVE — ' + (state || 'WAITING');
            } else {
                btn.textContent = '▶ Start Greeter';
                btn.style.background = 'linear-gradient(145deg,#764ba2,#5a3780)';
                status.className = 'status';
                status.textContent = '🔄 Greeter: Idle';
                badge.textContent = 'State: WAITING';
            }
        }

        // ── INIT ──────────────────────────────────────────────────
        window.onload = function() {
            checkStatus();
            setupJoystick();
            setupKeyboard();
            checkLidarStatus();

            setInterval(checkLidarStatus, 1000);

            // Wall follower polling
            setInterval(async () => {
                try {
                    const r = await fetch('/api/wall_follower_status');
                    const d = await r.json();
                    if (d.active !== wfActive) { wfActive = d.active; updateWfUI(d.state); }
                    else if (d.active) {
                        document.getElementById('wf-status').textContent =
                            '🤖 ACTIVE — ' + d.state + ' (' + d.side + ' wall)';
                    }
                } catch(e) {}
            }, 2000);

            // Greeter polling
            setInterval(async () => {
                try {
                    const r = await fetch('/api/greeter_status');
                    const d = await r.json();
                    if (d.active !== greeterActive) {
                        greeterActive = d.active;
                        updateGreeterUI(d.state);
                    } else if (d.active) {
                        document.getElementById('greeter-status').textContent =
                            '🟢 Greeter ACTIVE — ' + d.state;
                        document.getElementById('greeter-state-badge').textContent =
                            'State: ' + d.state;
                    }
                } catch(e) {}
            }, 2000);
        };
    </script>
</body>
</html>"""

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

def init_robot(seed=None):
    """Initialize robot controller with error handling."""
    global robot, engine, action_runner, lidar, wall_follower, greeter

    try:
        robot = RobotController()
        action_runner = ActionRunner(robot)
        if seed is not None:
            random.seed(seed)
        engine = DialogEngine("testDialogFileForPractice.txt")
        logger.info("Robot Controller and Dialog Engine initialized successfully")
    except Exception as e:
        logger.error(f"Failed to initialize robot: {e}")
        return False

    try:
        lidar = LidarSafety()
        lidar.start()
        logger.info("LIDAR initialized successfully")
    except Exception as e:
        logger.error(f"Failed to initialize LIDAR: {e} — running WITHOUT safety stops")
        lidar = None

    try:
        wall_follower = WallFollower(robot, lidar_safety=lidar)
        logger.info("WallFollower initialized (idle)")
    except Exception as e:
        logger.error(f"Failed to initialize WallFollower: {e}")
        wall_follower = None

    try:
        from greeter_fsm import GreeterFSM
        from speech_recognizer import SpeechRecognizer
        stt = SpeechRecognizer(device_name='BTS0011')
        stt.calibrate()
        greeter = GreeterFSM(robot, lidar, wall_follower, stt)
        logger.info("GreeterFSM initialized")
    except Exception as e:
        logger.error(f"Failed to initialize Greeter: {e} — greeter unavailable")
        greeter = None

    return True

@app.route('/')
def index():
    return Response(h, mimetype='text/html')

@app.route('/api/command', methods=['POST'])
def command():
    if robot is None:
        return jsonify({'success': False, 'error': 'Robot not initialized'}), 500
    try:
        data   = request.get_json()
        action = data.get('action')
        value  = data.get('value')
        logger.info(f"Received command: {action}, value: {value}")

        if action == 'drive':
            if not isinstance(value, dict) or 'left' not in value or 'right' not in value:
                return jsonify({'success': False, 'error': 'drive requires value with left and right'}), 400
            left_speed  = value['left']
            right_speed = value['right']

            if wall_follower is not None and wall_follower.active:
                return jsonify({'success': False,
                    'error': 'Autonomous wall-following is active. Stop it first.'}), 409

            if greeter is not None and greeter.active:
                return jsonify({'success': False,
                    'error': 'Greeter is active. Stop it first.'}), 409

            # LIDAR safety
            if lidar is not None:
                NEUTRAL     = 6000
                is_forward  = left_speed > NEUTRAL and right_speed < NEUTRAL
                is_backward = left_speed < NEUTRAL and right_speed > NEUTRAL
                if is_forward and lidar.front_blocked:
                    robot.stop_wheels()
                    print("[SAFETY] Forward BLOCKED — obstacle in front zone")
                    logger.warning("[SAFETY] Forward BLOCKED — obstacle in front zone")
                    return jsonify({'success': True, 'action': action,
                        'blocked': 'front_blocked',
                        'message': 'Motion blocked by LIDAR: front_blocked'})
                elif is_backward and lidar.rear_blocked:
                    robot.stop_wheels()
                    print("[SAFETY] Backward BLOCKED — obstacle in rear zone")
                    logger.warning("[SAFETY] Backward BLOCKED — obstacle in rear zone")
                    return jsonify({'success': True, 'action': action,
                        'blocked': 'rear_blocked',
                        'message': 'Motion blocked by LIDAR: rear_blocked'})

            robot.drive(left_speed, right_speed)

        elif action == 'set_servo':
            if not isinstance(value, dict) or 'channel' not in value or 'value' not in value:
                return jsonify({'success': False, 'error': 'set_servo requires value with channel and value'}), 400
            robot._set_servo(value['channel'], value['value'])

        elif action == 'forward':
            robot.forward(value if value else 8000)
        elif action == 'backward':
            robot.backward(value if value else 4000)
        elif action == 'turn_left':
            robot.turn_left(value if value else 8000)
        elif action == 'turn_right':
            robot.turn_right(value if value else 4000)
        elif action == 'stop':
            robot.stop_wheels()
        elif action == 'head_tilt':
            if value is None:
                return jsonify({'success': False, 'error': 'value required for head_tilt'}), 400
            robot.head_tilt(value)
        elif action == 'head_pan':
            if value is None:
                return jsonify({'success': False, 'error': 'value required for head_pan'}), 400
            robot.head_pan(value)
        elif action == 'head_center':
            robot.head_center()
        elif action == 'waist_rotate':
            if value is None:
                return jsonify({'success': False, 'error': 'value required for waist_rotate'}), 400
            robot.waist_rotate(value)
        elif action == 'waist_center':
            robot.waist_center()
        elif action == 'center_all':
            robot.head_center()
            robot.waist_center()
        elif action == 'emergency_stop':
            robot.stop_all()
            action_runner.interrupt()
            if greeter is not None and greeter.active:
                greeter.stop()
        elif action == 'speak':
            if not isinstance(value, dict) or 'text' not in value:
                return jsonify({'success': False, 'error': 'speak requires value with text'}), 400
            success = robot.speak(value['text'], blocking=False)
            if not success:
                return jsonify({'success': False, 'error': 'TTS not available'}), 500
        else:
            return jsonify({'success': False, 'error': f'Unknown action: {action}'}), 400

        return jsonify({'success': True, 'action': action})

    except Exception as e:
        logger.error(f"Error executing command: {e}")
        return jsonify({'success': False, 'error': str(e)}), 500


@app.route('/api/dialog', methods=['POST'])
def dialog():
    if robot is None or engine is None:
        return jsonify({'success': False, 'error': 'System not initialized'}), 500
    try:
        data      = request.get_json()
        user_text = data.get("text", "")
        if not user_text:
            return jsonify({'success': False, 'error': 'No text provided'}), 400
        if user_text.lower() in ["stop", "cancel", "reset", "quit"]:
            action_runner.interrupt()
            engine.reset_to_idle("global interrupt")
            return jsonify({'success': True, 'text': "Stopped.", 'actions': []})
        result = engine.process_input(user_text)
        action_runner.enqueue_actions(result["actions"])
        return jsonify({
            'success': True,
            'text':        result["text"],
            'actions':     result["actions"],
            'state':       result["state"],
            'scope_level': result["scope_level"]
        })
    except Exception as e:
        logger.error(f"Dialog error: {e}")
        return jsonify({'success': False, 'error': str(e)}), 500


@app.route('/api/status', methods=['GET'])
def status():
    return jsonify({
        'success': True,
        'robot_initialized': robot is not None,
        'limits': RobotController.LIMITS if robot else None
    })


@app.route('/api/lidar_status', methods=['GET'])
def lidar_status():
    if lidar is None:
        return jsonify({'success': False, 'error': 'LIDAR not initialized'}), 500
    return jsonify({'success': True, **lidar.get_status()})


@app.route('/api/wall_follower', methods=['POST'])
def wall_follower_control():
    if robot is None or wall_follower is None:
        return jsonify({'success': False, 'error': 'System not initialized'}), 500
    data   = request.get_json() or {}
    action = data.get('action', 'stop')
    side   = data.get('side', 'right')
    if action == 'start':
        if wall_follower.active:
            return jsonify({'success': False, 'error': 'Already running'}), 400
        wall_follower.start(side=side)
        return jsonify({'success': True, 'state': 'started', 'side': side})
    elif action == 'stop':
        wall_follower.stop()
        return jsonify({'success': True, 'state': 'stopped'})
    return jsonify({'success': False, 'error': f'Unknown action: {action}'}), 400


@app.route('/api/wall_follower_status', methods=['GET'])
def wall_follower_status():
    if wall_follower is None:
        return jsonify({'active': False, 'state': 'IDLE', 'side': 'right'})
    return jsonify({'active': wall_follower.active,
                    'state':  wall_follower.state,
                    'side':   wall_follower.side})


@app.route('/api/greeter', methods=['POST'])
def greeter_control():
    if greeter is None:
        return jsonify({'success': False, 'error': 'Greeter not initialized'}), 500
    data   = request.get_json() or {}
    action = data.get('action', 'stop')
    if action == 'start':
        if greeter.active:
            return jsonify({'success': False, 'error': 'Already running'}), 400
        greeter.start()
        return jsonify({'success': True, 'state': greeter.state})
    elif action == 'stop':
        greeter.stop()
        return jsonify({'success': True, 'state': 'WAITING'})
    return jsonify({'success': False, 'error': f'Unknown action: {action}'}), 400


@app.route('/api/greeter_status', methods=['GET'])
def greeter_status():
    if greeter is None:
        return jsonify({'active': False, 'state': 'WAITING'})
    return jsonify({'active': greeter.active, 'state': greeter.state})


def cleanup():
    global robot, lidar, wall_follower, greeter
    if greeter and greeter.active:
        logger.info("Stopping greeter...")
        greeter.stop()
        greeter = None
    if wall_follower and wall_follower.active:
        logger.info("Stopping wall follower...")
        wall_follower.stop()
        wall_follower = None
    if lidar:
        logger.info("Stopping LIDAR...")
        lidar.stop()
        lidar = None
    if robot:
        logger.info("Shutting down robot controller...")
        robot.close()
        robot = None

import atexit
atexit.register(cleanup)

if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument("--seed", type=int, help="Deterministic random seed")
    args, _ = parser.parse_known_args()

    if not init_robot(seed=args.seed):
        logger.warning("Starting server without robot controller - commands will fail")

    app.run(host='0.0.0.0', port=5000, debug=True, use_reloader=False)
