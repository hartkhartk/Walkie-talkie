#!/usr/bin/env python3
"""
Walkie-Talkie Simulator
סימולטור מכשיר קשר מתקדם

הפעלה:
    python main.py

מקשים:
    0-9     - ספרות
    Enter   - ירוק (אישור/חיבור)
    Esc     - אדום (ביטול/חזרה)
    Up      - מעל הירוק (למעלה)
    Down    - מעל האדום (למטה)
    Space   - רב-פעולות (לחיצה קצרה, החזק ליצירת תדר)
    R       - הקלטה
    V       - מתג נראות
    +/-     - ווליום
    
כפתור PTT משולב:
    M       - מעבר בין מצבי המתג (ALWAYS/PTT/MUTED)
    P       - לחיצת PTT (פעיל רק במצב PTT)

גלגלת 15 מצבים (Quick Dial):
    [       - סיבוב שמאלה
    ]       - סיבוב ימינה
    S       - שמור חיבור נוכחי למיקום
    C       - התחבר למיקום הנוכחי
    Del     - מחק מיקום
    
    או: גלגלת עכבר על הגלגלת + לחיצה על מיקום
"""

import pygame
import sys
import random
import string
import time
from dataclasses import dataclass, field
from enum import Enum, auto
from typing import List, Optional, Callable

# =============================================================================
# Constants
# =============================================================================

WINDOW_WIDTH = 480
WINDOW_HEIGHT = 640
FPS = 30

# Colors - Military/Tactical Theme
COLOR_BG = (28, 32, 38)
COLOR_DEVICE_BODY = (45, 52, 60)
COLOR_DEVICE_EDGE = (35, 40, 48)
COLOR_SCREEN_BG = (15, 20, 25)
COLOR_SCREEN_PIXEL_ON = (0, 255, 136)  # Bright green
COLOR_SCREEN_PIXEL_OFF = (20, 35, 30)
COLOR_BUTTON = (55, 62, 70)
COLOR_BUTTON_PRESSED = (75, 82, 90)
COLOR_BUTTON_GREEN = (40, 160, 80)
COLOR_BUTTON_RED = (180, 50, 50)
COLOR_BUTTON_HIGHLIGHT = (100, 110, 120)
COLOR_TEXT = (200, 210, 220)
COLOR_TEXT_DIM = (120, 130, 140)
COLOR_LED_ON = (255, 80, 80)
COLOR_LED_OFF = (60, 30, 30)
COLOR_SWITCH_BG = (35, 40, 48)
COLOR_SWITCH_KNOB = (80, 90, 100)
COLOR_DIAL_BG = (40, 45, 52)
COLOR_DIAL_MARKER = (180, 190, 200)

# Display dimensions (128x64 scaled)
DISPLAY_WIDTH = 128
DISPLAY_HEIGHT = 64
DISPLAY_SCALE = 2
DISPLAY_X = (WINDOW_WIDTH - DISPLAY_WIDTH * DISPLAY_SCALE) // 2
DISPLAY_Y = 60

# Button positions
BUTTON_SIZE = 40
BUTTON_SPACING = 50

# =============================================================================
# Enums (matching C code)
# =============================================================================

class ButtonId(Enum):
    BTN_0 = 0
    BTN_1 = 1
    BTN_2 = 2
    BTN_3 = 3
    BTN_4 = 4
    BTN_5 = 5
    BTN_6 = 6
    BTN_7 = 7
    BTN_8 = 8
    BTN_9 = 9
    BTN_GREEN = 10
    BTN_RED = 11
    BTN_ABOVE_GREEN = 12
    BTN_ABOVE_RED = 13
    BTN_MULTI = 14
    BTN_RECORD = 15
    BTN_PTT = 16

class ButtonEvent(Enum):
    NONE = 0
    PRESS = 1
    RELEASE = 2
    LONG_PRESS = 3

class TalkMode(Enum):
    ALWAYS = 0
    PTT = 1
    MUTED = 2

class Visibility(Enum):
    VISIBLE = 0
    HIDDEN = 1

class DeviceState(Enum):
    IDLE = auto()
    IN_CALL = auto()
    IN_FREQUENCY = auto()
    INPUT_CODE = auto()
    SCANNING = auto()
    SCAN_RESULTS = auto()
    SAVED_LIST = auto()
    INVITE_MENU = auto()
    FREQ_CREATE_TYPE = auto()
    FREQ_CREATE_PROTECT = auto()
    FREQ_CREATE_PASSWORD = auto()
    WAITING_RESPONSE = auto()
    INCOMING_REQUEST = auto()
    PASSWORD_ENTRY = auto()
    MESSAGE = auto()

class FreqType(Enum):
    VISIBLE = 1
    HIDDEN = 2

class FreqProtection(Enum):
    NONE = 1
    PASSWORD = 2
    APPROVAL = 3
    BOTH = 4

# =============================================================================
# Data Classes
# =============================================================================

@dataclass
class SavedCode:
    is_frequency: bool
    code: str
    name: str

@dataclass
class ScanResult:
    is_frequency: bool
    code: str
    name: str = ""
    member_count: int = 0
    signal: int = 0

@dataclass
class DialSlot:
    """Slot in the 15-position quick-dial"""
    is_empty: bool = True
    is_frequency: bool = False
    code: str = ""
    name: str = ""
    is_connected: bool = False  # Currently connected to this slot

@dataclass
class DeviceContext:
    device_id: str = ""
    current_state: DeviceState = DeviceState.IDLE
    previous_state: DeviceState = DeviceState.IDLE
    
    input_buffer: str = ""
    
    is_connected: bool = False
    is_muted: bool = False
    connected_to_frequency: bool = False
    connection_id: str = ""
    connection_name: str = ""
    is_admin: bool = False
    member_count: int = 0
    
    scan_results: List[ScanResult] = field(default_factory=list)
    scan_selected: int = 0
    
    saved_codes: List[SavedCode] = field(default_factory=list)
    saved_selected: int = 0
    
    battery_level: int = 100
    signal_strength: int = 75
    is_recording: bool = False
    is_visible: bool = True
    talk_mode: TalkMode = TalkMode.PTT
    volume: int = 50
    mode_dial: int = 0  # Current position (0-14)
    
    # Quick-dial slots (15 positions for fast switching)
    dial_slots: List[DialSlot] = field(default_factory=lambda: [DialSlot() for _ in range(15)])
    
    state_enter_time: float = 0
    
    new_freq_type: FreqType = FreqType.VISIBLE
    new_freq_protection: FreqProtection = FreqProtection.NONE
    temp_password: str = ""
    
    message_title: str = ""
    message_text: str = ""
    message_timeout: float = 0

# =============================================================================
# Display Buffer (simulated 128x64 monochrome)
# =============================================================================

class DisplayBuffer:
    def __init__(self):
        self.width = DISPLAY_WIDTH
        self.height = DISPLAY_HEIGHT
        self.buffer = [[False] * DISPLAY_WIDTH for _ in range(DISPLAY_HEIGHT)]
    
    def clear(self):
        for y in range(self.height):
            for x in range(self.width):
                self.buffer[y][x] = False
    
    def set_pixel(self, x: int, y: int, on: bool = True):
        if 0 <= x < self.width and 0 <= y < self.height:
            self.buffer[y][x] = on
    
    def get_pixel(self, x: int, y: int) -> bool:
        if 0 <= x < self.width and 0 <= y < self.height:
            return self.buffer[y][x]
        return False
    
    def draw_char(self, x: int, y: int, char: str, inverted: bool = False):
        """Draw a simple 5x7 character"""
        # Simplified font - just draw a rectangle for now
        # In real implementation, this would use a font lookup table
        font_data = self._get_char_data(char)
        for row in range(7):
            for col in range(5):
                if font_data[row] & (1 << (4 - col)):
                    px = x + col
                    py = y + row
                    self.set_pixel(px, py, not inverted)
                elif inverted:
                    self.set_pixel(x + col, y + row, True)
    
    def _get_char_data(self, char: str) -> List[int]:
        """Get 5x7 font data for a character"""
        # Basic ASCII font subset
        fonts = {
            ' ': [0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00],
            '0': [0x0E, 0x11, 0x13, 0x15, 0x19, 0x11, 0x0E],
            '1': [0x04, 0x0C, 0x04, 0x04, 0x04, 0x04, 0x0E],
            '2': [0x0E, 0x11, 0x01, 0x06, 0x08, 0x10, 0x1F],
            '3': [0x0E, 0x11, 0x01, 0x06, 0x01, 0x11, 0x0E],
            '4': [0x02, 0x06, 0x0A, 0x12, 0x1F, 0x02, 0x02],
            '5': [0x1F, 0x10, 0x1E, 0x01, 0x01, 0x11, 0x0E],
            '6': [0x06, 0x08, 0x10, 0x1E, 0x11, 0x11, 0x0E],
            '7': [0x1F, 0x01, 0x02, 0x04, 0x08, 0x08, 0x08],
            '8': [0x0E, 0x11, 0x11, 0x0E, 0x11, 0x11, 0x0E],
            '9': [0x0E, 0x11, 0x11, 0x0F, 0x01, 0x02, 0x0C],
            'A': [0x0E, 0x11, 0x11, 0x1F, 0x11, 0x11, 0x11],
            'B': [0x1E, 0x11, 0x11, 0x1E, 0x11, 0x11, 0x1E],
            'C': [0x0E, 0x11, 0x10, 0x10, 0x10, 0x11, 0x0E],
            'D': [0x1E, 0x11, 0x11, 0x11, 0x11, 0x11, 0x1E],
            'E': [0x1F, 0x10, 0x10, 0x1E, 0x10, 0x10, 0x1F],
            'F': [0x1F, 0x10, 0x10, 0x1E, 0x10, 0x10, 0x10],
            'G': [0x0E, 0x11, 0x10, 0x17, 0x11, 0x11, 0x0E],
            'H': [0x11, 0x11, 0x11, 0x1F, 0x11, 0x11, 0x11],
            'I': [0x0E, 0x04, 0x04, 0x04, 0x04, 0x04, 0x0E],
            'J': [0x07, 0x02, 0x02, 0x02, 0x02, 0x12, 0x0C],
            'K': [0x11, 0x12, 0x14, 0x18, 0x14, 0x12, 0x11],
            'L': [0x10, 0x10, 0x10, 0x10, 0x10, 0x10, 0x1F],
            'M': [0x11, 0x1B, 0x15, 0x15, 0x11, 0x11, 0x11],
            'N': [0x11, 0x19, 0x15, 0x13, 0x11, 0x11, 0x11],
            'O': [0x0E, 0x11, 0x11, 0x11, 0x11, 0x11, 0x0E],
            'P': [0x1E, 0x11, 0x11, 0x1E, 0x10, 0x10, 0x10],
            'Q': [0x0E, 0x11, 0x11, 0x11, 0x15, 0x12, 0x0D],
            'R': [0x1E, 0x11, 0x11, 0x1E, 0x14, 0x12, 0x11],
            'S': [0x0E, 0x11, 0x10, 0x0E, 0x01, 0x11, 0x0E],
            'T': [0x1F, 0x04, 0x04, 0x04, 0x04, 0x04, 0x04],
            'U': [0x11, 0x11, 0x11, 0x11, 0x11, 0x11, 0x0E],
            'V': [0x11, 0x11, 0x11, 0x11, 0x0A, 0x0A, 0x04],
            'W': [0x11, 0x11, 0x11, 0x15, 0x15, 0x1B, 0x11],
            'X': [0x11, 0x11, 0x0A, 0x04, 0x0A, 0x11, 0x11],
            'Y': [0x11, 0x11, 0x0A, 0x04, 0x04, 0x04, 0x04],
            'Z': [0x1F, 0x01, 0x02, 0x04, 0x08, 0x10, 0x1F],
            ':': [0x00, 0x04, 0x04, 0x00, 0x04, 0x04, 0x00],
            '-': [0x00, 0x00, 0x00, 0x1F, 0x00, 0x00, 0x00],
            '+': [0x00, 0x04, 0x04, 0x1F, 0x04, 0x04, 0x00],
            '=': [0x00, 0x00, 0x1F, 0x00, 0x1F, 0x00, 0x00],
            '[': [0x0E, 0x08, 0x08, 0x08, 0x08, 0x08, 0x0E],
            ']': [0x0E, 0x02, 0x02, 0x02, 0x02, 0x02, 0x0E],
            '*': [0x00, 0x0A, 0x04, 0x1F, 0x04, 0x0A, 0x00],
            '>': [0x08, 0x04, 0x02, 0x01, 0x02, 0x04, 0x08],
            '<': [0x02, 0x04, 0x08, 0x10, 0x08, 0x04, 0x02],
            '_': [0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x1F],
        }
        return fonts.get(char.upper(), fonts[' '])
    
    def draw_text(self, x: int, y: int, text: str, inverted: bool = False):
        """Draw text string"""
        for i, char in enumerate(text):
            self.draw_char(x + i * 6, y, char, inverted)
    
    def draw_text_centered(self, y: int, text: str, inverted: bool = False):
        """Draw centered text"""
        x = (self.width - len(text) * 6) // 2
        self.draw_text(x, y, text, inverted)
    
    def draw_rect(self, x: int, y: int, w: int, h: int, filled: bool = False):
        """Draw rectangle"""
        if filled:
            for py in range(y, y + h):
                for px in range(x, x + w):
                    self.set_pixel(px, py)
        else:
            for px in range(x, x + w):
                self.set_pixel(px, y)
                self.set_pixel(px, y + h - 1)
            for py in range(y, y + h):
                self.set_pixel(x, py)
                self.set_pixel(x + w - 1, py)
    
    def draw_line(self, x1: int, y1: int, x2: int, y2: int):
        """Draw line using Bresenham's algorithm"""
        dx = abs(x2 - x1)
        dy = abs(y2 - y1)
        sx = 1 if x1 < x2 else -1
        sy = 1 if y1 < y2 else -1
        err = dx - dy
        
        while True:
            self.set_pixel(x1, y1)
            if x1 == x2 and y1 == y2:
                break
            e2 = 2 * err
            if e2 > -dy:
                err -= dy
                x1 += sx
            if e2 < dx:
                err += dx
                y1 += sy
    
    def draw_progress_bar(self, x: int, y: int, w: int, progress: int):
        """Draw progress bar"""
        self.draw_rect(x, y, w, 6)
        fill_w = ((w - 2) * min(100, max(0, progress))) // 100
        if fill_w > 0:
            self.draw_rect(x + 1, y + 1, fill_w, 4, filled=True)

# =============================================================================
# Device Simulator
# =============================================================================

class WalkieTalkieSimulator:
    def __init__(self):
        pygame.init()
        pygame.display.set_caption("Walkie-Talkie Simulator | מכשיר קשר מתקדם")
        
        self.screen = pygame.display.set_mode((WINDOW_WIDTH, WINDOW_HEIGHT))
        self.clock = pygame.time.Clock()
        self.font = pygame.font.Font(None, 24)
        self.small_font = pygame.font.Font(None, 18)
        
        self.display = DisplayBuffer()
        self.ctx = DeviceContext()
        self._init_device()
        
        self.button_rects = {}
        self.button_states = {btn: False for btn in ButtonId}
        self.long_press_timer = {}
        
        # Additional clickable areas
        self.ptt_mode_rects = {}  # {0: ALW rect, 1: PTT rect, 2: MUT rect}
        self.vis_switch_rect = None
        self.vol_dial_rect = None
        self.mode_dial_rect = None
        self.dial_position_rects = {}  # {0-14: rect for each position}
        
        self.running = True
    
    def _init_device(self):
        """Initialize device context"""
        # Device ID: 8 digits, unique permanently
        self.ctx.device_id = self._generate_device_id()
        self.ctx.state_enter_time = time.time()
        
        # Add some demo saved codes (numbers only)
        self.ctx.saved_codes = [
            SavedCode(False, "12345678", "Alpha"),
            SavedCode(True, "87654321", "Team-1"),
        ]
        
        # Add some demo dial slots (presets)
        self.ctx.dial_slots[0] = DialSlot(is_empty=False, is_frequency=True, 
                                          code="11111111", name="Team-A")
        self.ctx.dial_slots[1] = DialSlot(is_empty=False, is_frequency=True, 
                                          code="22222222", name="Team-B")
        self.ctx.dial_slots[2] = DialSlot(is_empty=False, is_frequency=False, 
                                          code="33333333", name="Base")
        self.ctx.dial_slots[5] = DialSlot(is_empty=False, is_frequency=True, 
                                          code="55555555", name="Emergency")
    
    def _generate_device_id(self) -> str:
        """Generate unique device ID (8 digits, permanent)"""
        return ''.join(random.choices('0123456789', k=8))
    
    def _generate_frequency_id(self) -> str:
        """Generate frequency ID (8 digits, unique only while active)"""
        return ''.join(random.choices('0123456789', k=8))
    
    def set_state(self, new_state: DeviceState):
        """Change device state"""
        self.ctx.previous_state = self.ctx.current_state
        self.ctx.current_state = new_state
        self.ctx.state_enter_time = time.time()
        
        if new_state in [DeviceState.INPUT_CODE, DeviceState.FREQ_CREATE_PASSWORD, 
                         DeviceState.PASSWORD_ENTRY]:
            self.ctx.input_buffer = ""
        
        if new_state == DeviceState.SCANNING:
            self.ctx.scan_results = []
            self.ctx.scan_selected = 0
        elif new_state in [DeviceState.SCAN_RESULTS, DeviceState.SAVED_LIST]:
            self.ctx.scan_selected = 0
            self.ctx.saved_selected = 0
    
    def go_back(self):
        """Return to previous state"""
        self.set_state(self.ctx.previous_state)
    
    def handle_button(self, btn: ButtonId, event: ButtonEvent):
        """Handle button press/release"""
        ctx = self.ctx
        state = ctx.current_state
        
        if event == ButtonEvent.PRESS:
            # Handle digit input
            if btn.value <= ButtonId.BTN_9.value:
                if state in [DeviceState.IDLE, DeviceState.INPUT_CODE,
                            DeviceState.FREQ_CREATE_PASSWORD, DeviceState.PASSWORD_ENTRY]:
                    if len(ctx.input_buffer) < 8:
                        ctx.input_buffer += str(btn.value)
                return
            
            # State-specific handling
            if state == DeviceState.IDLE:
                self._handle_idle_button(btn)
            elif state == DeviceState.IN_CALL:
                self._handle_in_call_button(btn)
            elif state == DeviceState.IN_FREQUENCY:
                self._handle_in_frequency_button(btn)
            elif state == DeviceState.SCANNING:
                if btn == ButtonId.BTN_RED:
                    self.set_state(DeviceState.IDLE)
            elif state == DeviceState.SCAN_RESULTS:
                self._handle_scan_results_button(btn)
            elif state == DeviceState.SAVED_LIST:
                self._handle_saved_list_button(btn)
            elif state == DeviceState.FREQ_CREATE_TYPE:
                self._handle_freq_type_button(btn)
            elif state == DeviceState.FREQ_CREATE_PROTECT:
                self._handle_freq_protect_button(btn)
            elif state in [DeviceState.FREQ_CREATE_PASSWORD, DeviceState.PASSWORD_ENTRY]:
                self._handle_password_button(btn)
            elif state == DeviceState.INPUT_CODE:
                self._handle_input_code_button(btn)
            elif state == DeviceState.WAITING_RESPONSE:
                if btn == ButtonId.BTN_RED:
                    self.set_state(DeviceState.IDLE)
            elif state == DeviceState.INCOMING_REQUEST:
                self._handle_incoming_button(btn)
            elif state == DeviceState.INVITE_MENU:
                self._handle_invite_button(btn)
            elif state == DeviceState.MESSAGE:
                self.go_back()
        
        elif event == ButtonEvent.LONG_PRESS:
            if state == DeviceState.IDLE and btn == ButtonId.BTN_MULTI:
                self.set_state(DeviceState.FREQ_CREATE_TYPE)
    
    def _handle_idle_button(self, btn: ButtonId):
        ctx = self.ctx
        if btn == ButtonId.BTN_GREEN:
            if ctx.input_buffer:
                self.set_state(DeviceState.WAITING_RESPONSE)
        elif btn == ButtonId.BTN_RED:
            ctx.input_buffer = ""
        elif btn == ButtonId.BTN_ABOVE_GREEN:
            self.set_state(DeviceState.SAVED_LIST)
        elif btn == ButtonId.BTN_MULTI:
            self.set_state(DeviceState.SCANNING)
    
    def _handle_in_call_button(self, btn: ButtonId):
        ctx = self.ctx
        if btn == ButtonId.BTN_GREEN:
            ctx.is_muted = not ctx.is_muted
        elif btn == ButtonId.BTN_RED:
            ctx.is_connected = False
            self.set_state(DeviceState.IDLE)
        elif btn == ButtonId.BTN_ABOVE_GREEN:
            # Save code
            ctx.saved_codes.append(SavedCode(False, ctx.connection_id, "Device"))
            ctx.message_title = "SAVED"
            ctx.message_text = "Code saved!"
            ctx.message_timeout = 1.5
            self.set_state(DeviceState.MESSAGE)
        elif btn == ButtonId.BTN_MULTI:
            self.set_state(DeviceState.INVITE_MENU)
    
    def _handle_in_frequency_button(self, btn: ButtonId):
        ctx = self.ctx
        if btn == ButtonId.BTN_GREEN:
            ctx.is_muted = not ctx.is_muted
        elif btn == ButtonId.BTN_RED:
            ctx.is_connected = False
            self.set_state(DeviceState.IDLE)
        elif btn == ButtonId.BTN_ABOVE_GREEN:
            ctx.saved_codes.append(SavedCode(True, ctx.connection_id, "Freq"))
            ctx.message_title = "SAVED"
            ctx.message_text = "Frequency saved!"
            ctx.message_timeout = 1.5
            self.set_state(DeviceState.MESSAGE)
        elif btn == ButtonId.BTN_MULTI:
            if ctx.is_admin:
                self.set_state(DeviceState.INVITE_MENU)
    
    def _handle_scan_results_button(self, btn: ButtonId):
        ctx = self.ctx
        if btn == ButtonId.BTN_ABOVE_GREEN and ctx.scan_selected > 0:
            ctx.scan_selected -= 1
        elif btn == ButtonId.BTN_ABOVE_RED and ctx.scan_selected < len(ctx.scan_results) - 1:
            ctx.scan_selected += 1
        elif btn == ButtonId.BTN_GREEN and ctx.scan_results:
            result = ctx.scan_results[ctx.scan_selected]
            ctx.connection_id = result.code
            ctx.connected_to_frequency = result.is_frequency
            self.set_state(DeviceState.WAITING_RESPONSE)
        elif btn == ButtonId.BTN_RED:
            self.set_state(DeviceState.IDLE)
        elif btn == ButtonId.BTN_MULTI:
            self.set_state(DeviceState.SCANNING)
    
    def _handle_saved_list_button(self, btn: ButtonId):
        ctx = self.ctx
        if btn == ButtonId.BTN_ABOVE_GREEN and ctx.saved_selected > 0:
            ctx.saved_selected -= 1
        elif btn == ButtonId.BTN_ABOVE_RED and ctx.saved_selected < len(ctx.saved_codes) - 1:
            ctx.saved_selected += 1
        elif btn == ButtonId.BTN_GREEN and ctx.saved_codes:
            saved = ctx.saved_codes[ctx.saved_selected]
            ctx.input_buffer = saved.code
            ctx.connection_id = saved.code
            ctx.connected_to_frequency = saved.is_frequency
            self.set_state(DeviceState.WAITING_RESPONSE)
        elif btn == ButtonId.BTN_RED:
            self.go_back()
    
    def _handle_freq_type_button(self, btn: ButtonId):
        if btn == ButtonId.BTN_1:
            self.ctx.new_freq_type = FreqType.VISIBLE
            self.set_state(DeviceState.FREQ_CREATE_PROTECT)
        elif btn == ButtonId.BTN_2:
            self.ctx.new_freq_type = FreqType.HIDDEN
            self.set_state(DeviceState.FREQ_CREATE_PROTECT)
        elif btn == ButtonId.BTN_RED:
            self.set_state(DeviceState.IDLE)
    
    def _handle_freq_protect_button(self, btn: ButtonId):
        ctx = self.ctx
        if btn == ButtonId.BTN_1:
            ctx.new_freq_protection = FreqProtection.NONE
            self._create_frequency()
        elif btn == ButtonId.BTN_2:
            ctx.new_freq_protection = FreqProtection.PASSWORD
            self.set_state(DeviceState.FREQ_CREATE_PASSWORD)
        elif btn == ButtonId.BTN_3:
            ctx.new_freq_protection = FreqProtection.APPROVAL
            self._create_frequency()
        elif btn == ButtonId.BTN_4:
            ctx.new_freq_protection = FreqProtection.BOTH
            self.set_state(DeviceState.FREQ_CREATE_PASSWORD)
        elif btn == ButtonId.BTN_RED:
            self.set_state(DeviceState.IDLE)
    
    def _handle_password_button(self, btn: ButtonId):
        ctx = self.ctx
        if btn == ButtonId.BTN_GREEN and ctx.input_buffer:
            ctx.temp_password = ctx.input_buffer
            if ctx.previous_state == DeviceState.FREQ_CREATE_PROTECT:
                self._create_frequency()
            else:
                self.set_state(DeviceState.WAITING_RESPONSE)
        elif btn == ButtonId.BTN_RED:
            self.go_back()
    
    def _handle_input_code_button(self, btn: ButtonId):
        ctx = self.ctx
        if btn == ButtonId.BTN_GREEN and ctx.input_buffer:
            ctx.connection_id = ctx.input_buffer
            self.set_state(DeviceState.WAITING_RESPONSE)
        elif btn == ButtonId.BTN_RED:
            self.go_back()
    
    def _handle_incoming_button(self, btn: ButtonId):
        ctx = self.ctx
        if btn == ButtonId.BTN_GREEN:
            ctx.is_connected = True
            if ctx.connected_to_frequency:
                self.set_state(DeviceState.IN_FREQUENCY)
            else:
                self.set_state(DeviceState.IN_CALL)
        elif btn == ButtonId.BTN_RED:
            self.set_state(DeviceState.IDLE)
    
    def _handle_invite_button(self, btn: ButtonId):
        ctx = self.ctx
        if btn == ButtonId.BTN_ABOVE_GREEN and ctx.scan_selected > 0:
            ctx.scan_selected -= 1
        elif btn == ButtonId.BTN_ABOVE_RED:
            ctx.scan_selected += 1
        elif btn == ButtonId.BTN_GREEN:
            if ctx.scan_selected == 0:
                self.set_state(DeviceState.INPUT_CODE)
        elif btn == ButtonId.BTN_RED:
            self.go_back()
    
    def _create_frequency(self):
        """Create a new frequency"""
        ctx = self.ctx
        ctx.is_connected = True
        ctx.connected_to_frequency = True
        ctx.is_admin = True
        ctx.connection_id = self._generate_frequency_id()
        ctx.member_count = 1
        ctx.is_muted = False
        self.set_state(DeviceState.IN_FREQUENCY)
    
    def update(self):
        """Update device state"""
        ctx = self.ctx
        now = time.time()
        elapsed = now - ctx.state_enter_time
        
        if ctx.current_state == DeviceState.SCANNING:
            # Generate fake scan results after timeout
            if elapsed >= 3.0:
                ctx.scan_results = [
                    ScanResult(False, self._generate_device_id(), "Device-1", signal=random.randint(30, 90)),
                    ScanResult(False, self._generate_device_id(), "Device-2", signal=random.randint(30, 90)),
                    ScanResult(True, self._generate_frequency_id(), "Freq-A", member_count=3, signal=random.randint(30, 90)),
                ]
                self.set_state(DeviceState.SCAN_RESULTS)
        
        elif ctx.current_state == DeviceState.WAITING_RESPONSE:
            # Auto-connect after 2 seconds for demo
            if elapsed >= 2.0:
                ctx.is_connected = True
                ctx.member_count = random.randint(1, 5)
                if ctx.connected_to_frequency:
                    self.set_state(DeviceState.IN_FREQUENCY)
                else:
                    self.set_state(DeviceState.IN_CALL)
        
        elif ctx.current_state == DeviceState.MESSAGE:
            if ctx.message_timeout > 0 and elapsed >= ctx.message_timeout:
                self.go_back()
        
        # Long press detection
        for btn, pressed in self.button_states.items():
            if pressed:
                if btn in self.long_press_timer:
                    if now - self.long_press_timer[btn] >= 3.0:
                        self.handle_button(btn, ButtonEvent.LONG_PRESS)
                        self.long_press_timer[btn] = now + 1000  # Prevent repeated triggers
    
    def render_display(self):
        """Render the simulated LCD display"""
        ctx = self.ctx
        disp = self.display
        disp.clear()
        
        # Status bar
        self._render_status_bar()
        
        # Main content based on state
        if ctx.current_state == DeviceState.IDLE:
            self._render_idle()
        elif ctx.current_state == DeviceState.IN_CALL:
            self._render_in_call()
        elif ctx.current_state == DeviceState.IN_FREQUENCY:
            self._render_in_frequency()
        elif ctx.current_state == DeviceState.SCANNING:
            self._render_scanning()
        elif ctx.current_state == DeviceState.SCAN_RESULTS:
            self._render_scan_results()
        elif ctx.current_state == DeviceState.SAVED_LIST:
            self._render_saved_list()
        elif ctx.current_state == DeviceState.FREQ_CREATE_TYPE:
            self._render_freq_type()
        elif ctx.current_state == DeviceState.FREQ_CREATE_PROTECT:
            self._render_freq_protect()
        elif ctx.current_state in [DeviceState.FREQ_CREATE_PASSWORD, DeviceState.PASSWORD_ENTRY]:
            self._render_password_entry()
        elif ctx.current_state == DeviceState.INPUT_CODE:
            self._render_input_code()
        elif ctx.current_state == DeviceState.WAITING_RESPONSE:
            self._render_waiting()
        elif ctx.current_state == DeviceState.INCOMING_REQUEST:
            self._render_incoming()
        elif ctx.current_state == DeviceState.INVITE_MENU:
            self._render_invite_menu()
        elif ctx.current_state == DeviceState.MESSAGE:
            self._render_message()
    
    def _render_status_bar(self):
        ctx = self.ctx
        disp = self.display
        
        # Battery icon (right side)
        bx = 118
        disp.draw_rect(bx, 0, 8, 6)
        disp.draw_rect(bx + 8, 2, 2, 2, filled=True)
        fill = (ctx.battery_level * 6) // 100
        if fill > 0:
            disp.draw_rect(bx + 1, 1, fill, 4, filled=True)
        
        # Signal icon
        for i in range(4):
            h = 2 + i * 2
            if ctx.signal_strength >= (i + 1) * 25:
                disp.draw_rect(105 + i * 3, 8 - h, 2, h, filled=True)
        
        # Recording indicator
        if ctx.is_recording:
            disp.draw_rect(2, 1, 4, 4, filled=True)
        
        # Visibility indicator
        if ctx.is_visible:
            disp.draw_text(10, 0, "V")
        else:
            disp.draw_text(10, 0, "H")
        
        # Separator line
        disp.draw_line(0, 8, 127, 8)
    
    def _render_idle(self):
        ctx = self.ctx
        disp = self.display
        
        disp.draw_text_centered(12, f"ID:{ctx.device_id}")
        disp.draw_text_centered(24, "ENTER CODE + GREEN")
        disp.draw_text_centered(32, "MULTI:SCAN")
        
        # Input field
        input_text = ctx.input_buffer if ctx.input_buffer else "________"
        disp.draw_text_centered(45, f"[{input_text}]")
    
    def _render_in_call(self):
        ctx = self.ctx
        disp = self.display
        
        disp.draw_text_centered(14, "CALL")
        disp.draw_text_centered(26, f"->{ctx.connection_id}")
        
        if ctx.is_muted:
            disp.draw_text_centered(40, "*MUTED*")
        
        disp.draw_text_centered(54, "GRN=MUTE RED=END")
    
    def _render_in_frequency(self):
        ctx = self.ctx
        disp = self.display
        
        disp.draw_text_centered(12, "FREQUENCY")
        disp.draw_text_centered(24, f"[{ctx.connection_id}]")
        disp.draw_text_centered(34, f"MEMBERS:{ctx.member_count}")
        
        if ctx.is_admin:
            disp.draw_text(0, 46, "*ADMIN*")
        
        if ctx.is_muted:
            disp.draw_text(90, 46, "MUTE")
        
        disp.draw_text_centered(54, "GRN=MUTE RED=EXIT")
    
    def _render_scanning(self):
        ctx = self.ctx
        disp = self.display
        
        disp.draw_text_centered(20, "SCANNING...")
        
        elapsed = time.time() - ctx.state_enter_time
        progress = min(100, int(elapsed * 33))
        disp.draw_progress_bar(16, 35, 96, progress)
        
        disp.draw_text_centered(48, f"FOUND:{len(ctx.scan_results)}")
    
    def _render_scan_results(self):
        ctx = self.ctx
        disp = self.display
        
        if not ctx.scan_results:
            disp.draw_text_centered(28, "NO RESULTS")
            disp.draw_text_centered(42, "RED=BACK MULTI=RESCAN")
        else:
            for i, result in enumerate(ctx.scan_results[:5]):
                y = 10 + i * 10
                prefix = "F:" if result.is_frequency else "D:"
                text = f"{prefix}{result.code[:6]}"
                if result.is_frequency:
                    text += f"[{result.member_count}]"
                disp.draw_text(2, y, text, inverted=(i == ctx.scan_selected))
    
    def _render_saved_list(self):
        ctx = self.ctx
        disp = self.display
        
        disp.draw_text_centered(0, "SAVED CODES")
        
        if not ctx.saved_codes:
            disp.draw_text_centered(28, "NO SAVED CODES")
        else:
            for i, saved in enumerate(ctx.saved_codes[:5]):
                y = 12 + i * 10
                prefix = "F:" if saved.is_frequency else "D:"
                text = f"{prefix}{saved.code[:6]} {saved.name[:6]}"
                disp.draw_text(2, y, text, inverted=(i == ctx.saved_selected))
    
    def _render_freq_type(self):
        disp = self.display
        disp.draw_text_centered(12, "CREATE FREQUENCY")
        disp.draw_text_centered(28, "1 = VISIBLE")
        disp.draw_text_centered(38, "2 = HIDDEN")
        disp.draw_text_centered(52, "RED = CANCEL")
    
    def _render_freq_protect(self):
        disp = self.display
        disp.draw_text_centered(8, "PROTECTION:")
        disp.draw_text_centered(18, "1 = NONE")
        disp.draw_text_centered(28, "2 = PASSWORD")
        disp.draw_text_centered(38, "3 = APPROVAL")
        disp.draw_text_centered(48, "4 = BOTH")
    
    def _render_password_entry(self):
        ctx = self.ctx
        disp = self.display
        disp.draw_text_centered(12, "ENTER PASSWORD:")
        
        masked = "*" * len(ctx.input_buffer) + "_" * (8 - len(ctx.input_buffer))
        disp.draw_text_centered(30, f"[{masked}]")
        disp.draw_text_centered(48, "GREEN=OK RED=BACK")
    
    def _render_input_code(self):
        ctx = self.ctx
        disp = self.display
        disp.draw_text_centered(12, "ENTER CODE:")
        
        input_text = ctx.input_buffer + "_" * (8 - len(ctx.input_buffer))
        disp.draw_text_centered(30, f"[{input_text}]")
        disp.draw_text_centered(48, "GREEN=OK RED=BACK")
    
    def _render_waiting(self):
        ctx = self.ctx
        disp = self.display
        disp.draw_text_centered(20, "WAITING...")
        
        elapsed = time.time() - ctx.state_enter_time
        progress = min(100, int(elapsed * 50))
        disp.draw_progress_bar(16, 35, 96, progress)
        
        disp.draw_text_centered(52, "RED = CANCEL")
    
    def _render_incoming(self):
        ctx = self.ctx
        disp = self.display
        disp.draw_text_centered(16, "INCOMING")
        disp.draw_text_centered(28, ctx.message_text or "Request")
        disp.draw_text_centered(48, "GRN=ACCEPT RED=REJECT")
    
    def _render_invite_menu(self):
        ctx = self.ctx
        disp = self.display
        disp.draw_text_centered(0, "INVITE DEVICE")
        
        disp.draw_text(2, 12, "> ENTER CODE", inverted=(ctx.scan_selected == 0))
        
        for i, saved in enumerate(ctx.saved_codes[:4]):
            if not saved.is_frequency:
                y = 22 + i * 10
                disp.draw_text(2, y, saved.name[:12], inverted=(ctx.scan_selected == i + 1))
    
    def _render_message(self):
        ctx = self.ctx
        disp = self.display
        disp.draw_text_centered(20, ctx.message_title)
        disp.draw_text_centered(35, ctx.message_text)
    
    def draw(self):
        """Draw everything to screen"""
        self.screen.fill(COLOR_BG)
        
        # Device body
        body_rect = pygame.Rect(60, 30, 360, 580)
        pygame.draw.rect(self.screen, COLOR_DEVICE_EDGE, body_rect, border_radius=20)
        inner_rect = pygame.Rect(65, 35, 350, 570)
        pygame.draw.rect(self.screen, COLOR_DEVICE_BODY, inner_rect, border_radius=18)
        
        # LCD Display
        display_rect = pygame.Rect(DISPLAY_X - 5, DISPLAY_Y - 5, 
                                   DISPLAY_WIDTH * DISPLAY_SCALE + 10,
                                   DISPLAY_HEIGHT * DISPLAY_SCALE + 10)
        pygame.draw.rect(self.screen, (20, 25, 30), display_rect, border_radius=4)
        
        # Render display content
        self.render_display()
        
        # Draw pixels
        for y in range(DISPLAY_HEIGHT):
            for x in range(DISPLAY_WIDTH):
                color = COLOR_SCREEN_PIXEL_ON if self.display.get_pixel(x, y) else COLOR_SCREEN_PIXEL_OFF
                rect = pygame.Rect(
                    DISPLAY_X + x * DISPLAY_SCALE,
                    DISPLAY_Y + y * DISPLAY_SCALE,
                    DISPLAY_SCALE - 1,
                    DISPLAY_SCALE - 1
                )
                pygame.draw.rect(self.screen, color, rect)
        
        # Draw buttons
        self._draw_buttons()
        
        # Draw switches and dials
        self._draw_controls()
        
        # Draw help text
        self._draw_help()
        
        pygame.display.flip()
    
    def _draw_buttons(self):
        """Draw all buttons"""
        button_y = 220
        
        # Keypad (0-9)
        keypad_x = 140
        keypad_labels = [
            ['1', '2', '3'],
            ['4', '5', '6'],
            ['7', '8', '9'],
            ['↑', '0', '↑']  # Above red, 0, Above green
        ]
        keypad_buttons = [
            [ButtonId.BTN_1, ButtonId.BTN_2, ButtonId.BTN_3],
            [ButtonId.BTN_4, ButtonId.BTN_5, ButtonId.BTN_6],
            [ButtonId.BTN_7, ButtonId.BTN_8, ButtonId.BTN_9],
            [ButtonId.BTN_ABOVE_RED, ButtonId.BTN_0, ButtonId.BTN_ABOVE_GREEN]
        ]
        
        for row_idx, row in enumerate(keypad_labels):
            for col_idx, label in enumerate(row):
                btn_id = keypad_buttons[row_idx][col_idx]
                x = keypad_x + col_idx * 50
                y = button_y + row_idx * 50
                
                pressed = self.button_states.get(btn_id, False)
                color = COLOR_BUTTON_PRESSED if pressed else COLOR_BUTTON
                
                rect = pygame.Rect(x, y, BUTTON_SIZE, BUTTON_SIZE)
                pygame.draw.rect(self.screen, color, rect, border_radius=5)
                pygame.draw.rect(self.screen, COLOR_BUTTON_HIGHLIGHT, rect, 2, border_radius=5)
                
                text = self.font.render(label, True, COLOR_TEXT)
                text_rect = text.get_rect(center=rect.center)
                self.screen.blit(text, text_rect)
                
                self.button_rects[btn_id] = rect
        
        # Green and Red buttons
        green_y = button_y + 220
        
        for i, (btn_id, color, label) in enumerate([
            (ButtonId.BTN_RED, COLOR_BUTTON_RED, "RED"),
            (ButtonId.BTN_GREEN, COLOR_BUTTON_GREEN, "GREEN")
        ]):
            x = 150 + i * 100
            pressed = self.button_states.get(btn_id, False)
            btn_color = tuple(min(255, c + 40) for c in color) if pressed else color
            
            rect = pygame.Rect(x, green_y, 80, 40)
            pygame.draw.rect(self.screen, btn_color, rect, border_radius=8)
            
            text = self.font.render(label, True, (255, 255, 255))
            text_rect = text.get_rect(center=rect.center)
            self.screen.blit(text, text_rect)
            
            self.button_rects[btn_id] = rect
        
        # Multi-function button
        multi_y = green_y + 60
        rect = pygame.Rect(170, multi_y, 120, 35)
        pressed = self.button_states.get(ButtonId.BTN_MULTI, False)
        color = COLOR_BUTTON_PRESSED if pressed else COLOR_BUTTON
        pygame.draw.rect(self.screen, color, rect, border_radius=6)
        pygame.draw.rect(self.screen, COLOR_BUTTON_HIGHLIGHT, rect, 2, border_radius=6)
        
        text = self.font.render("MULTI", True, COLOR_TEXT)
        text_rect = text.get_rect(center=rect.center)
        self.screen.blit(text, text_rect)
        self.button_rects[ButtonId.BTN_MULTI] = rect
        
        # Record button (side) with LED indicator
        rec_rect = pygame.Rect(340, 200, 60, 35)
        pressed = self.button_states.get(ButtonId.BTN_RECORD, False)
        
        # Button background
        if self.ctx.is_recording:
            btn_color = (180, 50, 50)  # Red when recording
        elif pressed:
            btn_color = COLOR_BUTTON_PRESSED
        else:
            btn_color = COLOR_BUTTON
        
        pygame.draw.rect(self.screen, btn_color, rec_rect, border_radius=5)
        pygame.draw.rect(self.screen, COLOR_BUTTON_HIGHLIGHT, rec_rect, 2, border_radius=5)
        
        # REC text
        text = self.small_font.render("REC", True, COLOR_TEXT)
        text_rect = text.get_rect(center=(rec_rect.centerx, rec_rect.centery - 5))
        self.screen.blit(text, text_rect)
        
        # LED indicator (blinking when recording)
        led_color = (255, 60, 60) if (self.ctx.is_recording and int(time.time() * 2) % 2 == 0) else (80, 30, 30)
        pygame.draw.circle(self.screen, led_color, (rec_rect.centerx, rec_rect.bottom - 8), 5)
        if self.ctx.is_recording:
            # Glow effect
            pygame.draw.circle(self.screen, (255, 100, 100), (rec_rect.centerx, rec_rect.bottom - 8), 7, 1)
        
        self.button_rects[ButtonId.BTN_RECORD] = rec_rect
        
        # Integrated PTT Button with Slide Switch
        # ┌─────────────────┐
        # │   ▲ ALWAYS      │  ← click to select
        # │   ├─────────────┤
        # │   │   [PTT]     │  ← click to transmit (in PTT mode)
        # │   ├─────────────┤
        # │   ● PTT         │  ← click to select
        # │   ├─────────────┤
        # │   ▼ MUTED       │  ← click to select
        # └─────────────────┘
        ptt_x, ptt_y = 340, 280
        
        # Draw the integrated button housing
        pygame.draw.rect(self.screen, COLOR_DEVICE_EDGE, (ptt_x - 5, ptt_y - 5, 70, 100), border_radius=8)
        pygame.draw.rect(self.screen, COLOR_SWITCH_BG, (ptt_x, ptt_y, 60, 90), border_radius=6)
        
        # Draw slide switch positions and save click areas
        mode_labels = ["ALW", "PTT", "MUT"]
        mode_y_positions = [ptt_y + 8, ptt_y + 38, ptt_y + 68]
        
        for i, (lbl, y_pos) in enumerate(zip(mode_labels, mode_y_positions)):
            # Clickable area for this mode
            mode_rect = pygame.Rect(ptt_x + 3, y_pos - 3, 54, 20)
            
            # Hover effect
            mouse_pos = pygame.mouse.get_pos()
            is_hovered = mode_rect.collidepoint(mouse_pos)
            
            # Current position indicator or hover
            if self.ctx.talk_mode.value == i:
                pygame.draw.rect(self.screen, COLOR_SWITCH_KNOB, mode_rect, border_radius=3)
            elif is_hovered:
                pygame.draw.rect(self.screen, (60, 65, 70), mode_rect, border_radius=3)
            
            # Label
            text_color = COLOR_TEXT if self.ctx.talk_mode.value == i else (COLOR_TEXT if is_hovered else COLOR_TEXT_DIM)
            text = self.small_font.render(lbl, True, text_color)
            self.screen.blit(text, (ptt_x + 8, y_pos))
            
            # Store click areas for mode selection
            self.ptt_mode_rects[i] = mode_rect
        
        # Draw PTT button in the middle (only active when in PTT mode)
        btn_active = self.ctx.talk_mode == TalkMode.PTT
        btn_pressed = self.button_states.get(ButtonId.BTN_PTT, False)
        
        ptt_btn_rect = pygame.Rect(ptt_x + 35, ptt_y + 35, 22, 22)
        if btn_active:
            btn_color = (80, 200, 100) if btn_pressed else (60, 140, 70)
        elif pygame.Rect(ptt_x + 35, ptt_y + 35, 22, 22).collidepoint(pygame.mouse.get_pos()):
            btn_color = (50, 60, 55)  # Hover but disabled
        else:
            btn_color = (50, 55, 60)  # Dimmed when not in PTT mode
        
        pygame.draw.rect(self.screen, btn_color, ptt_btn_rect, border_radius=4)
        pygame.draw.rect(self.screen, COLOR_BUTTON_HIGHLIGHT, ptt_btn_rect, 1, border_radius=4)
        
        self.button_rects[ButtonId.BTN_PTT] = ptt_btn_rect
        
        # Transmit indicator (TX LED)
        is_transmitting = (self.ctx.talk_mode == TalkMode.ALWAYS) or \
                         (self.ctx.talk_mode == TalkMode.PTT and btn_pressed)
        if is_transmitting and self.ctx.is_connected:
            # Blinking TX LED
            if int(time.time() * 3) % 2 == 0:
                pygame.draw.circle(self.screen, (255, 80, 80), (ptt_x + 50, ptt_y + 10), 5)
                pygame.draw.circle(self.screen, (255, 120, 120), (ptt_x + 50, ptt_y + 10), 7, 1)
        else:
            pygame.draw.circle(self.screen, (60, 35, 35), (ptt_x + 50, ptt_y + 10), 5)  # Off LED
    
    def _draw_controls(self):
        """Draw switches and dials"""
        import math
        
        # Volume dial (clickable)
        vol_x, vol_y = 380, 420
        vol_radius = 25
        
        # Check hover
        mouse_pos = pygame.mouse.get_pos()
        vol_hovered = math.dist(mouse_pos, (vol_x, vol_y)) <= vol_radius
        
        # Draw dial
        dial_color = (60, 65, 72) if vol_hovered else COLOR_DIAL_BG
        pygame.draw.circle(self.screen, dial_color, (vol_x, vol_y), vol_radius)
        pygame.draw.circle(self.screen, COLOR_BUTTON_HIGHLIGHT, (vol_x, vol_y), vol_radius, 2)
        
        # Volume indicator line
        angle = math.radians(-135 + (self.ctx.volume * 270 / 100))
        mx = vol_x + int(18 * math.cos(angle))
        my = vol_y + int(18 * math.sin(angle))
        pygame.draw.line(self.screen, COLOR_DIAL_MARKER, (vol_x, vol_y), (mx, my), 3)
        
        # Center dot
        pygame.draw.circle(self.screen, COLOR_BUTTON_HIGHLIGHT, (vol_x, vol_y), 4)
        
        # Volume percentage
        vol_text = f"{self.ctx.volume}%"
        text = self.small_font.render(vol_text, True, COLOR_TEXT_DIM)
        self.screen.blit(text, (vol_x - text.get_width()//2, vol_y + 30))
        
        text = self.small_font.render("VOL", True, COLOR_TEXT_DIM)
        self.screen.blit(text, (vol_x - 12, vol_y + 42))
        
        self.vol_dial_rect = pygame.Rect(vol_x - vol_radius, vol_y - vol_radius, vol_radius*2, vol_radius*2)
        
        # Note: Talk mode switch is now integrated into PTT button (drawn in _draw_buttons)
        
        # Visibility switch (clickable)
        vis_x, vis_y = 380, 520
        vis_rect = pygame.Rect(vis_x - 20, vis_y - 18, 40, 36)
        
        vis_hovered = vis_rect.collidepoint(mouse_pos)
        
        # Switch background
        bg_color = (50, 55, 62) if vis_hovered else COLOR_SWITCH_BG
        pygame.draw.rect(self.screen, bg_color, vis_rect, border_radius=5)
        pygame.draw.rect(self.screen, COLOR_BUTTON_HIGHLIGHT, vis_rect, 1, border_radius=5)
        
        # Knob position
        knob_x = vis_x - 12 if self.ctx.is_visible else vis_x + 2
        knob_color = (80, 180, 100) if self.ctx.is_visible else (180, 80, 80)
        pygame.draw.rect(self.screen, knob_color, (knob_x, vis_y - 10, 16, 20), border_radius=3)
        
        # Labels
        text = self.small_font.render("VIS" if self.ctx.is_visible else "HID", True, COLOR_TEXT)
        self.screen.blit(text, (vis_x - text.get_width()//2, vis_y + 22))
        
        # Status icon
        icon = "👁" if self.ctx.is_visible else "🔒"
        icon_text = self.small_font.render(icon, True, COLOR_TEXT)
        self.screen.blit(icon_text, (vis_x - 5, vis_y - 6))
        
        self.vis_switch_rect = vis_rect
        
        # =================================================================
        # 15-Position Quick Dial (גלגלת 15 מצבים)
        # =================================================================
        self._draw_mode_dial()
    
    def _draw_mode_dial(self):
        """Draw the 15-position quick switch dial"""
        import math
        
        # Position on left side of device
        dial_x, dial_y = 100, 450
        dial_radius = 50
        
        mouse_pos = pygame.mouse.get_pos()
        
        # Background circle
        pygame.draw.circle(self.screen, (35, 40, 48), (dial_x, dial_y), dial_radius + 5)
        pygame.draw.circle(self.screen, COLOR_DIAL_BG, (dial_x, dial_y), dial_radius)
        pygame.draw.circle(self.screen, COLOR_BUTTON_HIGHLIGHT, (dial_x, dial_y), dial_radius, 2)
        
        # Draw 15 positions around the dial
        self.dial_position_rects = {}
        for i in range(15):
            # Calculate angle (spread around dial, starting from top)
            angle = math.radians(-90 + (i * 360 / 15))
            
            # Position markers on outer ring
            marker_x = dial_x + int((dial_radius - 12) * math.cos(angle))
            marker_y = dial_y + int((dial_radius - 12) * math.sin(angle))
            
            # Get slot info
            slot = self.ctx.dial_slots[i]
            is_current = (i == self.ctx.mode_dial)
            is_occupied = not slot.is_empty
            is_active = slot.is_connected
            
            # Marker size and color
            marker_size = 8 if is_current else 5
            
            if is_active:
                marker_color = (80, 255, 120)  # Green - active connection
            elif is_occupied:
                marker_color = (100, 150, 255)  # Blue - has saved code
            elif is_current:
                marker_color = (255, 200, 80)  # Yellow - current position
            else:
                marker_color = (60, 65, 70)  # Gray - empty
            
            # Draw marker
            pygame.draw.circle(self.screen, marker_color, (marker_x, marker_y), marker_size)
            
            # Hover detection
            marker_rect = pygame.Rect(marker_x - 10, marker_y - 10, 20, 20)
            if marker_rect.collidepoint(mouse_pos):
                pygame.draw.circle(self.screen, COLOR_BUTTON_HIGHLIGHT, (marker_x, marker_y), marker_size + 3, 1)
            
            self.dial_position_rects[i] = marker_rect
            
            # Draw position number for current
            if is_current:
                num_text = self.small_font.render(str(i + 1), True, COLOR_TEXT)
                self.screen.blit(num_text, (marker_x - 4, marker_y - 5))
        
        # Center indicator arrow pointing to current position
        current_angle = math.radians(-90 + (self.ctx.mode_dial * 360 / 15))
        arrow_len = 20
        arrow_x = dial_x + int(arrow_len * math.cos(current_angle))
        arrow_y = dial_y + int(arrow_len * math.sin(current_angle))
        pygame.draw.line(self.screen, (255, 200, 80), (dial_x, dial_y), (arrow_x, arrow_y), 3)
        pygame.draw.circle(self.screen, (255, 200, 80), (dial_x, dial_y), 6)
        
        # Current slot info in center area
        current_slot = self.ctx.dial_slots[self.ctx.mode_dial]
        
        # Position number
        pos_text = self.font.render(str(self.ctx.mode_dial + 1), True, COLOR_TEXT)
        self.screen.blit(pos_text, (dial_x - pos_text.get_width()//2, dial_y + dial_radius + 8))
        
        # Slot status text below dial
        if current_slot.is_empty:
            status = "EMPTY"
            status_color = COLOR_TEXT_DIM
        else:
            prefix = "F:" if current_slot.is_frequency else "D:"
            status = f"{prefix}{current_slot.code[:6]}"
            status_color = (100, 150, 255)
            if current_slot.is_connected:
                status_color = (80, 255, 120)
        
        status_text = self.small_font.render(status, True, status_color)
        self.screen.blit(status_text, (dial_x - status_text.get_width()//2, dial_y + dial_radius + 25))
        
        # Instructions
        instr = "[/] Rotate  S=Save  C=Connect"
        instr_text = self.small_font.render(instr, True, COLOR_TEXT_DIM)
        self.screen.blit(instr_text, (dial_x - instr_text.get_width()//2, dial_y + dial_radius + 42))
        
        # Store dial rect for scroll wheel
        self.mode_dial_rect = pygame.Rect(dial_x - dial_radius, dial_y - dial_radius, 
                                          dial_radius * 2, dial_radius * 2)
    
    def _draw_help(self):
        """Draw keyboard help"""
        help_text = [
            "KEYBOARD: 0-9=Digits Enter=Green Esc=Red",
            "Up/Down=Navigate Space=Multi R=Record V=Vis",
            "[/]=Dial rotate S=Save C=Connect Del=Clear",
            "",
            "MOUSE: Scroll wheel on dials, click to select",
        ]
        
        for i, line in enumerate(help_text):
            text = self.small_font.render(line, True, COLOR_TEXT_DIM)
            self.screen.blit(text, (10, WINDOW_HEIGHT - 85 + i * 14))
    
    def handle_events(self):
        """Handle pygame events"""
        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                self.running = False
            
            elif event.type == pygame.KEYDOWN:
                self._handle_key_down(event.key)
            
            elif event.type == pygame.KEYUP:
                self._handle_key_up(event.key)
            
            elif event.type == pygame.MOUSEBUTTONDOWN:
                # Check for scroll wheel on mode dial
                if event.button == 4:  # Scroll up
                    if hasattr(self, 'mode_dial_rect') and self.mode_dial_rect and \
                       self.mode_dial_rect.collidepoint(event.pos):
                        self._dial_rotate(-1)
                    else:
                        # Scroll up on volume
                        if hasattr(self, 'vol_dial_rect') and self.vol_dial_rect and \
                           self.vol_dial_rect.collidepoint(event.pos):
                            self.ctx.volume = min(100, self.ctx.volume + 5)
                elif event.button == 5:  # Scroll down
                    if hasattr(self, 'mode_dial_rect') and self.mode_dial_rect and \
                       self.mode_dial_rect.collidepoint(event.pos):
                        self._dial_rotate(1)
                    else:
                        # Scroll down on volume
                        if hasattr(self, 'vol_dial_rect') and self.vol_dial_rect and \
                           self.vol_dial_rect.collidepoint(event.pos):
                            self.ctx.volume = max(0, self.ctx.volume - 5)
                elif event.button == 1:  # Left click
                    self._handle_mouse_click(event.pos)
            
            elif event.type == pygame.MOUSEBUTTONUP:
                # Release all buttons
                for btn in self.button_states:
                    if self.button_states[btn]:
                        self.button_states[btn] = False
                        self.handle_button(btn, ButtonEvent.RELEASE)
    
    def _handle_key_down(self, key):
        """Handle key press"""
        key_map = {
            pygame.K_0: ButtonId.BTN_0,
            pygame.K_1: ButtonId.BTN_1,
            pygame.K_2: ButtonId.BTN_2,
            pygame.K_3: ButtonId.BTN_3,
            pygame.K_4: ButtonId.BTN_4,
            pygame.K_5: ButtonId.BTN_5,
            pygame.K_6: ButtonId.BTN_6,
            pygame.K_7: ButtonId.BTN_7,
            pygame.K_8: ButtonId.BTN_8,
            pygame.K_9: ButtonId.BTN_9,
            pygame.K_KP0: ButtonId.BTN_0,
            pygame.K_KP1: ButtonId.BTN_1,
            pygame.K_KP2: ButtonId.BTN_2,
            pygame.K_KP3: ButtonId.BTN_3,
            pygame.K_KP4: ButtonId.BTN_4,
            pygame.K_KP5: ButtonId.BTN_5,
            pygame.K_KP6: ButtonId.BTN_6,
            pygame.K_KP7: ButtonId.BTN_7,
            pygame.K_KP8: ButtonId.BTN_8,
            pygame.K_KP9: ButtonId.BTN_9,
            pygame.K_RETURN: ButtonId.BTN_GREEN,
            pygame.K_KP_ENTER: ButtonId.BTN_GREEN,
            pygame.K_ESCAPE: ButtonId.BTN_RED,
            pygame.K_UP: ButtonId.BTN_ABOVE_GREEN,
            pygame.K_DOWN: ButtonId.BTN_ABOVE_RED,
            pygame.K_SPACE: ButtonId.BTN_MULTI,
            pygame.K_r: ButtonId.BTN_RECORD,
            pygame.K_p: ButtonId.BTN_PTT,
        }
        
        if key in key_map:
            btn = key_map[key]
            self.button_states[btn] = True
            self.long_press_timer[btn] = time.time()
            self.handle_button(btn, ButtonEvent.PRESS)
        
        # Special keys
        elif key == pygame.K_v:
            self.ctx.is_visible = not self.ctx.is_visible
        elif key == pygame.K_m:
            modes = list(TalkMode)
            idx = (modes.index(self.ctx.talk_mode) + 1) % len(modes)
            self.ctx.talk_mode = modes[idx]
        elif key == pygame.K_PLUS or key == pygame.K_KP_PLUS or key == pygame.K_EQUALS:
            self.ctx.volume = min(100, self.ctx.volume + 10)
        elif key == pygame.K_MINUS or key == pygame.K_KP_MINUS:
            self.ctx.volume = max(0, self.ctx.volume - 10)
        
        # Mode dial controls (גלגלת 15 מצבים)
        elif key == pygame.K_RIGHTBRACKET:  # ] = rotate right
            self._dial_rotate(1)
        elif key == pygame.K_LEFTBRACKET:   # [ = rotate left
            self._dial_rotate(-1)
        elif key == pygame.K_s:  # S = save current connection to dial slot
            self._dial_save_current()
        elif key == pygame.K_c:  # C = connect to dial slot
            self._dial_connect()
        elif key == pygame.K_DELETE or key == pygame.K_BACKSPACE:  # Delete = clear slot
            self._dial_clear_slot()
    
    def _handle_key_up(self, key):
        """Handle key release"""
        key_map = {
            pygame.K_0: ButtonId.BTN_0, pygame.K_1: ButtonId.BTN_1,
            pygame.K_2: ButtonId.BTN_2, pygame.K_3: ButtonId.BTN_3,
            pygame.K_4: ButtonId.BTN_4, pygame.K_5: ButtonId.BTN_5,
            pygame.K_6: ButtonId.BTN_6, pygame.K_7: ButtonId.BTN_7,
            pygame.K_8: ButtonId.BTN_8, pygame.K_9: ButtonId.BTN_9,
            pygame.K_KP0: ButtonId.BTN_0, pygame.K_KP1: ButtonId.BTN_1,
            pygame.K_KP2: ButtonId.BTN_2, pygame.K_KP3: ButtonId.BTN_3,
            pygame.K_KP4: ButtonId.BTN_4, pygame.K_KP5: ButtonId.BTN_5,
            pygame.K_KP6: ButtonId.BTN_6, pygame.K_KP7: ButtonId.BTN_7,
            pygame.K_KP8: ButtonId.BTN_8, pygame.K_KP9: ButtonId.BTN_9,
            pygame.K_RETURN: ButtonId.BTN_GREEN,
            pygame.K_KP_ENTER: ButtonId.BTN_GREEN,
            pygame.K_ESCAPE: ButtonId.BTN_RED,
            pygame.K_UP: ButtonId.BTN_ABOVE_GREEN,
            pygame.K_DOWN: ButtonId.BTN_ABOVE_RED,
            pygame.K_SPACE: ButtonId.BTN_MULTI,
            pygame.K_r: ButtonId.BTN_RECORD,
            pygame.K_p: ButtonId.BTN_PTT,
        }
        
        if key in key_map:
            btn = key_map[key]
            self.button_states[btn] = False
            if btn in self.long_press_timer:
                del self.long_press_timer[btn]
    
    # =========================================================================
    # Mode Dial Functions (גלגלת 15 מצבים)
    # =========================================================================
    
    def _dial_rotate(self, direction: int):
        """Rotate the dial by direction (+1 or -1)"""
        old_pos = self.ctx.mode_dial
        self.ctx.mode_dial = (self.ctx.mode_dial + direction) % 15
        
        # If connected and new slot has a saved connection, auto-switch
        old_slot = self.ctx.dial_slots[old_pos]
        new_slot = self.ctx.dial_slots[self.ctx.mode_dial]
        
        # Mark old slot as not connected
        if old_slot.is_connected:
            old_slot.is_connected = False
        
        # If new slot has a saved connection, offer quick connect
        if not new_slot.is_empty:
            # Auto-connect to the new slot
            self._dial_connect()
    
    def _dial_save_current(self):
        """Save current connection to the current dial slot"""
        if not self.ctx.is_connected:
            self.ctx.message_title = "ERROR"
            self.ctx.message_text = "Not connected"
            self.ctx.message_timeout = 1.5
            self.set_state(DeviceState.MESSAGE)
            return
        
        slot = self.ctx.dial_slots[self.ctx.mode_dial]
        slot.is_empty = False
        slot.is_frequency = self.ctx.connected_to_frequency
        slot.code = self.ctx.connection_id
        slot.name = f"Slot {self.ctx.mode_dial + 1}"
        slot.is_connected = True
        
        self.ctx.message_title = "SAVED"
        self.ctx.message_text = f"Slot {self.ctx.mode_dial + 1}: {slot.code[:8]}"
        self.ctx.message_timeout = 1.5
        self.set_state(DeviceState.MESSAGE)
    
    def _dial_connect(self):
        """Connect to the saved connection in current dial slot"""
        slot = self.ctx.dial_slots[self.ctx.mode_dial]
        
        if slot.is_empty:
            return  # Nothing to connect to
        
        # Disconnect current if connected
        if self.ctx.is_connected:
            old_slot_idx = self._find_connected_slot()
            if old_slot_idx is not None:
                self.ctx.dial_slots[old_slot_idx].is_connected = False
        
        # Connect to saved slot
        self.ctx.connection_id = slot.code
        self.ctx.connected_to_frequency = slot.is_frequency
        self.ctx.is_connected = True
        self.ctx.is_muted = False
        slot.is_connected = True
        
        if slot.is_frequency:
            self.ctx.member_count = random.randint(1, 10)
            self.ctx.is_admin = False
            self.set_state(DeviceState.IN_FREQUENCY)
        else:
            self.set_state(DeviceState.IN_CALL)
    
    def _dial_clear_slot(self):
        """Clear the current dial slot"""
        slot = self.ctx.dial_slots[self.ctx.mode_dial]
        
        if slot.is_connected:
            # Disconnect first
            self.ctx.is_connected = False
            self.set_state(DeviceState.IDLE)
        
        slot.is_empty = True
        slot.is_frequency = False
        slot.code = ""
        slot.name = ""
        slot.is_connected = False
    
    def _find_connected_slot(self) -> Optional[int]:
        """Find which slot is currently connected"""
        for i, slot in enumerate(self.ctx.dial_slots):
            if slot.is_connected:
                return i
        return None
    
    def _dial_click_position(self, pos_idx: int):
        """Handle click on a specific dial position"""
        if pos_idx == self.ctx.mode_dial:
            # Click on current position - try to connect
            self._dial_connect()
        else:
            # Click on different position - rotate to it
            self.ctx.mode_dial = pos_idx
    
    # =========================================================================
    # Mouse Click Handler
    # =========================================================================
    
    def _handle_mouse_click(self, pos):
        """Handle mouse click on buttons and controls"""
        
        # Check 15-position dial clicks
        if hasattr(self, 'dial_position_rects'):
            for pos_idx, rect in self.dial_position_rects.items():
                if rect.collidepoint(pos):
                    self._dial_click_position(pos_idx)
                    return
        
        # Check PTT mode selection (ALW/PTT/MUT)
        for mode_idx, rect in self.ptt_mode_rects.items():
            if rect.collidepoint(pos):
                modes = list(TalkMode)
                self.ctx.talk_mode = modes[mode_idx]
                return
        
        # Check visibility switch
        if self.vis_switch_rect and self.vis_switch_rect.collidepoint(pos):
            self.ctx.is_visible = not self.ctx.is_visible
            return
        
        # Check volume dial (left click = down, right area = up)
        if self.vol_dial_rect and self.vol_dial_rect.collidepoint(pos):
            # Determine if click is on left or right side of dial
            dial_center_x = self.vol_dial_rect.centerx
            if pos[0] < dial_center_x:
                self.ctx.volume = max(0, self.ctx.volume - 10)
            else:
                self.ctx.volume = min(100, self.ctx.volume + 10)
            return
        
        # Check regular buttons
        for btn_id, rect in self.button_rects.items():
            if rect.collidepoint(pos):
                # Special handling for Record button - toggle
                if btn_id == ButtonId.BTN_RECORD:
                    self.ctx.is_recording = not self.ctx.is_recording
                    return
                
                # Regular button press
                self.button_states[btn_id] = True
                self.long_press_timer[btn_id] = time.time()
                self.handle_button(btn_id, ButtonEvent.PRESS)
                return
    
    def run(self):
        """Main loop"""
        while self.running:
            self.handle_events()
            self.update()
            self.draw()
            self.clock.tick(FPS)
        
        pygame.quit()

# =============================================================================
# Main Entry Point
# =============================================================================

if __name__ == "__main__":
    print("=" * 50)
    print("  Walkie-Talkie Simulator")
    print("  מכשיר קשר מתקדם - סימולטור")
    print("=" * 50)
    print("\nStarting simulator...")
    print("Use keyboard or click buttons to interact.\n")
    
    simulator = WalkieTalkieSimulator()
    simulator.run()

