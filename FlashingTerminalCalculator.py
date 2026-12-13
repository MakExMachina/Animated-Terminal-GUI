import sys, time, shutil, random, math
from decimal import Decimal, InvalidOperation, DivisionByZero

cols, rows = shutil.get_terminal_size()

WANT_W, WANT_H = 40, 40
GRID_W = min(WANT_W, (cols + 1) // 2)          # each cell is "0" plus a space -> 2W-1 columns
GRID_H = min(WANT_H, rows - 2)                 # leave room for the help line + cursor below the grid

FLASH_PROB   = 0.15                            # chance per frame that a cell re-rolls its 0/1
FRAME_TIME   = 0.05                            # seconds per frame
FLASH_ON     = 16                              # frames the text stays solid          (16 x 0.05 s = 0.8 s)
FLASH_OFF    = 6                               # frames it is hidden in the noise     ( 6 x 0.05 s = 0.3 s)
FLASH_RAMP   = 3                               # frames it takes to dissolve in / out (0 = hard on/off)
FLASH_PERIOD = FLASH_ON + FLASH_OFF + 2 * FLASH_RAMP
PULSE_SPEED  = 1.0                             # how many cells the pulse ring grows per frame
BAND         = 2.5                             # thickness of the ring, in cells
MAX_LEN      = 5                               # longest number you can type (characters)

# Two colour themes. Each "=" pulse swaps from one to the other.
THEMES = [
    {"bg": "\033[2;32m", "fg": "\033[1;91m"},  # dim green 0/1 noise, bold red text
    {"bg": "\033[2;31m", "fg": "\033[1;92m"},  # dim red 0/1 noise,   bold green text
]
RING  = "\033[1;97m"                           # the pulse's wavefront: bold white
RESET = "\033[0m"
HELP  = "0-9 . + - * /   = or Enter: equals   Backspace: delete   c: clear   q or Esc: quit"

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
HALF = BAND / 2

class Calc:
    def __init__(self):
        self.a = self.op = self.b = ""         # first number, operator ("" = none yet), second number
        self.mode = "input"                    # "input" -> "pulse" -> "result" -> "input" ...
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
        """Returns "quit" to stop the program."""
        if k in ("q", "Q", "\x1b", "\x03"):
            return "quit"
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
                self.mode, self.pulse_r = "pulse", -HALF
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
        if self.mode == "pulse":
            prev_edge = self.pulse_r + HALF
            self.pulse_r += PULSE_SPEED
            edge = self.pulse_r + HALF
            for r in range(GRID_H):            # the ring flips every 0/1 it passes over, once
                for c in range(GRID_W):
                    if prev_edge < DIST[r][c] <= edge:
                        self.grid[r][c] ^= 1
            if self.pulse_r - HALF > DMAX:     # the pulse has covered the whole grid
                self.mode = "result"
                self.theme = 1 - self.theme    # the new colours become the normal ones

    def _flashing(self, cells, h, t, u):
        """The part of a centred text block that is showing right now; cells dissolve into / out of the noise."""
        v = visibility(t)
        y0 = (GRID_H - h) // 2
        shown = set()
        for r, c in cells:
            if 0 <= r + y0 < GRID_H and c < GRID_W:
                if (r, c) not in u:
                    u[(r, c)] = random.random()        # this cell's place in the dissolve order
                if u[(r, c)] < v:
                    shown.add((r + y0, c))
        return shown

    def cell(self, r, c, in_txt, ans_txt):
        """Returns (character, colour code) for one grid cell."""
        old, new = THEMES[self.theme], THEMES[1 - self.theme]
        bit = str(self.grid[r][c])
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
        in_txt = self._flashing(self.in_cells, self.in_h, self.t_in, self.u_in)
        ans_txt = self._flashing(self.ans_cells, self.ans_h, self.t_ans, self.u_ans)
        out = []
        for r in range(GRID_H):
            parts, cur = [], None
            for c in range(GRID_W):
                ch, style = self.cell(r, c, in_txt, ans_txt)
                if style != cur:               # only send a colour code when the colour changes
                    parts.append(style)
                    cur = style
                parts.append(ch)
                if c < GRID_W - 1:
                    parts.append(" ")
            out.append(f"\033[{r+1};1H" + "".join(parts) + RESET)
        out.append(f"\033[{GRID_H+1};1H\033[2m{HELP[:cols-1]}{RESET}")
        sys.stdout.write("".join(out))         # one write per frame, not one per cell
        sys.stdout.flush()

def animate():
    calc = Calc()
    deadline = time.perf_counter()
    while True:
        while True:                            # handle every key pressed since the last frame
            k = get_key()
            if k is None:
                break
            if calc.handle_key(k) == "quit":
                return
        calc.step()
        calc.render()
        deadline += FRAME_TIME                 # fixed rhythm: drawing time doesn't slow it down
        wait = deadline - time.perf_counter()
        if wait > 0:
            time.sleep(wait)
        else:
            deadline = time.perf_counter()

if __name__ == "__main__":
    setup()
    print("\033[2J\033[?25l", end="")
    try:
        animate()
    except KeyboardInterrupt:
        pass
    finally:
        print(f"{RESET}\033[{GRID_H + 2};1H\033[?25h", end="")
        restore()
        if (GRID_W, GRID_H) != (WANT_W, WANT_H):
            print(f"Grid was limited to {GRID_W} x {GRID_H} by the window size. "
                  f"A full {WANT_W} x {WANT_H} grid needs at least "
                  f"{WANT_H + 2} rows and {WANT_W * 2 - 1} columns.")