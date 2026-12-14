#Mak_Ex_Machina
#Hello_World_Bye_Bye_World CRIIIIISP Edition
#Cleaner Terminal GUI calculator with a "Hello World" intro and a "Bye Bye World" outro, with a pulsing effect and flashing text. It supports basic arithmetic operations and handles user input in real-time.
#Since the code accepts user interupts,it can be moded to chain with other programming fucntions

import sys, time, shutil, random, math
from decimal import Decimal, InvalidOperation, DivisionByZero

cols, rows = shutil.get_terminal_size()

GRID_W = max(1, (cols + 1) // 2)               # the grid fills the whole window: each cell is "0" plus a space -> 2W-1 columns
GRID_H = max(1, rows - 1)                      # every row except the last, which holds the help line

FLASH_PROB   = 0.15                            # chance per frame that a cell re-rolls its 0/1
FRAME_TIME   = 0.05                            # seconds per frame
BOB_AMP      = 1                               # the typed text and the answer bob up and down by this many rows...
BOB_PERIOD   = 40                              # ...once every this many frames (40 x 0.05 s = 2 s)
FLASH_TEXT   = False                           # True: the text ALSO flashes in and out of the noise (settings below)
FLASH_ON     = 16                              # frames the text stays solid          (16 x 0.05 s = 0.8 s)
FLASH_OFF    = 6                               # frames it is hidden in the noise     ( 6 x 0.05 s = 0.3 s)
FLASH_RAMP   = 3                               # frames it takes to dissolve in / out (0 = hard on/off)
FLASH_PERIOD = FLASH_ON + FLASH_OFF + 2 * FLASH_RAMP

INTRO_FRAMES_PER_ROW = 2                       # "HELLO WORLD" rises one row every this many frames (10 rows/s)
OUTRO_FRAMES_PER_ROW = 2                       # same for "BYE BYE WORLD"
INTRO_GAP            = 8                       # frames of plain noise between the two opening pulses
COLLAPSE_SPEED       = 1.0                     # how many cells per frame the closing ring shrinks
BLOOM_SPEED          = 1.0                     # how many cells per frame the opening ring grows (the collapse in reverse)
BLOOM_START_HOLD     = 6                       # frames of empty screen before the opening ring appears
COLLAPSE_HOLD        = 6                       # frames of empty screen before the program exits
PULSE_SPEED  = 1.0                             # how many cells the pulse ring grows per frame
BAND         = 2.5                             # thickness of the ring, in cells
MAX_LEN      = 5                               # longest number you can type (characters)

# Two colour themes. Each "=" pulse swaps from one to the other.
DEEP_RED = "\033[0;1;38;2;230;0;0m"             # bold, true-colour red (R,G,B = 230,0,0): a deep red rather than the terminal's pale "bright red"
THEMES = [
    {"bg": "\033[0;2;32m", "fg": DEEP_RED},  # dim green 0/1 noise, bold red text  (each starts with 0; so bold/dim never leak into the next cell)
    {"bg": "\033[0;2;31m", "fg": "\033[0;1;92m"},  # dim red 0/1 noise,   bold green text
]
RING  = "\033[0;1;97m"                           # the pulse's wavefront: bold white
RESET = "\033[0m"
HELP  = "0-9 . + - * /   = or Enter: equals   Backspace: delete   c: clear   q or Esc: quit"
HELP_INTRO = "any key: skip the intro   Esc or q: say goodbye"

# ---- 5-row pixel font: "X" = lit cell. Glyphs may differ in width (the "." is 1 wide). ----
FONT = {
    "0": [".XXX.", "X...X", "X...X", "X...X", ".XXX."],
    "1": ["..X..", ".XX..", "..X..", "..X..", ".XXX."],
    "2": ["XXXX.", "....X", ".XXX.", "X....", "XXXXX"],
    "3": ["XXXX.", "....X", ".XXX.", "....X", "XXXX."],
    "4": ["X..X.", "X..X.", "XXXXX", "...X.", "...X."],
    "5": ["XXXXX", "X....", "XXXX.", "....X", "XXXX."],
    "6": [".XXX.", "X....", "XXXX.", "X...X", ".XXX."],
    "7": ["XXXXX", "....X", "...X.", "..X..", "..X.."],
    "8": [".XXX.", "X...X", ".XXX.", "X...X", ".XXX."],
    "9": [".XXX.", "X...X", ".XXXX", "....X", ".XXX."],
    "+": ["..X..", "..X..", "XXXXX", "..X..", "..X.."],
    "-": [".....", ".....", "XXXXX", ".....", "....."],
    "*": ["X...X", ".X.X.", "..X..", ".X.X.", "X...X"],
    "/": ["..X..", ".....", "XXXXX", ".....", "..X.."],     # drawn as a division sign
    ".": [".", ".", ".", ".", "X"],
    "E": ["XXXXX", "X....", "XXXX.", "X....", "XXXXX"],
    "R": ["XXXX.", "X...X", "XXXX.", "X..X.", "X...X"],
    "H": ["X...X", "X...X", "XXXXX", "X...X", "X...X"],
    "L": ["X....", "X....", "X....", "X....", "XXXXX"],
    "O": [".XXX.", "X...X", "X...X", "X...X", ".XXX."],
    "W": ["X...X", "X...X", "X.X.X", "XX.XX", "X...X"],
    "D": ["XXXX.", "X...X", "X...X", "X...X", "XXXX."],
    "B": ["XXXX.", "X...X", "XXXX.", "X...X", "XXXX."],
    "Y": ["X...X", "X...X", ".X.X.", "..X..", "..X.."],
}
BLANK = ["....."] * 5
GAP, OPGAP, LINE_GAP = 1, 2, 1                 # blank cells between glyphs / around the operator / between lines

# ---- keyboard: returns one character, or None if nothing was pressed ----
try:
    import msvcrt                              # Windows

    def setup():
        pass

    def restore():
        while msvcrt.kbhit():
            msvcrt.getwch()

    def get_key():
        if not msvcrt.kbhit():
            return None
        ch = msvcrt.getwch()
        if ch in ("\x00", "\xe0"):             # arrow / function keys send two codes: ignore them
            msvcrt.getwch()
            return None
        return ch

except ImportError:                            # Linux / macOS
    import os, select, termios, tty

    _fd = sys.stdin.fileno()
    _old = None

    def setup():
        global _old
        _old = termios.tcgetattr(_fd)
        tty.setcbreak(_fd)

    def restore():
        termios.tcflush(_fd, termios.TCIFLUSH)
        termios.tcsetattr(_fd, termios.TCSADRAIN, _old)

    def get_key():
        if not select.select([_fd], [], [], 0)[0]:
            return None
        ch = os.read(_fd, 1).decode("latin-1")
        if ch == "\x1b":                       # a lone Esc = quit; Esc + more bytes = an arrow key: ignore
            extra = False
            while select.select([_fd], [], [], 0.01)[0]:
                os.read(_fd, 1)
                extra = True
            return None if extra else "\x1b"
        return ch

# ---- text -> cells ----
def glyph(ch):
    return FONT.get(ch, BLANK)

def text_w(s):
    return sum(len(glyph(ch)[0]) for ch in s) + GAP * (len(s) - 1) if s else 0

def put_text(cells, s, x, y):
    for ch in s:
        g = glyph(ch)
        for r, row in enumerate(g):
            for c, v in enumerate(row):
                if v == "X":
                    cells.add((y + r, x + c))
        x += len(g[0]) + GAP

def build_block(lines):
    """lines = list of lists of strings. Returns (cells, height); rows counted from the block's top."""
    cells, y = set(), 0
    for items in lines:
        w = sum(text_w(s) for s in items) + OPGAP * (len(items) - 1)
        x = max(0, (GRID_W - w) // 2)          # centre each line across the grid
        for s in items:
            put_text(cells, s, x, y)
            x += text_w(s) + OPGAP
        y += 5 + LINE_GAP
    return cells, len(lines) * 5 + (len(lines) - 1) * LINE_GAP

# ---- arithmetic ----
def fit_number(r):
    """Format a Decimal so it fits the grid width; falls back to scientific notation (e.g. 1E-6)."""
    if not r.is_finite():
        return "ERR"
    if r == 0:
        return "0"
    candidates = [format(r, f".{p}g") for p in range(12, 0, -1)]      # plain, then fewer digits
    candidates += [format(r, f".{p}e") for p in range(8, -1, -1)]     # then scientific
    for s in candidates:
        if "e" in s:
            mant, exp = s.split("e")
            if "." in mant:
                mant = mant.rstrip("0").rstrip(".")
            s = mant + "E" + str(int(exp))                             # "9.9998e+9" -> "9.9998E9"
        elif "." in s:
            s = s.rstrip("0").rstrip(".")
        if text_w(s) <= GRID_W:
            return s
    return "ERR"

def evaluate(a, op, b):
    try:
        x, y = Decimal(a), Decimal(b)
        r = x + y if op == "+" else x - y if op == "-" else x * y if op == "*" else x / y
    except (InvalidOperation, DivisionByZero, ZeroDivisionError):
        return "ERR"
    return fit_number(r)

# ---- flashing ----
def visibility(t):
    """0..1: how much of the text is showing at frame t of the flash cycle (dissolve in, hold, dissolve out, hidden)."""
    p = t % FLASH_PERIOD
    if p < FLASH_RAMP:
        return (p + 1) / (FLASH_RAMP + 1)
    p -= FLASH_RAMP
    if p < FLASH_ON:
        return 1.0
    p -= FLASH_ON
    if p < FLASH_RAMP:
        return 1 - (p + 1) / (FLASH_RAMP + 1)
    return 0.0

# ---- geometry for the pulse ----
CX, CY = (GRID_W - 1) / 2, (GRID_H - 1) / 2
DIST = [[math.hypot(c - CX, r - CY) for c in range(GRID_W)] for r in range(GRID_H)]
DMAX = max(max(row) for row in DIST)           # distance from the centre to the farthest corner
# The grid now fills the window, so keep every sequence about as long as it was on the old 40 x 40 grid:
# rings travel faster and the greeting rises faster on a big window (nothing changes on a small one).
SCALE = max(1.0, DMAX / 28)                    # 28 = centre-to-corner distance of the old 40 x 40 grid
PULSE_SPEED   *= SCALE
BLOOM_SPEED   *= SCALE
COLLAPSE_SPEED *= SCALE
BAND = max(BAND, 1.2 * PULSE_SPEED)            # keep the ring at least as thick as one step so it never skips a cell
INTRO_FRAMES_PER_ROW = min(INTRO_FRAMES_PER_ROW, 100 / (GRID_H + 11))     # the greeting always takes about 5 s to cross
OUTRO_FRAMES_PER_ROW = min(OUTRO_FRAMES_PER_ROW, 100 / (GRID_H + 11))
HALF = BAND / 2
MIN_DIST = min(min(row) for row in DIST)       # distance to the cell nearest the centre

class Calc:
    def __init__(self):
        self.a = self.op = self.b = ""         # first number, operator ("" = none yet), second number
        # modes: bloom -> intro -> pulse -> gap -> pulse -> input <-> pulse -> result ... ; Esc: outro -> collapse -> done
        self.mode = "bloom"
        self.theme = 0                         # index into THEMES; flips after every pulse
        self.frame = 0
        self.answer = "0"
        self.pulse_r = 0.0
        self.t_in, self.t_ans = 0, 0           # flash clocks (frames) for the typed text and for the answer
        self.u_in, self.u_ans = {}, {}         # each text cell's random "dissolve order" in the current flash
        self.grid = [[random.getrandbits(1) for _ in range(GRID_W)] for _ in range(GRID_H)]
        self.in_cells, self.in_h = set(), 0
        self.ans_cells, self.ans_h = set(), 0
        self.refresh_input()
        self.msg_cells, self.msg_h = build_block([["HELLO"], ["WORLD"]])   # the rising greeting
        self.t_msg = 0                         # frames since the greeting started rising
        self.pulse_kind = "calc"               # "intro" pulses carry no text; "calc" pulses come from "="
        self.intro_pulses_left = 0
        self.gap = 0
        self.ring = MIN_DIST - HALF - BLOOM_START_HOLD * BLOOM_SPEED   # radius of the opening (growing) / closing (shrinking) ring

    # -- the show: start, stop, and the pulse machinery --
    def start_pulse(self, kind):
        self.mode, self.pulse_r, self.pulse_kind = "pulse", -HALF, kind

    def begin_calculator(self):
        self.theme = 0                         # always start (and skip to) the normal colours
        self.mode = "input"
        self.t_in, self.u_in = 0, {}

    def begin_outro(self):
        if 2 * text_w("BYE") + OPGAP <= GRID_W:
            self.msg_cells, self.msg_h = build_block([["BYE", "BYE"], ["WORLD"]])   # BYE BYE / WORLD
        else:                                  # narrow window: stack them
            self.msg_cells, self.msg_h = build_block([["BYE"], ["BYE"], ["WORLD"]])
        self.t_msg, self.mode = 0, "outro"

    # -- what is being typed --
    def refresh_input(self):
        items = [s for s in (self.a or ("" if self.op else "0"), self.op, self.b) if s]
        one_line = sum(text_w(s) for s in items) + OPGAP * (len(items) - 1)
        lines = [[items[0]], items[1:]] if one_line > GRID_W and len(items) == 3 else [items]
        self.in_cells, self.in_h = build_block(lines)

    def _digit(self, d):
        if self.mode == "result":
            self.a = self.op = self.b = ""
            self.mode = "input"
        cur = self.b if self.op else self.a
        if d == ".":
            if "." in cur:
                return
            if cur in ("", "-"):
                cur += "0"
        elif cur == "0":
            cur = ""
        elif cur == "-0":
            cur = "-"
        if len(cur) >= MAX_LEN:
            return
        cur += d
        if self.op:
            self.b = cur
        else:
            self.a = cur

    def _operator(self, o):
        if self.mode == "result":              # carry the answer on as the first number
            self.a = "0" if self.answer == "ERR" else self.answer
            self.op, self.b, self.mode = o, "", "input"
        elif not self.op:
            if self.a == "":
                if o == "-":
                    self.a = "-"               # a leading minus sign
                else:
                    self.a, self.op = "0", o
            elif self.a != "-":
                self.op = o
        elif self.b == "":
            if o == "-":
                self.b = "-"                   # a minus sign for the second number
            else:
                self.op = o                    # change your mind about the operator

    def handle_key(self, k):
        """Returns "quit" to stop the program at once."""
        if k == "\x03":                         # Ctrl+C: leave immediately
            return "quit"
        if k in ("q", "Q", "\x1b"):
            if self.mode in ("outro", "collapse", "done"):
                return "quit"                  # pressed again while saying goodbye: leave now
            self.begin_outro()
            return None
        if self.mode in ("outro", "collapse", "done"):
            return None
        if self.mode in ("bloom", "intro", "gap") or (self.mode == "pulse" and self.pulse_kind == "intro"):
            self.begin_calculator()            # any other key skips the intro
            return None
        if self.mode == "pulse":
            return None                        # ignore typing while the pulse is travelling
        before = (self.a, self.op, self.b)
        if k in "0123456789.":
            self._digit(k)
        elif k in "+-*/xX":
            self._operator("*" if k in "xX" else k)
        elif k in ("=", "\r", "\n"):
            if self.mode == "input" and self.op and self.b not in ("", "-"):
                self.answer = evaluate(self.a, self.op, self.b)
                self.ans_cells, self.ans_h = build_block([[self.answer]])
                self.start_pulse("calc")
                self.t_ans, self.u_ans = 0, {}                 # the answer's first flash starts now
        elif k in ("\x08", "\x7f"):
            if self.mode == "input":
                if self.b:
                    self.b = self.b[:-1]
                elif self.op:
                    self.op = ""
                else:
                    self.a = self.a[:-1]
        elif k in ("c", "C"):
            self.a = self.op = self.b = ""
            self.mode = "input"
        if (self.a, self.op, self.b) != before:                # new text: let it flash in again
            self.t_in, self.u_in = 0, {}
        self.refresh_input()
        return None

    # -- one animation step --
    def step(self):
        self.frame += 1
        self.t_in += 1
        self.t_ans += 1
        if self.t_in % FLASH_PERIOD == 0:      # each flash dissolves in a fresh random order
            self.u_in = {}
        if self.t_ans % FLASH_PERIOD == 0:
            self.u_ans = {}
        for row in self.grid:                  # the background 0/1 noise
            for c in range(GRID_W):
                if random.random() < FLASH_PROB:
                    row[c] = random.getrandbits(1)
        m = self.mode
        if m == "bloom":                       # the pulse in reverse of the collapse: a ring growing out from the centre
            self.ring += BLOOM_SPEED
            if self.ring - HALF > DMAX:        # the whole background now exists: HELLO WORLD starts rising
                self.mode, self.t_msg = "intro", 0
        elif m in ("intro", "outro"):
            self.t_msg += 1
            fpr = INTRO_FRAMES_PER_ROW if m == "intro" else OUTRO_FRAMES_PER_ROW
            if self.t_msg // fpr >= GRID_H + self.msg_h:       # the text has left through the top
                if m == "intro":
                    self.intro_pulses_left = 2                 # two pulses: colours invert, then invert back
                    self.start_pulse("intro")
                else:
                    self.mode, self.ring = "collapse", DMAX + HALF + 0.5
        elif m == "gap":
            self.gap -= 1
            if self.gap <= 0:
                self.start_pulse("intro")
        elif m == "pulse":
            prev_edge = self.pulse_r + HALF
            self.pulse_r += PULSE_SPEED
            edge = self.pulse_r + HALF
            for r in range(GRID_H):            # the ring flips every 0/1 it passes over, once
                for c in range(GRID_W):
                    if prev_edge < DIST[r][c] <= edge:
                        self.grid[r][c] ^= 1
            if self.pulse_r - HALF > DMAX:     # the pulse has covered the whole grid
                self.theme = 1 - self.theme    # the new colours become the normal ones
                if self.pulse_kind == "intro":
                    self.intro_pulses_left -= 1
                    if self.intro_pulses_left > 0:
                        self.mode, self.gap = "gap", INTRO_GAP
                    else:
                        self.begin_calculator()
                else:
                    self.mode = "result"
        elif m == "collapse":                  # the pulse in reverse: a ring shrinking to the centre
            self.ring -= COLLAPSE_SPEED
            if self.ring + HALF < MIN_DIST - COLLAPSE_HOLD * COLLAPSE_SPEED:
                self.mode = "done"

    def _flashing(self, cells, h, t, u):
        """The part of a text block that is showing right now: centred, bobbing, and (if FLASH_TEXT) flashing."""
        v = visibility(t) if FLASH_TEXT else 1.0
        bob = round(BOB_AMP * math.sin(2 * math.pi * self.frame / BOB_PERIOD))
        y0 = (GRID_H - h) // 2 + bob
        shown = set()
        for r, c in cells:
            if 0 <= r + y0 < GRID_H and c < GRID_W:
                if v < 1.0:
                    if (r, c) not in u:
                        u[(r, c)] = random.random()    # this cell's place in the dissolve order
                    if u[(r, c)] >= v:
                        continue
                shown.add((r + y0, c))
        return shown

    def _rising(self, fpr):
        """The greeting (HELLO WORLD / BYE BYE WORLD) rising from below the grid to above it."""
        y0 = GRID_H - int(self.t_msg // fpr)
        return {(r + y0, c) for r, c in self.msg_cells if 0 <= r + y0 < GRID_H and c < GRID_W}

    def cell(self, r, c, in_txt, ans_txt, msg_txt=frozenset()):
        """Returns (character, colour code) for one grid cell."""
        old, new = THEMES[self.theme], THEMES[1 - self.theme]
        bit = str(self.grid[r][c])
        if self.mode in ("intro", "outro"):
            return ("1", old["fg"]) if (r, c) in msg_txt else (bit, old["bg"])
        if self.mode in ("bloom", "collapse", "done"):
            d = DIST[r][c]
            if d > self.ring + HALF:           # outside the ring: not created yet (bloom) / already deleted (collapse)
                return (" ", RESET)
            if d >= self.ring - HALF:          # on the ring
                return (bit, RING)
            return (bit, old["bg"])            # still alive inside
        if self.mode == "gap":
            return (bit, old["bg"])
        if self.mode != "pulse":
            txt = in_txt if self.mode == "input" else ans_txt
            return ("1", old["fg"]) if (r, c) in txt else (bit, old["bg"])
        d = DIST[r][c]
        if d > self.pulse_r + HALF:            # not reached yet: old colours, typed text still there
            return ("1", old["fg"]) if (r, c) in in_txt else (bit, old["bg"])
        if d < self.pulse_r - HALF:            # already swept: new colours, the answer shows
            return ("1", new["fg"]) if (r, c) in ans_txt else (bit, new["bg"])
        return (bit, RING)                     # on the wavefront

    def render(self):
        calc_text = self.mode in ("input", "result") or (self.mode == "pulse" and self.pulse_kind == "calc")
        in_txt = self._flashing(self.in_cells, self.in_h, self.t_in, self.u_in) if calc_text else set()
        ans_txt = self._flashing(self.ans_cells, self.ans_h, self.t_ans, self.u_ans) if calc_text else set()
        msg_txt = set()
        if self.mode in ("intro", "outro"):
            msg_txt = self._rising(INTRO_FRAMES_PER_ROW if self.mode == "intro" else OUTRO_FRAMES_PER_ROW)
        out = []
        for r in range(GRID_H):
            parts, cur = [], None
            for c in range(GRID_W):
                ch, style = self.cell(r, c, in_txt, ans_txt, msg_txt)
                if style != cur:               # only send a colour code when the colour changes
                    parts.append(style)
                    cur = style
                parts.append(ch)
                if c < GRID_W - 1:
                    parts.append(" ")
            out.append(f"\033[{r+1};1H" + "".join(parts) + RESET)
        help_text = HELP if calc_text else HELP_INTRO if self.mode in ("bloom", "intro", "gap", "pulse") else ""
        out.append(f"\033[{GRID_H+1};1H\033[2K\033[2m{help_text[:cols-1]}{RESET}")
        sys.stdout.write("".join(out))         # one write per frame, not one per cell
        sys.stdout.flush()

def animate():
    """Runs until the closing collapse finishes (returns True) or you force quit with Ctrl+C (returns False)."""
    calc = Calc()
    deadline = time.perf_counter()
    while True:
        while True:                            # handle every key pressed since the last frame
            k = get_key()
            if k is None:
                break
            if calc.handle_key(k) == "quit":
                return False
        calc.step()
        calc.render()
        if calc.mode == "done":
            return True
        deadline += FRAME_TIME                 # fixed rhythm: drawing time doesn't slow it down
        wait = deadline - time.perf_counter()
        if wait > 0:
            time.sleep(wait)
        else:
            deadline = time.perf_counter()

if __name__ == "__main__":
    setup()
    print("\033[2J\033[?25l", end="")
    collapsed = False
    try:
        collapsed = animate()
    except KeyboardInterrupt:
        pass
    finally:
        if collapsed:                          # everything has been deleted: leave a clean, empty screen
            print(f"{RESET}\033[2J\033[H\033[?25h", end="")
        else:
            print(f"{RESET}\033[{rows};1H\033[?25h", end="")
        restore()
        if not collapsed:
            print()
