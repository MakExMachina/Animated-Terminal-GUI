import sys, time, shutil, random

cols, rows = shutil.get_terminal_size()

TEXT = "HELLO WORLD"

WANT_W, WANT_H = 40, 40
GRID_W = min(WANT_W, (cols + 1) // 2)          # each cell is "0" plus a space -> 2W-1 columns
GRID_H = min(WANT_H, rows - 2)                 # leave room for the cursor below the grid

FLASH_PROB = 0.15                              # chance per frame that a cell re-rolls its 0/1
FRAME_TIME = 0.1                               # seconds per frame (text moves up 1 row per frame)

NOISE = "\033[2;32m"                           # dim green for the random 0/1 background
HOT   = "\033[1;91m"                           # bold bright red for the text
RESET = "\033[0m"

# ---- 5 x 5 font: "X" = lit cell ----
FONT = {
    "H": ["X...X",
          "X...X",
          "XXXXX",
          "X...X",
          "X...X"],
    "E": ["XXXXX",
          "X....",
          "XXXX.",
          "X....",
          "XXXXX"],
    "L": ["X....",
          "X....",
          "X....",
          "X....",
          "XXXXX"],
    "O": [".XXX.",
          "X...X",
          "X...X",
          "X...X",
          ".XXX."],
    "W": ["X...X",
          "X...X",
          "X.X.X",
          "XX.XX",
          "X...X"],
    "R": ["XXXX.",
          "X...X",
          "XXXX.",
          "X..X.",
          "X...X"],
    "D": ["XXXX.",
          "X...X",
          "X...X",
          "X...X",
          "XXXX."],
}
BLANK = ["....."] * 5                           # used for any letter not in FONT yet
GLYPH = 5                                      # glyph width and height
LETTER_GAP, SPACE_W, LINE_GAP = 1, 3, 1        # blank cells between letters / words / lines

# ---- non-blocking "was a key pressed?" for Windows and Linux/macOS ----
try:
    import msvcrt                              # Windows

    def setup():
        pass

    def restore():
        while msvcrt.kbhit():
            msvcrt.getch()

    def key_pressed():
        return msvcrt.kbhit()

except ImportError:                            # Linux / macOS
    import select, termios, tty

    _fd = sys.stdin.fileno()
    _old = None

    def setup():
        global _old
        _old = termios.tcgetattr(_fd)
        tty.setcbreak(_fd)

    def restore():
        termios.tcflush(_fd, termios.TCIFLUSH)
        termios.tcsetattr(_fd, termios.TCSADRAIN, _old)

    def key_pressed():
        return bool(select.select([sys.stdin], [], [], 0)[0])

# ---- turn TEXT into a block of (row, col) cells: wrapped, centered across, row 0 = top of the block ----
def word_width(w):
    return len(w) * GLYPH + (len(w) - 1) * LETTER_GAP

def line_width(words):
    return sum(word_width(w) for w in words) + SPACE_W * (len(words) - 1)

def text_block(text):
    """Returns (cells, height). Rows are counted from the top of the text block itself."""
    lines, cur = [], []
    for w in text.upper().split():             # wrap whole words so they fit the grid width
        if cur and line_width(cur + [w]) > GRID_W:
            lines.append(cur)
            cur = [w]
        else:
            cur = cur + [w]
    if cur:
        lines.append(cur)

    cells = set()
    for i, words in enumerate(lines):
        x = max(0, (GRID_W - line_width(words)) // 2)   # center each line across the grid
        y = i * (GLYPH + LINE_GAP)
        for w in words:
            for ch in w:
                for r, rowstr in enumerate(FONT.get(ch, BLANK)):
                    for c, v in enumerate(rowstr):
                        if v == "X" and x + c < GRID_W:
                            cells.add((y + r, x + c))
                x += GLYPH + LETTER_GAP
            x += SPACE_W - LETTER_GAP          # a word gap replaces the last letter gap
    height = len(lines) * GLYPH + (len(lines) - 1) * LINE_GAP
    return cells, height

BLOCK, BLOCK_H = text_block(TEXT)

def lit_cells(shift):
    """Cells lit when the top of the text block is at grid row `shift` (clipped to the grid)."""
    return {(r + shift, c) for r, c in BLOCK if 0 <= r + shift < GRID_H}

# ---- the grid: every cell holds a 0 or 1 and re-rolls at random ----
grid = [[random.getrandbits(1) for _ in range(GRID_W)] for _ in range(GRID_H)]

def flash():
    for row in grid:
        for c in range(GRID_W):
            if random.random() < FLASH_PROB:
                row[c] = random.getrandbits(1)

def render(lit):
    out = []
    for r in range(GRID_H):
        cells = [f"{HOT}1{NOISE}" if (r, c) in lit else str(grid[r][c])
                 for c in range(GRID_W)]
        out.append(f"\033[{r+1};1H{NOISE}" + " ".join(cells) + RESET)
    sys.stdout.write("".join(out))             # one write per frame, not one per cell
    sys.stdout.flush()

def animate():
    deadline = time.perf_counter()
    while True:
        for shift in range(GRID_H, -BLOCK_H - 1, -1):    # starts fully below the grid, ends fully above it
            flash()
            render(lit_cells(shift))
            deadline += FRAME_TIME                       # fixed rhythm: drawing time doesn't slow it down
            wait = deadline - time.perf_counter()
            if wait > 0:
                time.sleep(wait)
            else:
                deadline = time.perf_counter()           # fell behind: don't try to catch up
            if key_pressed():
                return

if __name__ == "__main__":
    setup()
    print("\033[2J\033[?25l", end="")
    try:
        animate()
    except KeyboardInterrupt:
        pass
    finally:
        print(f"{RESET}\033[{GRID_H + 1};1H\033[?25h", end="")
        restore()
        if (GRID_W, GRID_H) != (WANT_W, WANT_H):
            print(f"Grid was limited to {GRID_W} x {GRID_H} by the window size. "
                  f"A full {WANT_W} x {WANT_H} grid needs at least "
                  f"{WANT_H + 2} rows and {WANT_W * 2 - 1} columns.")