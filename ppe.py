import cv2, numpy as np, json, os, csv, copy, hashlib, time, datetime as dt
from database import Database

W, H, SB, WIN = 1100, 680, 210, "PPE Visualizer | Capixer Tech Corp."
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
LOGO_PATH = os.path.join(BASE_DIR, "ppe_logo.png")
BG_PATH = os.path.join(BASE_DIR, "background.png")
D = "ppe_data"
for p in ("captures", "avatars"): os.makedirs(f"{D}/{p}", exist_ok=True)
F = cv2.FONT_HERSHEY_SIMPLEX
BRANCHES, GENDERS = ["Main", "North", "South", "East", "West"], ["Male", "Female", "Other"]
PK = ["helmet", "vest", "goggles", "mask", "gloves"]
LBL = dict(helmet="Safety Helmet", vest="Safety Vest", goggles="Safety Goggles", mask="Face Mask", gloves="Gloves")
GREEN, ORANGE, RED = (86, 205, 120), (0, 160, 255), (60, 70, 235)
COL = dict(SAFE=GREEN, PASSED=ORANGE, DANGER=RED, NONE=(150, 150, 150))
ACC = [(0, 140, 235), (90, 190, 90), (210, 90, 200), (245, 170, 40), (102, 209, 255), (201, 201, 20)]  # BGR: orange, green, magenta, sky, amber, teal
DEF = dict(dark=True, lang="English", accent=0, font=12, req={k: True for k in PK})
TR = {"Home": "Tahanan", "Detection": "Deteksyon", "Records": "Talaan", "Profile Info": "Impormasyon",
      "Settings": "Mga Setting", "Logout": "Mag-logout", "Welcome Back": "Maligayang Pagbabalik",
      "Employee": "Empleyado", "Announcement": "Anunsyo", "Start Detection": "Simulan ang Deteksyon",
      "Attendance": "Pagdalo", "Live Camera": "Live Camera", "Result": "Resulta", "Edit Profile": "I-edit ang Profile"}
CAM_W, CAM_H = 1280, 720        # requested HD capture resolution
DET_W = 960                     # detection preprocessing width (full-res frame is kept for display/saving)


def load(n, d):
    try: return json.load(open(f"{D}/{n}.json"))
    except Exception: return d
def save(n, o): json.dump(o, open(f"{D}/{n}.json", "w"), indent=1)
def hp(salt, pw): return hashlib.sha256((salt + pw).encode()).hexdigest()

def read_img(p):  # works with spaces / non-ASCII paths on Windows (.jpg .jpe .png .bmp ...)
    try: return cv2.imdecode(np.fromfile(p, np.uint8), cv2.IMREAD_COLOR)
    except Exception: return None

def load_logo():  # keep the alpha channel so the logo composites transparently
    try: return cv2.imread(LOGO_PATH, cv2.IMREAD_UNCHANGED)
    except Exception: return None

def pick_image():  # native "Open file" dialog (tkinter ships with Python)
    try:
        import tkinter as tk
        from tkinter import filedialog
        r = tk.Tk(); r.withdraw(); r.attributes("-topmost", True)
        p = filedialog.askopenfilename(title="Select an image", filetypes=[("Images", "*.jpg *.jpeg *.jpe *.png *.bmp *.webp"), ("All files", "*.*")])
        r.destroy(); return p
    except Exception: return ""


def blend(c, other, f):  # mix two BGR colours: f=0 -> c, f=1 -> other
    return tuple(int(a * (1 - f) + b * f) for a, b in zip(c, other))

def _rr_outline(im, r, rad, col, th=1):
    x, y, w, h = r; rad = max(1, min(int(rad), w // 2, h // 2))
    cv2.line(im, (x + rad, y), (x + w - rad, y), col, th, cv2.LINE_AA)
    cv2.line(im, (x + rad, y + h), (x + w - rad, y + h), col, th, cv2.LINE_AA)
    cv2.line(im, (x, y + rad), (x, y + h - rad), col, th, cv2.LINE_AA)
    cv2.line(im, (x + w, y + rad), (x + w, y + h - rad), col, th, cv2.LINE_AA)
    for (cx, cy), a0 in (((x + rad, y + rad), 180), ((x + w - rad, y + rad), 270),
                         ((x + rad, y + h - rad), 90), ((x + w - rad, y + h - rad), 0)):
        cv2.ellipse(im, (cx, cy), (rad, rad), 0, a0, a0 + 90, col, th, cv2.LINE_AA)

def rrect(im, r, rad, fill=None, line=None, lth=1, shadow=0):  # device-space rounded rect
    x, y, w, h = r; rad = max(1, min(int(rad), w // 2, h // 2))
    if shadow and fill is not None:
        so = (x + shadow, y + shadow, w, h)
        cv2.rectangle(im, (so[0] + rad, so[1]), (so[0] + w - rad, so[1] + h), (22, 22, 26), -1)
        cv2.rectangle(im, (so[0], so[1] + rad), (so[0] + w, so[1] + h - rad), (22, 22, 26), -1)
        for cx, cy in ((so[0] + rad, so[1] + rad), (so[0] + w - rad, so[1] + rad),
                       (so[0] + rad, so[1] + h - rad), (so[0] + w - rad, so[1] + h - rad)):
            cv2.circle(im, (cx, cy), rad, (22, 22, 26), -1)
    if fill is not None:
        cv2.rectangle(im, (x + rad, y), (x + w - rad, y + h), fill, -1)
        cv2.rectangle(im, (x, y + rad), (x + w, y + h - rad), fill, -1)
        for cx, cy in ((x + rad, y + rad), (x + w - rad, y + rad),
                       (x + rad, y + h - rad), (x + w - rad, y + h - rad)):
            cv2.circle(im, (cx, cy), rad, fill, -1)
    if line is not None: _rr_outline(im, r, rad, line, lth)

def paste_alpha(c, rgba, x, y):  # alpha-composite an RGBA patch onto canvas at device (x, y), clipped to canvas
    h, w = rgba.shape[:2]
    if h <= 0 or w <= 0: return
    x0, y0 = max(0, x), max(0, y)
    x1, y1 = min(c.shape[1], x + w), min(c.shape[0], y + h)
    if x1 <= x0 or y1 <= y0: return
    sub = rgba[y0 - y:y1 - y, x0 - x:x1 - x]
    roi = c[y0:y1, x0:x1]
    a = sub[:, :, 3:4].astype(np.float32) / 255.0
    c[y0:y1, x0:x1] = (sub[:, :, :3].astype(np.float32) * a + roi.astype(np.float32) * (1 - a)).astype(np.uint8)


def hero(w, h, acc, icon=True):  # generated "image overlay": diagonal gradient + sheen + hard-hat glyph
    y, x = np.mgrid[0:h, 0:w].astype(np.float32)
    g = (x / w) * .7 + (y / h) * .3
    base = np.array(acc, np.float32); dark = base * .42
    im = (dark[None, None, :] + (base - dark)[None, None, :] * g[:, :, None]).astype(np.uint8)
    ov = im.copy()
    for i in range(-h, w, 150): cv2.line(ov, (i, 0), (i + h, h), (255, 255, 255), 30)
    im = cv2.addWeighted(im, .92, ov, .08, 0)
    if icon:
        cx, cy = w // 2, h // 2
        rim = tuple(min(255, int(c * 1.3 + 35)) for c in acc)
        cv2.ellipse(im, (cx, cy), (105, 92), 0, 180, 360, rim, -1)
        cv2.rectangle(im, (cx - 142, cy - 2), (cx + 142, cy + 24), rim, -1)
        cv2.rectangle(im, (cx - 16, cy - 92), (cx + 16, cy - 2), rim, -1)
    return im


def site_scene(w, h):
    """Flat-style PPE work-site illustration: a construction worker (crane + steel frame)
    and a mining worker (lamp helmet + mine entrance), both in full PPE. Drawn once per size."""
    im = np.zeros((h, w, 3), np.uint8)
    gy = int(h * .84)  # ground line
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    t = (yy / max(1, h))[:, :, None]
    top = np.array((216, 168, 92), np.float32); bot = np.array((235, 220, 190), np.float32)
    im[:] = (top[None, None, :] * (1 - t) + bot[None, None, :] * t).astype(np.uint8)

    def glow(cx, cy, r, col, strength=.55):
        ov = im.copy(); cv2.circle(ov, (int(cx), int(cy)), int(r), col, -1)
        ov = cv2.GaussianBlur(ov, (0, 0), max(2.0, r * .35))
        m = np.zeros((h, w), np.float32); cv2.circle(m, (int(cx), int(cy)), int(r), 1.0, -1)
        m = cv2.GaussianBlur(m, (0, 0), max(2.0, r * .35)) * strength
        im[:] = (ov.astype(np.float32) * m[:, :, None] + im.astype(np.float32) * (1 - m[:, :, None])).astype(np.uint8)

    # sun + clouds
    glow(w * .84, h * .15, min(w, h) * .09, (150, 225, 250), .8)
    cv2.circle(im, (int(w * .84), int(h * .15)), max(2, int(min(w, h) * .045)), (170, 240, 255), -1)
    for cxr, cyr, rr in ((.16, .12, .035), (.24, .10, .028), (.55, .09, .03), (.63, .11, .022)):
        cv2.ellipse(im, (int(w * cxr), int(h * cyr)), (int(min(w, h) * rr * 2.2), int(min(w, h) * rr)), 0, 0, 360, (255, 255, 255), -1)

    th = max(2, int(min(w, h) * .006))
    # distant buildings
    for bx, bw_, bh_ in ((.02, .08, .13), (.11, .06, .09), (.18, .07, .16)):
        x0, x1, y1 = int(w * bx), int(w * (bx + bw_)), gy - int(h * bh_)
        cv2.rectangle(im, (x0, y1), (x1, gy), (186, 178, 168), -1)
        for wy in range(y1 + 8, gy - 6, max(4, int(h * .03))):
            for wx in range(x0 + 5, x1 - 4, max(4, int(w * .02))):
                cv2.rectangle(im, (wx, wy), (wx + 3, wy + 4), (150, 145, 140), -1)
    # tower crane (left)
    YEL = (40, 185, 235)
    mx = int(w * .10); topy = gy - int(h * .44)
    cv2.rectangle(im, (mx - th, topy), (mx + th, gy - int(h * .10)), YEL, -1)
    for ly in range(topy + 10, gy - int(h * .10), max(6, int(h * .05))):
        cv2.line(im, (mx - th * 2, ly), (mx + th * 2, ly + int(h * .03)), YEL, th)
    jx1, jx0 = int(w * .31), int(w * .035)
    cv2.line(im, (jx0, topy), (jx1, topy), YEL, th * 2)
    cv2.line(im, (mx, topy - int(h * .035)), (jx1, topy), YEL, th)
    cv2.line(im, (mx, topy - int(h * .035)), (jx0, topy), YEL, th)
    cv2.rectangle(im, (jx0 - th, topy), (jx0 + th * 3, topy + int(h * .045)), YEL, -1)
    tx = int(w * .24); ty2 = topy + int(h * .13)
    cv2.line(im, (tx, topy), (tx, ty2), (60, 60, 60), th)
    cv2.rectangle(im, (tx - int(w * .035), ty2), (tx + int(w * .035), ty2 + int(h * .025)), (80, 90, 170), -1)
    cv2.line(im, (tx - int(w * .035), ty2 + int(h * .012)), (tx + int(w * .035), ty2 + int(h * .012)), (60, 60, 60), th)
    # steel frame building under crane
    fx0, fy1 = int(w * .14), gy - int(h * .22)
    for cxp in (fx0, fx0 + int(w * .07), fx0 + int(w * .14)):
        cv2.rectangle(im, (cxp, fy1), (cxp + th * 2, gy - int(h * .07)), (140, 140, 150), -1)
    for fl in (fy1, fy1 + int(h * .09), fy1 + int(h * .18)):
        cv2.rectangle(im, (fx0, fl), (fx0 + int(w * .14) + th * 2, fl + th * 2), (140, 140, 150), -1)

    # mine entrance (right): timber-framed tunnel with rock pile
    mcx = int(w * .855); mw = int(w * .13); my1 = gy - int(h * .26)
    cv2.rectangle(im, (mcx - mw // 2, my1 + int(h * .10)), (mcx + mw // 2, gy), (48, 44, 42), -1)
    cv2.ellipse(im, (mcx, my1 + int(h * .10)), (mw // 2, int(h * .10)), 0, 180, 360, (48, 44, 42), -1)
    cv2.rectangle(im, (mcx - int(mw * .36), my1 + int(h * .16)), (mcx + int(mw * .36), gy), (12, 12, 14), -1)
    cv2.ellipse(im, (mcx, my1 + int(h * .16)), (int(mw * .36), int(h * .08)), 0, 180, 360, (12, 12, 14), -1)
    TIM = (64, 98, 140)
    cv2.rectangle(im, (mcx - mw // 2 - th * 2, my1 + int(h * .08)), (mcx - mw // 2 + th, gy), TIM, -1)
    cv2.rectangle(im, (mcx + mw // 2 - th, my1 + int(h * .08)), (mcx + mw // 2 + th * 2, gy), TIM, -1)
    cv2.rectangle(im, (mcx - mw // 2 - th * 2, my1 + int(h * .04)), (mcx + mw // 2 + th * 2, my1 + int(h * .04) + th * 3), TIM, -1)
    for i, (rx, rw) in enumerate(((-.11, .05), (-.05, .04), (.01, .055), (.07, .045), (.12, .035))):
        cv2.ellipse(im, (mcx + int(w * rx), gy - int(h * .012)), (int(w * rw), int(h * .018)), 0, 0, 360, (150, 150, 155) if i % 2 else (128, 128, 134), -1)

    # ground
    cv2.rectangle(im, (0, gy), (w, h), (104, 118, 132), -1)
    cv2.rectangle(im, (0, gy), (w, gy + max(2, int(h * .008))), (88, 100, 114), -1)
    for gx, gl in ((.08, .05), (.3, .07), (.55, .06), (.75, .05), (.9, .04)):
        cv2.line(im, (int(w * gx), gy + int(h * .035)), (int(w * (gx + gl)), gy + int(h * .035)), (92, 104, 118), th)

    # traffic cones
    for ccx in (int(w * .055), int(w * .945)):
        chh = int(h * .075)
        pts = np.array([(ccx - int(w * .016), gy + int(h * .045)), (ccx + int(w * .016), gy + int(h * .045)),
                        (ccx + int(w * .006), gy + int(h * .045) - chh), (ccx - int(w * .006), gy + int(h * .045) - chh)], np.int32)
        cv2.fillPoly(im, [pts], (40, 130, 245))
        cv2.rectangle(im, (ccx - int(w * .005), gy + int(h * .045) - int(chh * .62)), (ccx + int(w * .005), gy + int(h * .045) - int(chh * .42)), (255, 255, 255), -1)
        cv2.rectangle(im, (ccx - int(w * .02), gy + int(h * .045) - 3), (ccx + int(w * .02), gy + int(h * .045)), (40, 110, 210), -1)

    def worker(cx, Hpx, helmet, vest, skin, lamp=False, tool="wrench"):
        u = Hpx / 100.0; by = gy
        def P(a, b): return (int(cx + a * u), int(by + b * u))
        # ground shadow
        cv2.ellipse(im, P(0, -1), (max(2, int(27 * u)), max(1, int(5 * u))), 0, 0, 360, (86, 98, 110), -1)
        PANTS = (56, 56, 62)
        cv2.rectangle(im, P(-16, -42), P(-3, -3), PANTS, -1); cv2.rectangle(im, P(3, -42), P(16, -3), PANTS, -1)
        cv2.rectangle(im, P(-17, -5), P(-2, 0), (30, 30, 34), -1); cv2.rectangle(im, P(2, -5), P(17, 0), (30, 30, 34), -1)
        # arms (behind torso)
        SHIRT = (112, 96, 82); ath = max(1, int(9 * u))
        if tool == "wrench":
            cv2.line(im, P(-19, -72), P(-30, -38), SHIRT, ath, cv2.LINE_AA)
            cv2.circle(im, P(-30, -36), max(1, int(5 * u)), skin, -1)
            cv2.line(im, P(19, -72), P(33, -86), SHIRT, ath, cv2.LINE_AA)
            cv2.circle(im, P(34, -87), max(1, int(5 * u)), skin, -1)
            cv2.line(im, P(34, -87), P(40, -100), (165, 165, 170), max(1, int(4 * u)), cv2.LINE_AA)
            cv2.circle(im, P(41, -101), max(1, int(4 * u)), (165, 165, 170), max(1, int(2 * u)))
        else:  # mining: lantern in left hand, pickaxe in right
            cv2.line(im, P(-19, -72), P(-29, -52), SHIRT, ath, cv2.LINE_AA)
            cv2.circle(im, P(-29, -50), max(1, int(5 * u)), skin, -1)
            lxp, lyp = P(-29, -50)
            cv2.rectangle(im, (lxp - int(6 * u), lyp - int(2 * u)), (lxp + int(6 * u), lyp + int(12 * u)), (45, 45, 50), -1)
            glow(lxp, lyp + int(5 * u), max(3, int(9 * u)), (120, 215, 255), .75)
            cv2.circle(im, (lxp, lyp + int(5 * u)), max(1, int(3 * u)), (160, 235, 255), -1)
            cv2.line(im, (lxp - int(4 * u), lyp - int(2 * u)), (lxp, lyp - int(7 * u)), (45, 45, 50), max(1, int(2 * u)))
            cv2.line(im, (lxp + int(4 * u), lyp - int(2 * u)), (lxp, lyp - int(7 * u)), (45, 45, 50), max(1, int(2 * u)))
            cv2.line(im, P(19, -72), P(27, -44), SHIRT, ath, cv2.LINE_AA)
            cv2.circle(im, P(27, -42), max(1, int(5 * u)), skin, -1)
            cv2.line(im, P(27, -42), P(38, -22), (70, 105, 150), max(1, int(4 * u)), cv2.LINE_AA)
            cv2.ellipse(im, P(38, -24), (max(2, int(11 * u)), max(2, int(7 * u))), -25, 200, 340, (150, 150, 158), max(1, int(4 * u)))
        # torso (hi-vis vest) + reflective stripes
        poly = np.array([P(-20, -78), P(20, -78), P(17, -40), P(-17, -40)], np.int32)
        cv2.fillPoly(im, [poly], vest)
        SIL = (215, 215, 215)
        cv2.line(im, P(-19, -66), P(19, -66), SIL, max(1, int(4 * u)), cv2.LINE_AA)
        cv2.line(im, P(-18, -52), P(18, -52), SIL, max(1, int(4 * u)), cv2.LINE_AA)
        cv2.line(im, P(0, -78), P(0, -40), blend(vest, (0, 0, 0), .25), max(1, int(2 * u)), cv2.LINE_AA)
        # head + goggles + smile (head centre -88u, radius 11u; hat sits on top)
        hy = -88 * u
        cv2.circle(im, P(0, hy / u), max(2, int(11 * u)), skin, -1)
        cv2.rectangle(im, (int(cx - 8 * u), int(by + hy - 1 * u)), (int(cx + 8 * u), int(by + hy + 3 * u)), (32, 32, 36), -1)
        cv2.ellipse(im, P(0, hy / u + 4), (max(1, int(4 * u)), max(1, int(3 * u))), 0, 20, 160, (90, 60, 50), max(1, int(1.5 * u)))
        # hard hat: dome + brim + ridge (+ mining lamp)
        cv2.ellipse(im, P(0, hy / u - 4), (max(2, int(13 * u)), max(2, int(10 * u))), 0, 180, 360, helmet, -1)
        cv2.rectangle(im, P(-16, hy / u - 6), P(16, hy / u - 3), blend(helmet, (0, 0, 0), .18), -1)
        cv2.rectangle(im, P(-3, hy / u - 14), P(3, hy / u - 7), blend(helmet, (0, 0, 0), .12), -1)
        if lamp:
            glow(cx, by + hy - 8 * u, max(3, int(8 * u)), (170, 240, 255), .8)
            cv2.circle(im, P(0, hy / u - 8), max(1, int(3.5 * u)), (200, 250, 255), -1)

    worker(w * .34, h * .52, (40, 200, 240), (45, 130, 245), (125, 165, 205), lamp=False, tool="wrench")
    worker(w * .645, h * .52, (245, 245, 245), (60, 225, 195), (110, 150, 195), lamp=True, tool="lantern")
    # toolbox at worker 1's feet
    tbx, tby = int(w * .25), gy - int(h * .02)
    cv2.rectangle(im, (tbx, tby), (tbx + int(w * .055), tby + int(h * .032)), (50, 60, 205), -1)
    cv2.rectangle(im, (tbx + int(w * .012), tby - int(h * .012)), (tbx + int(w * .043), tby), (120, 120, 125), int(max(1, min(w, h) * .004)))
    return im


AV = {}
def avatar(uid, size):
    if (uid, size) not in AV:
        p = f"{D}/avatars/{uid}.png"; im = cv2.imread(p) if os.path.exists(p) else None
        if im is None:
            im = np.full((256, 256, 3), (90, 90, 96), np.uint8)
            cv2.circle(im, (128, 100), 48, (200, 200, 205), -1); cv2.ellipse(im, (128, 260), (90, 100), 0, 180, 360, (200, 200, 205), -1)
        AV[(uid, size)] = cv2.resize(im, (size, size))
    return AV[(uid, size)]

def paste_circle(c, im, cx, cy):
    n = im.shape[0]; m = np.zeros((n, n), np.uint8); cv2.circle(m, (n // 2, n // 2), n // 2, 255, -1)
    roi = c[cy - n // 2:cy - n // 2 + n, cx - n // 2:cx - n // 2 + n]
    if roi.shape[:2] == (n, n): roi[m > 0] = im[m > 0]
    cv2.circle(c, (cx, cy), n // 2, (200, 200, 200), max(1, n // 85))

def paste_fit(c, img, r):
    x, y, w, h = r; ih, iw = img.shape[:2]; k = min(w / iw, h / ih); nw, nh = int(iw * k), int(ih * k)
    oy, ox = y + (h - nh) // 2, x + (w - nw) // 2; c[oy:oy + nh, ox:ox + nw] = cv2.resize(img, (nw, nh))

def tight(m, r):  # tight bounding square around the real coloured pixels inside region r
    sub = np.ascontiguousarray(m[r[1]:r[1] + r[3], r[0]:r[0] + r[2]])
    cs = [c for c in cv2.findContours(sub, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)[-2] if cv2.contourArea(c) > 40]
    if not cs: return r
    b = cv2.boundingRect(np.vstack(cs)); return (r[0] + b[0], r[1] + b[1], b[2], b[3])

def tag(o, t, x, y, c):  # filled pill label tag (drawn on a detection frame, not the UI canvas)
    (w, h), _ = cv2.getTextSize(t, F, .5, 1); y = max(h + 9, y)
    rrect(o, (x, y - h - 9, w + 16, h + 9), 7, fill=c)
    cv2.putText(o, t, (x + 8, y - 4), F, .5, (255, 255, 255), 1, cv2.LINE_AA)


class Detector:
    """Classical PPE detection built on Haar cascades (face anchor + eye cross-check)
    plus HSV colour evidence. Tune thresholds in self.T for your lighting/PPE colours."""

    def __init__(s):
        c = cv2.data.haarcascades
        s.face = cv2.CascadeClassifier(c + "haarcascade_frontalface_default.xml")
        s.eye = cv2.CascadeClassifier(c + "haarcascade_eye.xml")
        s._clahe = cv2.createCLAHE(2.0, (8, 8))
        # goggles score = dark coverage of the Haar eye boxes x nose-bridge factor.
        # A bare face has dark pixels only in the pupils (small) and none on the bridge,
        # so its score stays near 0 even though the eye cascade found the eyes.
        s.T = dict(helmet=.30, vest=.22, goggles=.13, mask=.65, gloves=.12)

    def prep(s, img):  # resize -> blur -> CLAHE lighting normalisation
        h, w = img.shape[:2]; img = cv2.GaussianBlur(cv2.resize(img, (DET_W, max(1, int(h * DET_W / w)))), (3, 3), 0)
        l, a, b = cv2.split(cv2.cvtColor(img, cv2.COLOR_BGR2LAB))
        return cv2.cvtColor(cv2.merge((s._clahe.apply(l), a, b)), cv2.COLOR_LAB2BGR)

    def masks(s, img):
        hsv = cv2.cvtColor(img, cv2.COLOR_BGR2HSV); k = np.ones((3, 3), np.uint8)
        cl = lambda m: cv2.morphologyEx(cv2.morphologyEx(m, cv2.MORPH_OPEN, k), cv2.MORPH_CLOSE, k)
        skin = cl(cv2.inRange(cv2.cvtColor(img, cv2.COLOR_BGR2YCrCb), (0, 133, 77), (255, 173, 127))); ns = cv2.bitwise_not(skin)
        sat = cv2.inRange(hsv, (0, 110, 100), (179, 255, 255)); wh = cv2.inRange(hsv, (0, 0, 200), (179, 40, 255))
        hv = cv2.inRange(hsv, (5, 140, 130), (45, 255, 255)); a = cv2.bitwise_and
        dk = cv2.inRange(hsv, (0, 0, 0), (179, 255, 75))  # dark lenses / frames
        return dict(skin=skin, ns=ns, bright=cl(a(cv2.bitwise_or(sat, wh), ns)), hivis=cl(a(hv, ns)),
                    color=cl(a(sat, ns)), dark=cl(a(dk, ns)))

    def _eyes(s, g, x, y, w, h):  # Haar eye cascade, filtered to plausible eye positions/sizes
        raw = s.eye.detectMultiScale(g[y:y + int(.6 * h), x:x + w], 1.1, 7, minSize=(max(8, w // 9),) * 2)
        boxes = []
        for ex, ey, ew, eh in raw:
            bx_, by_ = x + int(ex), y + int(ey); cxp, cyp = bx_ + ew / 2, by_ + eh / 2
            if not (x + .08 * w <= cxp <= x + .92 * w): continue
            if not (y + .15 * h <= cyp <= y + .60 * h): continue
            if not (.10 * w <= ew <= .50 * w): continue
            boxes.append((bx_, by_, int(ew), int(eh)))
        boxes.sort(key=lambda b: -b[2]); boxes = boxes[:2]
        return sorted(boxes, key=lambda b: b[0])

    def run(s, img):
        img = s.prep(img); Hh, Ww = img.shape[:2]
        g = cv2.equalizeHist(cv2.cvtColor(img, cv2.COLOR_BGR2GRAY))
        fs = s.face.detectMultiScale(g, 1.10, 6, minSize=(60, 60))
        if not len(fs): return img, None
        x, y, w, h = max(fs, key=lambda f: f[2] * f[3]); M = s.masks(img)
        def bx(a, b, c, d):
            a, b, c, d = max(0, int(a)), max(0, int(b)), min(Ww, int(c)), min(Hh, int(d)); return (a, b, max(1, c - a), max(1, d - b))
        rt = lambda m, r: cv2.countNonZero(m[r[1]:r[1] + r[3], r[0]:r[0] + r[2]]) / float(r[2] * r[3])
        eyes = s._eyes(g, x, y, w, h)
        if eyes:
            ey0 = min(e[1] for e in eyes); ey1 = max(e[1] + e[3] for e in eyes)
        else:
            ey0, ey1 = y + .27 * h, y + .48 * h
        RG = bx(x + .05 * w, ey0 - .10 * h, x + .95 * w, ey1 + .12 * h)  # eye band (excludes hairline)
        def padbox(e):
            px, py = int(e[2] * .3), int(e[3] * .45)
            return bx(e[0] - px, e[1] - py, e[0] + e[2] + px, e[1] + e[3] + py)
        cov = (sum(rt(M["dark"], padbox(e)) for e in eyes) / len(eyes)) if eyes else rt(M["dark"], RG)
        eym = (ey0 + ey1) / 2
        br = rt(M["dark"], bx(x + .40 * w, eym - .08 * h, x + .60 * w, eym + .14 * h))  # nose bridge
        gog = cov * (0.25 + 0.75 * min(1.0, br / 0.30))
        R = dict(helmet=bx(x - .1 * w, y - .75 * h, x + 1.1 * w, y + .12 * h), goggles=RG,
                 mask=bx(x + .1 * w, y + .58 * h, x + .9 * w, y + h), vest=bx(x - .9 * w, y + 1.4 * h, x + 1.9 * w, y + 3.6 * h),
                 gloves=[bx(x - 2.3 * w, y + 2.2 * h, x - .9 * w, y + 4.8 * h), bx(x + 1.9 * w, y + 2.2 * h, x + 3.3 * w, y + 4.8 * h)],
                 body=bx(x - w, y - .75 * h, x + 2 * w, y + 4.8 * h))
        sc = dict(helmet=rt(M["bright"], R["helmet"]), vest=rt(M["hivis"], R["vest"]),
                  goggles=gog, mask=rt(M["ns"], R["mask"]),
                  gloves=max([max(rt(M["color"], r), .5 * rt(M["dark"], r)) for r in R["gloves"] if rt(M["skin"], r) < .08] or [0]))
        bm = dict(helmet="bright", vest="hivis", gloves="color", goggles="dark"); B = {}
        for k in PK:
            rs = R[k] if isinstance(R[k], list) else [R[k]]; B[k] = [tight(M[bm[k]], r) if k in bm else r for r in rs]
        return img, dict(face=(x, y, w, h), rects=R, boxes=B, score=sc, eyes=int(len(eyes)),
                         found={k: sc[k] > s.T[k] for k in PK})

    @staticmethod
    def verdict(found, req):
        # Classify using the number of required PPE items detected:
        # all required items = SAFE; 3 or more but incomplete = PASSED;
        # 0-2 detected = DANGER. Missing items are always returned for the report.
        need = [k for k in PK if req.get(k, True)]
        detected = [k for k in need if found.get(k, False)]
        miss = [k for k in need if not found.get(k, False)]
        if not need: return "DANGER", []
        if len(detected) == len(need): return "SAFE", []
        if len(detected) >= 3: return "PASSED", miss
        return "DANGER", miss

    def draw(s, img, res, req):
        o = img.copy()
        if not res:
            cv2.rectangle(o, (0, 0), (o.shape[1], 34), COL["NONE"], -1)
            cv2.putText(o, "No person detected", (10, 24), F, .7, (255, 255, 255), 2, cv2.LINE_AA); return o
        st, _ = s.verdict(res["found"], req); R = res["rects"]; b = R["body"]
        cv2.rectangle(o, (b[0], b[1]), (b[0] + b[2], b[1] + b[3]), COL[st], 2)
        for k in PK:
            ok = res["found"][k]
            if not ok and not req[k]: continue
            c = GREEN if ok else RED; rs = res["boxes"][k] if ok else (R[k] if isinstance(R[k], list) else [R[k]])
            for r in rs: cv2.rectangle(o, (r[0], r[1]), (r[0] + r[2], r[1] + r[3]), c, 2 if ok else 1)
            r = rs[0]; tag(o, f"{LBL[k]}: {'OK' if ok else 'MISSING'}", r[0], r[1] + r[3] + 18 if k == "mask" else r[1], c)
        cv2.rectangle(o, (0, 0), (o.shape[1], 34), COL[st], -1)
        cv2.putText(o, st, (10, 24), F, .7, (255, 255, 255), 2, cv2.LINE_AA)
        return o


class App:
    def __init__(s):
        # MySQL is the source of truth; JSON is no longer used for accounts or scan records.
        s.db = Database()
        s.users = s.db.load_users()
        s.recs = s.db.load_records()
        s.logo = load_logo()
        s.bg_img = None  # login/register background photo (background.png)
        try:
            _b = cv2.imread(BG_PATH, cv2.IMREAD_UNCHANGED)
            if _b is not None:
                if _b.ndim == 2: _b = cv2.cvtColor(_b, cv2.COLOR_GRAY2BGR)
                s.bg_img = _b[:, :, :3]
        except Exception:
            s.bg_img = None
        s.cap_logo = None  # Capixer Tech Corp. mark (black keyed out to transparent)
        try:
            _cim = cv2.imread(os.path.join(BASE_DIR, "capixer_logo.png"), cv2.IMREAD_UNCHANGED)
            if _cim is not None:
                if _cim.ndim == 2: _cim = cv2.cvtColor(_cim, cv2.COLOR_GRAY2BGR)
                _cim = _cim[:, :, :3]
                _lum = cv2.cvtColor(_cim, cv2.COLOR_BGR2GRAY).astype(np.float32)
                _alp = np.clip((_lum - 12) / 60.0, 0, 1)
                s.cap_logo = np.dstack([_cim, (_alp * 255).astype(np.uint8)])
        except Exception:
            s.cap_logo = None
        s._logo_cache, s._scene_cache, s._cap_cache, s._bg_cache = {}, {}, {}, {}
        s.user = s.cam = s.res = s.scan = s.tmp = s.last = s.nav = None
        s.scr, s.form, s.focus, s.click, s.enter, s.order = "login", {}, None, None, False, []
        s.msg, s.cam_on, s.pg, s.det = ("", 0), False, 0, Detector()
        s.mpos, s.cam_res, s.live_res = None, None, None
        s.del_armed = None  # record Delete: first click arms, second click confirms
        s.frame_n, s.fps, s._fps_n, s._fps_t = 0, 0, 0, time.time()
        s.flt = dict(Branch="All", Date="All", Gender="All")
        # --- display scaling (fullscreen at native resolution) ---
        s.disp_w, s.disp_h = W, H
        s.sc = 1.0; s.ox = s.oy = 0; s.bg_cache = {}; s.full = True
        try:
            from ctypes import windll
            s.disp_w = max(W, windll.user32.GetSystemMetrics(0))
            s.disp_h = max(H, windll.user32.GetSystemMetrics(1))
        except Exception:
            pass
        s._fit()

    @property
    def S(s): return s.users[s.user]["set"] if s.user else DEF
    @property
    def u(s): return s.users[s.user]
    @property
    def TH(s): return s.tmp if (s.scr == "settings" and s.tmp is not None) else s.S
    def t(s, k): return k if s.TH["lang"] == "English" else TR.get(k, k)

    def _fit(s):
        s.sc = min(s.disp_w / W, s.disp_h / H)
        s.ox = (s.disp_w - int(W * s.sc)) // 2; s.oy = (s.disp_h - int(H * s.sc)) // 2

    def set_disposed(s, w, h):
        if w and h and (w != s.disp_w or h != s.disp_h):
            s.disp_w, s.disp_h = int(w), int(h); s._fit()

    def _C(s, x, y): return (int(x), int(y))
    def _CR(s, r): return (int(r[0] * s.sc + s.ox), int(r[1] * s.sc + s.oy), int(r[2] * s.sc), int(r[3] * s.sc))
    def _L(s, th=1): return max(1, int(round(th * s.sc)))

    def mouse(s, e, x, y, f, p):
        # display -> logical canvas coordinates
        x = (x - s.ox) / s.sc; y = (y - s.oy) / s.sc
        if e == cv2.EVENT_LBUTTONDOWN: s.click = (x, y)
        elif e == cv2.EVENT_MOUSEMOVE: s.mpos = (x, y)

    def toast(s, m): s.msg = (m, time.time() + 3)
    def go(s, scr): s.nav = scr

    def _logo_patch(s, nw, nh):
        """3D logo patch: soft drop shadow + top-left gloss highlight baked in (cached)."""
        key = (nw, nh)
        if key in s._logo_cache: return s._logo_cache[key]
        src = s.logo
        if src.ndim == 2: src = cv2.cvtColor(src, cv2.COLOR_GRAY2BGRA)
        elif src.shape[2] == 3: src = cv2.cvtColor(src, cv2.COLOR_BGR2BGRA)
        img = cv2.resize(src, (nw, nh)).astype(np.float32)
        pad = max(3, int(.10 * max(nw, nh)))
        Hc, Wc = nh + 2 * pad, nw + 2 * pad
        rgb = np.zeros((Hc, Wc, 3), np.float32); alp = np.zeros((Hc, Wc), np.float32)
        def over(lrgb, la):
            nonlocal rgb, alp
            out_a = la + alp * (1 - la)
            out_r = lrgb * la[:, :, None] + rgb * (alp * (1 - la))[:, :, None]
            m = out_a > 1e-4
            out_r[m] = out_r[m] / out_a[m][:, None]
            rgb, alp = np.clip(out_r, 0, 255), out_a
        # drop shadow (offset, blurred copy of the logo silhouette)
        sh = np.zeros((Hc, Wc), np.float32)
        ox, oy = pad + max(2, pad // 3), pad + max(3, (2 * pad) // 3)
        sh[oy:oy + nh, ox:ox + nw] = img[:, :, 3] / 255.0
        sh = cv2.GaussianBlur(sh, (0, 0), max(1.5, pad * .4)) * .42
        over(np.full((Hc, Wc, 3), (14, 14, 16), np.float32), sh)
        # logo body
        lr = np.zeros((Hc, Wc, 3), np.float32); la = np.zeros((Hc, Wc), np.float32)
        lr[pad:pad + nh, pad:pad + nw] = img[:, :, :3]; la[pad:pad + nh, pad:pad + nw] = img[:, :, 3] / 255.0
        over(lr, la)
        # glossy highlight (top-left), clipped to the logo body
        yy, xx = np.mgrid[0:Hc, 0:Wc].astype(np.float32)
        gx, gy_ = pad + nw * .34, pad + nh * .26
        dist = np.sqrt(((xx - gx) / max(1, nw * .62)) ** 2 + ((yy - gy_) / max(1, nh * .58)) ** 2)
        gloss = np.clip(1 - dist, 0, 1) ** 2 * .38 * la
        over(np.full((Hc, Wc, 3), 255.0, np.float32), gloss)
        out = np.dstack([rgb, np.clip(alp * 255, 0, 255)]).astype(np.uint8)
        s._logo_cache = {key: out}
        return out

    def draw_logo(s, r):
        """3D-feel logo: baked shadow + gloss, composited with real transparency."""
        x, y, w, h = r; dx, dy, dw, dh = s._CR(r)
        if dw < 8 or dh < 8: return
        if s.logo is not None:
            k = min(dw * .82 / s.logo.shape[1], dh * .82 / s.logo.shape[0])
            nw, nh = max(1, int(s.logo.shape[1] * k)), max(1, int(s.logo.shape[0] * k))
            patch = s._logo_patch(nw, nh)
            paste_alpha(s.c, patch, dx + (dw - patch.shape[1]) // 2, dy + (dh - patch.shape[0]) // 2)
        else:
            s.ctext("PPE", r, (30, 55, 55), 1.4)

    def _scene(s, w, h):
        key = (int(w), int(h))
        if key not in s._scene_cache: s._scene_cache = {key: site_scene(max(1, int(w)), max(1, int(h)))}
        return s._scene_cache[key]

    def _bghero(s, w, h):
        """Login/Register right side: background.png cover-fitted (anchored lower-centre
        so the worker stays in frame), falling back to the drawn scene if missing."""
        w, h = max(1, int(w)), max(1, int(h))
        if s.bg_img is None: return s._scene(w, h)
        key = (w, h)
        if key not in s._bg_cache:
            ih, iw = s.bg_img.shape[:2]
            k = max(w / iw, h / ih)
            nw, nh = max(w, int(iw * k + .5)), max(h, int(ih * k + .5))
            rsz = cv2.resize(s.bg_img, (nw, nh))
            ox = int((nw - w) * .5); oy = int((nh - h) * .92)  # favour the lower-centre (the worker)
            s._bg_cache = {key: rsz[oy:oy + h, ox:ox + w].copy()}
        return s._bg_cache[key]

    def capixer_badge(s, x, y, hgt=48, sc=.95):
        """Company badge: dark chip + Capixer logo + name (credit for the app maker)."""
        name = "Capixer Tech Corp."
        if s.cap_logo is None:
            s.txt(name, x, y + hgt - 14, sc, s.P["tx"], 1); return s.tw(name, sc) + 20
        bw = int(hgt + 20 + s.tw(name, sc) + 16)
        rrect(s.c, s._CR((x, y, bw, hgt)), 10 * s.sc, fill=(18, 18, 22), line=s.P["line"], lth=s._L(1))
        iw = max(1, hgt - 12)
        ddx, ddy, dw, dh = s._CR((x + 7, y + 6, iw, iw))
        cw = (dw, dh)
        if cw not in s._cap_cache: s._cap_cache = {cw: cv2.resize(s.cap_logo, (dw, dh))}
        paste_alpha(s.c, s._cap_cache[cw], ddx, ddy)
        s.txt(name, x + 7 + iw + 10, y + hgt - 16, sc, (245, 245, 245), 1)
        return bw

    def brand_top(s):
        """Capixer Tech Corp. brand shown top-right on every screen after login."""
        hgt = 40; name = "Capixer Tech Corp."; sc = .85
        bw = int(hgt + 18 + s.tw(name, sc) + 14) if s.cap_logo is not None else int(s.tw(name, sc) + 20)
        s.capixer_badge(W - 30 - bw, 14, hgt, sc)

    def _go(s, scr):
        if scr not in ("cam", "scan"): s.cam_close(); s.cam_on = False
        if scr == "login": s.user, s.form = None, {}
        s.scr, s.focus = scr, None
        if scr == "settings": s.tmp = copy.deepcopy(s.S)
        if scr == "detect" and getattr(s, "_att_seed", None) != getattr(s, "user", None):
            u = s.u; s._att_seed = s.user
            s.form.update(d_id=u["id"], d_name=u["name"], d_branch=u["branch"], d_gender=u["gender"])
        if scr == "records": s.pg = 0
        if scr == "edit":
            u = s.u; s.form.update(e_name=u["name"], e_age=u["age"], e_addr=u["address"], e_branch=u["branch"],
                                   e_gender=u["gender"], e_bd=u["birthdate"], e_ct=u["contact"], e_em=u["email"], e_path="")

    def cam_open(s):
        if s.cam is not None: return True
        for idx in (0, 1, 2):
            for api in (cv2.CAP_DSHOW,):
                c = cv2.VideoCapture(idx, api)
                if not c.isOpened(): c.release(); continue
                c.set(cv2.CAP_PROP_FOURCC, cv2.VideoWriter_fourcc(*"MJPG"))
                c.set(cv2.CAP_PROP_FRAME_WIDTH, CAM_W); c.set(cv2.CAP_PROP_FRAME_HEIGHT, CAM_H); c.set(cv2.CAP_PROP_FPS, 30)
                ok, f = False, None
                for _ in range(12):
                    ok, f = c.read()
                    if ok and f is not None: break
                    time.sleep(0.05)
                if ok:
                    s.cam = c
                    s.cam_res = (int(c.get(cv2.CAP_PROP_FRAME_WIDTH)) or CAM_W,
                                 int(c.get(cv2.CAP_PROP_FRAME_HEIGHT)) or CAM_H)
                    return True
                c.release()
        s.toast("No webcam found - close other apps using it"); s.cam_on = False; return False

    def cam_close(s):
        if s.cam is not None: s.cam.release(); s.cam = None
        s.cam_res = s.last = s.live_res = None

    # ---------- widgets ----------
    def txt(s, t, x, y, sc=1., col=None, th=1):
        cv2.putText(s.c, str(t), s._C(x * s.sc + s.ox, y * s.sc + s.oy), F, s.fs * sc, col or s.P["tx"], s._L(th), cv2.LINE_AA)
    def tw(s, t, sc=1.): return cv2.getTextSize(str(t), F, s.fs * sc, 1)[0][0] / s.sc
    def ctext(s, t, r, col, sc=1.):
        w, h = cv2.getTextSize(str(t), F, s.fs * sc, 1)[0]
        s.txt(t, r[0] + (r[2] - w / s.sc) / 2, r[1] + (r[3] + h / s.sc) / 2, sc, col)
    def hit(s, r):
        c = s.click
        if c and r[0] <= c[0] < r[0] + r[2] and r[1] <= c[1] < r[1] + r[3]: s.click = None; return True
        return False
    def hov(s, r):
        m = s.mpos
        return bool(m and r[0] <= m[0] < r[0] + r[2] and r[1] <= m[1] < r[1] + r[3])
    def pressed(s, r):
        c = s.click
        return bool(c and r[0] <= c[0] < r[0] + r[2] and r[1] <= c[1] < r[1] + r[3])
    def panel(s, r, fill="card"):
        rrect(s.c, s._CR(r), 14 * s.sc, fill=s.P[fill], line=s.P["line"], lth=s._L(1), shadow=int(6 * s.sc))
    def button(s, r, label, col=None, outline=False):
        col = col or s.acc; x, y, w, h = r
        hov, prs = s.hov(r), s.pressed(r)
        if outline:
            lc = blend(col, (255, 255, 255), .18) if hov else col
            if prs: lc = blend(col, (0, 0, 0), .18)
            if hov and not prs: rrect(s.c, s._CR(r), 10 * s.sc, fill=s.P["card2"])
            rrect(s.c, s._CR(r), 10 * s.sc, line=lc, lth=s._L(2))
            s.ctext(label, r, s.P["tx"])
        else:
            fc = blend(col, (255, 255, 255), .13) if hov else col
            if prs: fc = blend(col, (0, 0, 0), .16)
            rrect(s.c, s._CR(r), 10 * s.sc, fill=fc, shadow=int(3 * s.sc))
            s.ctext(label, r, (255, 255, 255), 1.)
        return s.hit(r)
    def chip(s, t, x, y, col, tcol=(255, 255, 255), sc=.8):
        w = s.tw(t, sc) + 22; hh = int(26 * s.fs) + 8
        rrect(s.c, s._CR((x, y, int(w), hh)), 9 * s.sc, fill=col)
        s.txt(t, x + 11, y + hh - 8, sc, tcol, 1)
        return int(w)
    def link(s, t, x, y):
        hov = s.hov((x, y - 18, s.tw(t), 26))
        s.txt(t, x, y, 1, blend(s.acc, (255, 255, 255), .2) if hov else s.acc)
        cv2.line(s.c, s._C(x * s.sc + s.ox, y * s.sc + s.oy), s._C((x + s.tw(t)) * s.sc + s.ox, y * s.sc + s.oy), s.acc, s._L(2 if hov else 1), cv2.LINE_AA)
        return s.hit((x, y - 18, s.tw(t), 26))
    def field(s, key, r, label, pw=False, val=None):
        x, y, w, h = r; s.txt(label, x, y - 7, .8, s.P["sub"])
        foc = s.focus == key and val is None
        rrect(s.c, s._CR(r), 9 * s.sc, fill=s.P["card2"], line=s.acc if foc else s.P["line"], lth=s._L(2 if foc else 1))
        v = str(s.form.get(key, "") if val is None else val); v = "*" * len(v) if pw else v
        while v and s.tw(v) > w - 20: v = v[1:]
        s.txt(v + ("|" if foc and int(time.time() * 2) % 2 else ""), x + 10, y + h // 2 + int(s.fs * 12), 1, s.P["tx"] if val is None else s.P["sub"])
        if val is None:
            s.order.append(key)
            if s.hit(r): s.focus = key
    def drop(s, r, label, opts, cur):
        x, y, w, h = r; s.txt(label, x, y - 7, .8, s.P["sub"])
        rrect(s.c, s._CR(r), 9 * s.sc, fill=s.P["card2"], line=s.P["line"], lth=s._L(1))
        s.txt(cur, x + 10, y + h // 2 + int(s.fs * 12))
        pts = [s._C((x + w - 22) * s.sc + s.ox, (y + h // 2 - 4) * s.sc + s.oy),
               s._C((x + w - 10) * s.sc + s.ox, (y + h // 2 - 4) * s.sc + s.oy),
               s._C((x + w - 16) * s.sc + s.ox, (y + h // 2 + 5) * s.sc + s.oy)]
        cv2.fillPoly(s.c, [np.array(pts, np.int32)], s.P["sub"])
        if s.hit(r): return opts[(opts.index(cur) + 1) % len(opts)] if cur in opts else opts[0]
        return cur
    def toggle(s, x, y, on):
        w, h = 52, 26; track = s.acc if on else (125, 125, 132)
        if s.hov((x, y, w, h)) and on: track = blend(s.acc, (255, 255, 255), .13)
        rrect(s.c, s._CR((x, y, w, h)), h * s.sc / 2, fill=track)
        cx, cy = ((x + w - 13) if on else (x + 13)), y + h / 2
        cv2.circle(s.c, s._C(cx * s.sc + s.ox, cy * s.sc + s.oy), max(1, int(9 * s.sc)), (255, 255, 255), -1)
        return (not on) if s.hit((x, y, w, h)) else on

    def _icon(s, name, x, y, col):
        """Tiny 20x20 nav glyph drawn from primitives (logical coords, scaled)."""
        def C(a, b): return s._C(a * s.sc + s.ox, b * s.sc + s.oy)
        th = s._L(2)
        if name == "home":
            cv2.polylines(s.c, [np.array([C(x + 2, y + 10), C(x + 10, y + 2), C(x + 18, y + 10)], np.int32)], False, col, th, cv2.LINE_AA)
            cv2.rectangle(s.c, C(x + 4, y + 10), C(x + 16, y + 19), col, th)
        elif name == "detect":
            cv2.circle(s.c, C(x + 8, y + 8), max(1, int(6 * s.sc)), col, th)
            cv2.line(s.c, C(x + 12, y + 12), C(x + 18, y + 18), col, th)
        elif name == "records":
            for i in range(3):
                yy = y + 4 + i * 6
                cv2.line(s.c, C(x + 2, yy), C(x + 18, yy), col, th)
        elif name == "profile":
            cv2.circle(s.c, C(x + 10, y + 6), max(1, int(4 * s.sc)), col, th)
            cv2.ellipse(s.c, C(x + 10, y + 20), (max(1, int(8 * s.sc)), max(1, int(7 * s.sc))), 0, 180, 360, col, th)
        elif name == "settings":
            for i, ky in enumerate((y + 5, y + 10, y + 15)):
                cv2.line(s.c, C(x + 2, ky), C(x + 18, ky), col, th)
                kx = x + (6 if i % 2 == 0 else 12)
                cv2.circle(s.c, C(kx, ky), max(1, int(3 * s.sc)), s.P["bg"], -1)
                cv2.circle(s.c, C(kx, ky), max(1, int(3 * s.sc)), col, th)

    def side(s):
        cv2.rectangle(s.c, s._C(0, 0), s._C(SB * s.sc + s.ox, H * s.sc + s.oy), s.P["card"], -1)
        cv2.line(s.c, s._C((SB - 1) * s.sc + s.ox, 0), s._C((SB - 1) * s.sc + s.ox, H * s.sc + s.oy), s.P["line"], s._L(1))
        s.draw_logo((14, 10, 182, 74))
        s.txt(s.u["name"][:18], 18, 108, .9, s.P["sub"])
        grp = dict(home=["home"], detect=["detect", "cam", "scan", "result", "done"], records=["records"], profile=["profile", "edit"], settings=["settings"])
        for i, (k, lab) in enumerate([("home", "Home"), ("detect", "Detection"), ("records", "Records"), ("profile", "Profile Info"), ("settings", "Settings")]):
            r = (12, 124 + i * 54, SB - 24, 44); on = s.scr in grp[k]
            if on: rrect(s.c, s._CR(r), 11 * s.sc, fill=s.acc)
            elif s.hov(r): rrect(s.c, s._CR(r), 11 * s.sc, fill=s.P["card2"])
            s._icon(k, r[0] + 12, r[1] + 12, (255, 255, 255) if on else s.P["sub"])
            s.txt(s.t(lab), r[0] + 46, r[1] + 28, 1., (255, 255, 255) if on else s.P["tx"])
            if s.hit(r): s.go(k)
        s.txt("Capixer Tech Corp.", 14, H - 70, .8, s.P["sub"])
        if s.button((12, H - 58, SB - 24, 42), s.t("Logout"), RED, True): s.go("login")

    def top(s, title):
        s.side(); s.brand_top(); s.txt(s.t(title), SB + 40, 60, 1.8, s.P["tx"], 2)
        x0 = SB + 40
        cv2.line(s.c, s._C(x0 * s.sc + s.ox, 74 * s.sc + s.oy), s._C((x0 + 100) * s.sc + s.ox, 74 * s.sc + s.oy), s.acc, s._L(3), cv2.LINE_AA)
        cv2.circle(s.c, s._C(x0 * s.sc + s.ox, 74 * s.sc + s.oy), s._L(2), s.acc, -1)
        cv2.circle(s.c, s._C((x0 + 100) * s.sc + s.ox, 74 * s.sc + s.oy), s._L(2), s.acc, -1)

    # ---------- main loop pieces ----------
    def _background(s, d, ckey):
        key = (s.disp_w, s.disp_h, d, ckey)
        if key not in s.bg_cache:
            w, h = s.disp_w, s.disp_h
            y, x = np.mgrid[0:h, 0:w].astype(np.float32)
            g = (y / max(1, h)) * .85 + (x / max(1, w)) * .15
            top = np.array((46, 46, 54) if d else (255, 255, 255), np.float32)
            bot = np.array((18, 18, 22) if d else (228, 228, 236), np.float32)
            base = (top[None, None, :] * (1 - g[:, :, None]) + bot[None, None, :] * g[:, :, None]).astype(np.uint8)
            acc = np.array(ckey, np.float32)
            cx, cy = w * .9, h * .1
            glow = np.exp(-((x - cx) ** 2 + (y - cy) ** 2) / (2 * (min(w, h) * .45) ** 2))
            base = np.clip(base.astype(np.float32) + acc[None, None, :] * glow[:, :, None] * .20, 0, 255).astype(np.uint8)
            pass  # clean gradient + accent glow only (no pattern overlay)
            s.bg_cache = {key: base}
        return s.bg_cache[key]

    def frame(s):
        s.frame_n += 1
        TH = s.TH; s.fs = .5 * TH["font"] / 12; s.acc = ACC[TH["accent"] % len(ACC)]; s.order = []; d = TH["dark"]
        if d:
            s.P = dict(bg=(26, 26, 31), card=(39, 39, 46), card2=(52, 52, 60),
                       tx=(240, 240, 243), sub=(165, 165, 175), line=(78, 78, 90))
        else:
            s.P = dict(bg=(240, 240, 244), card=(255, 255, 255), card2=(245, 245, 248),
                       tx=(30, 30, 34), sub=(112, 112, 122), line=(212, 212, 220))
        s.c = s._background(d, s.acc).copy()
        screen_method = getattr(s, "s_" + s.scr, None)
        if screen_method is None:
            s.scr = "login"
            screen_method = getattr(s, "s_login", None)
            if screen_method is None:
                raise RuntimeError("Login screen method s_login() is missing from the App class. Replace ppe.py with this complete file.")
        screen_method()
        if s.msg[1] > time.time():
            w = s.tw(s.msg[0]) + 34; x = (W - w) // 2
            rrect(s.c, s._CR((x, H - 52, int(w), 38)), 10 * s.sc, fill=(28, 28, 34), line=s.P["line"], lth=s._L(1))
            cv2.rectangle(s.c, s._C((x + 4) * s.sc + s.ox, (H - 48) * s.sc + s.oy), s._C((x + 8) * s.sc + s.ox, (H - 18) * s.sc + s.oy), s.acc, -1)
            s.txt(s.msg[0], x + 16, H - 26, 1, (255, 255, 255))
        if s.click: s.focus = None
        s.click, s.enter = None, False
        if s.nav: s._go(s.nav); s.nav = None
        cv2.imshow(WIN, s.c)

    def keys(s, k):
        if k == -1:
            return
        code = k & 0xFF
        if code in (102, 70):  # F / f : toggle
            s.full = not s.full
            try:
                if s.full:
                    cv2.setWindowProperty(WIN, cv2.WND_PROP_FULLSCREEN, cv2.WINDOW_FULLSCREEN)
                else:
                    cv2.setWindowProperty(WIN, cv2.WND_PROP_FULLSCREEN, cv2.WINDOW_NORMAL)
                    cv2.resizeWindow(WIN, W, H); s.disp_w, s.disp_h = W, H; s._fit()
            except Exception:
                pass
            return
        if code == 27:  # Escape
            if s.focus:
                s.focus = None
            else:
                raise SystemExit
        elif code in (10, 13):  # Enter
            s.enter = True
        elif code == 9:  # Tab
            if s.order:
                if s.focus in s.order:
                    i = s.order.index(s.focus)
                    s.focus = s.order[(i + 1) % len(s.order)]
                else:
                    s.focus = s.order[0]
        elif s.focus:
            value = s.form.get(s.focus, "")
            if code in (8, 127):  # Backspace / Delete
                s.form[s.focus] = value[:-1]
            elif 32 <= code <= 126 and len(value) < 60:
                s.form[s.focus] = value + chr(code)

    # ---------- 1 login / 1.1 register ----------
    def s_login(s):
        hw = s._CR((W // 2, 0, W - W // 2, H))
        hero_im = s._bghero(hw[2], hw[3])  # background.png photo (cover-fit), else drawn scene
        s.c[hw[1]:hw[1] + hw[3], hw[0]:hw[0] + hw[2]] = hero_im
        s.portal((56, 84, 452, 512))
        s.draw_logo((212, 98, 140, 128))
        s.ctext("LOGIN", (56, 238, 452, 40), s.P["tx"], 1.8)
        s.ctext("PPE Visualizer", (56, 272, 452, 26), s.P["sub"], .9)
        s.field("lu", (100, 322, 360, 42), "Username")
        s.field("lp", (100, 402, 360, 42), "Password", True)
        if s.button((100, 462, 360, 48), "Login") or (s.enter and s.focus in ("lu", "lp")): s.login()
        s.txt("Don't have acc?", 118, 552, .9, s.P["sub"])
        if s.link("Register", 124 + s.tw("Don't have acc?", .9), 552): s.go("register")
        # Exit app (bottom-right); SystemExit is caught in main() for a clean shutdown
        if s.button((W - 170, H - 60, 140, 42), "Exit", RED, True): raise SystemExit
        # Company credit (bottom-left)
        s.capixer_badge(56, H - 66)

    def login(s):
        n = s.form.get("lu", "").strip(); u = s.users.get(n)
        if u and u["pw"] == hp(u["salt"], s.form.get("lp", "")): s.user = n; s.form = {}; s.go("home")
        else: s.toast("Invalid username or password")

    def s_register(s):
        f = s.form; f.setdefault("rb", BRANCHES[0])
        hw = s._CR((W // 2, 0, W - W // 2, H))
        hero_im = s._bghero(hw[2], hw[3])  # background.png photo (cover-fit), else drawn scene
        s.c[hw[1]:hw[1] + hw[3], hw[0]:hw[0] + hw[2]] = hero_im
        s.portal((56, 36, 452, 608)); s.ctext("Register", (56, 50, 452, 40), s.P["tx"], 1.8)
        s.ctext("Create your PPE account", (56, 86, 452, 24), s.P["sub"], .9)
        s.field("ru", (100, 142, 360, 40), "Username"); s.field("rp", (100, 216, 360, 40), "New Password", True)
        s.field("rc", (100, 290, 360, 40), "Confirm Password", True)
        f["rb"] = s.drop((100, 364, 360, 40), "Branch", BRANCHES, f["rb"]); s.field("rid", (100, 438, 360, 40), "ID NO.")
        if s.button((100, 502, 360, 48), "SUBMIT"): s.register()
        if s.link("Back to login", 100, 606): s.go("login")

    def register(s):
        f = s.form; n, p, i = f.get("ru", "").strip(), f.get("rp", ""), f.get("rid", "").strip()
        if not (n and p and i): return s.toast("Fill in all fields")
        if p != f.get("rc"): return s.toast("Passwords do not match")
        if n in s.users or any(u["id"] == i for u in s.users.values()): return s.toast("Username or ID already used")
        salt = os.urandom(16).hex()
        user_data = dict(pw=hp(salt, p), salt=salt, id=i, name=n, branch=f["rb"], age="", address="", gender=GENDERS[0],
                         birthdate="", contact="", email="", set=copy.deepcopy(DEF))
        try:
            s.db.add_user(n, user_data)
            s.users[n] = user_data
        except Exception as e:
            s.toast("Database registration failed: " + str(e)[:65]); return
        s.go("login"); s.toast("Registered - please log in")

    # ---------- 2 home ----------
    def s_home(s):
        s.side(); s.brand_top(); x = SB + 40
        s.txt(s.t("Welcome Back"), x, 100, 2.4, s.P["tx"], 2); s.txt(f"{s.t('Employee')} (ID {s.u['id']})", x, 140, 1.3, s.P["sub"])
        s.txt(s.t("Announcement"), x, 202, 1.3, s.acc, 2)
        banner = (x, 218, 790, 240)
        rrect(s.c, s._CR(banner), 16 * s.sc, fill=s.P["card"], shadow=int(6 * s.sc))
        dx, dy, dw, dh = s._CR(banner)
        inner = hero(max(1, dw - 8), max(1, dh - 8), s.acc[::-1], False)
        inner = cv2.addWeighted(inner, .55, np.zeros_like(inner), .45, 0)
        s.c[dy + 4:dy + 4 + inner.shape[0], dx + 4:dx + 4 + inner.shape[1]] = inner
        for i, t in enumerate(["New project this coming January 27, 2027", "All Staff Meeting Conference November 23, 2026"]):
            s.txt(t, x + 30, 302 + i * 72, 1.2, (255, 255, 255), 2)
        mine = [r for r in s.recs if r["id"] == s.u["id"]]
        safe = sum(r["status"] == "SAFE" for r in mine)
        rate = f"{(100 * safe // len(mine)) if mine else 0}%"
        for i, (lab, val) in enumerate([("Your scans", str(len(mine))), ("Safe rate", rate)]):
            cx = x + i * 270; s.panel((cx, 478, 250, 64))
            s.txt(lab, cx + 18, 504, .85, s.P["sub"]); s.txt(val, cx + 18, 532, 1.5, s.P["tx"], 2)
        if s.button((x + 560, 478, 230, 64), s.t("Start Detection")): s.go("detect")

    # ---------- 3 attendance / 3.1 camera / 3.2 scanning / 3.3 result / 5 done ----------
    def s_detect(s):
        s.top("Attendance"); u = s.u; n = dt.datetime.now(); x = SB + 40; f = s.form
        f.setdefault("d_branch", u["branch"]); f.setdefault("d_gender", u["gender"])
        # Editable attendance details (ID / Name / Branch / Gender) - saved on Turn In
        s.field("d_id", (x, 130, 300, 38), "ID NO."); s.field("d_name", (x, 205, 300, 38), "NAME")
        f["d_branch"] = s.drop((x + 340, 130, 220, 38), "BRANCH", BRANCHES, f["d_branch"])
        f["d_gender"] = s.drop((x + 340, 205, 220, 38), "GENDER", GENDERS, f["d_gender"])
        if s.res:
            # After capture: Upload / Live Camera cards disappear; large preview takes their place
            pvb = (x, 292, 640, 256); s.panel(pvb)
            ix, iy, iw, ih = x + 12, 304, 356, 232
            rrect(s.c, s._CR((ix, iy, iw, ih)), 10 * s.sc, fill=s.P["card2"])
            dx, dy, dw, dh = s._CR((ix + 4, iy + 4, iw - 8, ih - 8)); paste_fit(s.c, s.res["img"], (dx, dy, dw, dh))
            gx = x + 392; st = s.res["status"]
            s.txt("Captured image", gx, 332, 1.05, s.P["tx"], 2)
            s.txt(st if st != "NONE" else "NO PERSON", gx, 372, 1.5, COL[st], 2)
            if st == "NONE":
                info = ["No person was detected", "in this capture."]
            elif s.res["missing"]:
                info = ["Missing:"]
                cur = ""
                for wd in ", ".join(LBL[k] for k in s.res["missing"]).split():
                    t = (cur + " " + wd).strip()
                    if s.tw(t, .9) <= 238 or not cur: cur = t
                    else: info.append(cur); cur = wd
                if cur: info.append(cur)
                info = info[:4]
            else:
                info = ["All required PPE", "detected."]
            for i, ln in enumerate(info):
                s.txt(ln, gx, 404 + i * 24, .9, s.P["sub"] if i == 0 else s.P["tx"])
            s.txt("Press Turn In below to save.", gx, 512, .8, s.P["sub"])
            if s.button((x + 496, 444, 130, 44), "Clear", RED, True):
                s.res = None; s.toast("Capture cleared - upload or use Live Camera")
        else:
            up = (x, 292, 290, 196); s.panel(up); s.ctext("Upload Image", (x, 302, 290, 40), s.P["tx"], 1.3)
            if s.button((x + 12, 347, 266, 40), "CHOOSE IMAGE..."):
                p = pick_image()
                if p: s.upload(p)
            s.field("path", (x + 12, 432, 200, 34), "or type an image path")
            if s.button((x + 218, 432, 60, 34), "Scan"): s.upload()
            s.txt("or", x + 305, 402, 1.2, s.P["sub"])
            r = (x + 350, 292, 290, 196); s.panel(r)
            if s.hov(r): rrect(s.c, s._CR(r), 14 * s.sc, line=s.acc, lth=s._L(2))
            s.ctext("Live Camera", (r[0], 302, 290, 40), s.P["tx"], 1.3)
            s.ctext(f"{CAM_W} x {CAM_H} HD - click to open", (r[0], 376, 290, 36), s.P["sub"], .9)
            cx, cy = r[0] + 145, 448
            cv2.circle(s.c, s._C(cx * s.sc + s.ox, cy * s.sc + s.oy), max(1, int(18 * s.sc)), s.acc, s._L(2))
            cv2.circle(s.c, s._C(cx * s.sc + s.ox, cy * s.sc + s.oy), max(1, int(7 * s.sc)), s.acc, -1)
            if s.hit(r): s.cam_on = True; s.go("cam")
            pv = (x, 500, 640, 66); s.panel(pv)
            s.ctext("No capture yet - upload an image or use the Live Camera", pv, s.P["sub"], .95)
        if s.button((x + 470, 580, 170, 46), "Turn In"):
            if s.res: s.turn_in()
            else: s.toast("Capture or upload an image first")

    def turn_in(s):
        """Final step: apply the (possibly edited) attendance details, then save the scan."""
        if not s.res:
            s.toast("Capture or upload an image first"); return
        f, u = s.form, s.u
        nid = f.get("d_id", u["id"]).strip(); nname = f.get("d_name", u["name"]).strip()
        if not nid or not nname: return s.toast("ID NO. and NAME are required")
        if any(un != s.user and s.users[un]["id"] == nid for un in s.users):
            return s.toast("That ID NO. is already used by another user")
        u.update(id=nid, name=nname,
                 branch=f.get("d_branch", u["branch"]), gender=f.get("d_gender", u["gender"]))
        r, n = s.res, dt.datetime.now()
        fn = f"{D}/captures/{u['id']}_{n:%Y%m%d_%H%M%S}.jpg"
        cv2.imwrite(fn, r["img"])
        try:
            s.db.update_user(s.user, u)
            s.db.add_scan(s.user, r, fn, n)
            s.recs = s.db.load_records()
        except Exception as e:
            s.toast("Could not save to MySQL: " + str(e)[:60]); return
        s.res = None; s._att_seed = s.user
        s.form.update(d_id=u["id"], d_name=u["name"], d_branch=u["branch"], d_gender=u["gender"])
        s.go("done"); s.toast("Turned in successfully")

    def upload(s, p=None):
        p = p or s.form.get("path", "").strip().strip('"'); im = read_img(p) if p else None
        if im is None: return s.toast("Cannot read that image")
        s.scan = dict(live=False, img=im, t=0, fr=[]); s.go("scan")

    def s_cam(s):
        s.top("Live Camera"); x = SB + 40; r = (x, 132, 560, 420)
        s.panel(r, "card2")
        s.cam_on = s.toggle(x, 96, s.cam_on); s.txt("ON" if s.cam_on else "OFF", x + 62, 116, 1.1)
        res = s.live_res
        if s.cam_on and s.cam_open():
            s._fps_n += 1
            if time.time() - s._fps_t >= 1: s.fps, s._fps_n, s._fps_t = s._fps_n, 0, time.time()
            ok, f = s.cam.read()
            if ok:
                prep_img, res = s.det.run(cv2.flip(f, 1)); s.live_res = res
                s.last = s.det.draw(prep_img, res, s.S["req"])
            if s.last is not None:
                dx, dy, dw, dh = s._CR(r); paste_fit(s.c, s.last, (dx, dy, dw, dh))
            bx, by = x + 20, 152
            if int(time.time() * 2) % 2 == 0:
                cv2.circle(s.c, s._C(bx * s.sc + s.ox, by * s.sc + s.oy), max(1, int(6 * s.sc)), RED, -1)
            s.txt("LIVE", bx + 16, by + 6, .9, (255, 255, 255), 2)
            hd = f"{s.cam_res[0]} x {s.cam_res[1]} HD" if s.cam_res else f"{CAM_W} x {CAM_H} HD"
            hw_ = s.tw(hd, .8) + 22
            s.chip(hd, x + 560 - hw_ - 16, 142, (20, 20, 26), sc=.8)
            if s.fps:
                fp = f"{s.fps} FPS"
                s.chip(fp, x + 560 - hw_ - 16 - (s.tw(fp, .8) + 22) - 10, 142, s.P["card"], s.P["tx"], .8)
        else:
            s.cam_close(); s.ctext("Camera OFF", r, s.P["sub"], 1.5)
        lx = x + 590
        for i, (c, t) in enumerate([(GREEN, "Safe"), (ORANGE, "Passed"), (RED, "Danger")]):
            cv2.circle(s.c, s._C((lx + 8) * s.sc + s.ox, (150 + i * 34) * s.sc + s.oy), max(1, int(8 * s.sc)), c, -1)
            s.txt(t, lx + 26, 156 + i * 34)
        for i, t in enumerate(["NOTE: Whole body should", "be in frame so the PPE", "equipment can be scanned"]):
            s.txt(t, lx, 284 + i * 24, .8, s.P["sub"])
        cv2.line(s.c, s._C(lx * s.sc + s.ox, 384 * s.sc + s.oy), s._C((W - 40) * s.sc + s.ox, 384 * s.sc + s.oy), s.P["line"], s._L(1))
        if res:
            st, miss = s.det.verdict(res["found"], s.S["req"])
            s.txt("Person:", lx, 418, .95, s.P["sub"]); s.txt("Detected", lx + 78, 418, .95, s.P["tx"], 2)
            s.txt("Verdict:", lx, 446, .95, s.P["sub"]); s.txt(st, lx + 78, 446, .95, COL[st], 2)
            s.txt("Missing:", lx, 474, .95, s.P["sub"])
            s.txt(", ".join(LBL[k] for k in miss) if miss else ("None" if st != "NONE" else "-"), lx, 498, .85, RED if miss else GREEN, 1)
            req = s.S["req"]
            for i, k in enumerate(PK):
                yy = 528 + i * 22
                if not req[k]: continue
                ok = res["found"][k]; col = GREEN if ok else RED
                s.txt(LBL[k], lx, yy, .7, s.P["sub"])
                tr = (lx + 150, yy - 13, 110, 8)
                rrect(s.c, s._CR(tr), 4 * s.sc, fill=s.P["line"])
                frac = max(0.0, min(1.0, res["score"].get(k, 0) / max(1e-6, s.det.T[k])))
                if frac > 0:
                    rrect(s.c, s._CR((lx + 150, yy - 13, 110 * frac, 8)), 4 * s.sc, fill=col)
                s.txt("OK" if ok else "MISS", lx + 268, yy, .7, col, 1)
        else:
            s.txt("Person:", lx, 418, .95, s.P["sub"]); s.txt("Not detected", lx + 78, 418, .95, s.P["sub"])
            s.txt("Step in front of the camera", lx, 446, .8, s.P["sub"])
        if s.button((x, 566, 150, 44), "Back", outline=True): s.go("detect")
        if s.cam_on and s.button((x + 410, 566, 150, 44), "Capture"): s.scan = dict(live=True, t=0, fr=[]); s.go("scan")

    def s_scan(s):
        s.top("Live Camera"); sc = s.scan; sc["t"] += 1; req = s.S["req"]; T = 15 if sc["live"] else 1; x = SB + 40; r = (x, 132, 560, 420)
        if sc["t"] > 300: s.toast("Camera not responding"); return s.go("cam")
        if sc["t"] >= 2 and len(sc["fr"]) < T:
            f = None
            if sc["live"] and s.cam is not None and s.cam.isOpened():
                ok, f = s.cam.read(); f = cv2.flip(f, 1) if ok else None
            elif not sc["live"]: f = sc["img"]
            if f is not None: p, rs = s.det.run(f); sc["fr"].append((p, rs)); sc["show"] = s.det.draw(p, rs, req)
        s.panel(r, "card2")
        if sc.get("show") is not None:
            dx, dy, dw, dh = s._CR(r); paste_fit(s.c, sc["show"], (dx, dy, dw, dh))
        s.txt("SCANNING" + "." * (1 + sc["t"] // 5 % 3), x + 20, 176, 1.6, ORANGE, 2)
        s.txt("Hold still - collecting frames...", x + 20, 204, .9, (255, 255, 255))
        rrect(s.c, s._CR((x, 566, 560, 12)), 6 * s.sc, fill=s.P["line"])
        if sc["fr"]:
            bw = max(12, int(560 * len(sc["fr"]) / T))
            rrect(s.c, s._CR((x, 566, bw, 12)), 6 * s.sc, fill=s.acc)
        s.txt(f"{len(sc['fr'])} / {T} frames", x + 580, 580, .95, s.P["sub"])
        if len(sc["fr"]) >= T: s.finish_scan()

    def finish_scan(s):
        fr = s.scan["fr"]; good = [(p, r) for p, r in fr if r]; req = s.S["req"]
        if not good: s.res = dict(img=s.det.draw(fr[-1][0], None, req), status="NONE", missing=[], found={k: False for k in PK})
        else:  # majority vote across the scanning session
            fd = {k: sum(r["found"][k] for _, r in good) / len(good) >= .5 for k in PK}
            p, r = good[-1]; st, miss = s.det.verdict(fd, req)
            s.res = dict(img=s.det.draw(p, dict(r, found=fd), req), status=st, missing=miss, found=fd)
        s.go("result")

    def s_result(s):
        s.top("Result"); r = s.res; x = SB + 40
        if not r: return s.go("detect")
        box = (x, 100, 520, 440); s.panel(box, "card2")
        dx, dy, dw, dh = s._CR(box); paste_fit(s.c, r["img"], (dx, dy, dw, dh))
        X = x + 550; c = COL[r["status"]]
        s.txt("RESULT:", X, 130, 1.3, s.P["sub"]); s.txt(f"NAME: {s.u['name']}", X, 170, 1.2); s.txt("PPE SAFETY:", X, 210, 1.2)
        txt = r["status"] if r["status"] != "NONE" else "NO PERSON"
        chipw = s.tw(txt, 1.6) + 40
        rrect(s.c, s._CR((X, 224, int(chipw), 48)), 12 * s.sc, fill=c)
        s.txt(txt, X + 20, 256, 1.6, (255, 255, 255), 2)
        if r["status"] != "NONE":
            for i, k in enumerate(PK):
                ok, need = r["found"][k], s.S["req"][k]
                yy = 306 + i * 32
                rowc = GREEN if ok else (RED if need else s.P["sub"])
                cv2.circle(s.c, s._C((X + 8) * s.sc + s.ox, (yy - 6) * s.sc + s.oy), max(1, int(6 * s.sc)), rowc, -1)
                s.txt(LBL[k], X + 24, yy, .95)
                s.txt("OK" if ok else ("MISSING" if need else "n/a"), X + 190, yy, .95, rowc, 2)
            if s.button((X, 500, 130, 44), "SUBMIT"): s.submit()
        if s.button((X + 145 if r["status"] != "NONE" else X, 500, 130, 44), "RETAKE", outline=True):
            live = bool(s.scan and s.scan.get("live")); s.res = None
            if live: s.cam_on = True; s.go("cam")
            else: s.go("detect")

    def submit(s):
        # Confirm the capture only: show it back on Attendance and wait for Turn In
        # (nothing is written to the database until Turn In is pressed).
        s.go("detect"); s.toast("Capture submitted - press Turn In to save")

    def s_done(s):
        s.side(); s.brand_top()
        cx, cy = 655, 196
        cv2.circle(s.c, s._C(cx * s.sc + s.ox, cy * s.sc + s.oy), max(1, int(58 * s.sc)), s.acc, s._L(2))
        cv2.circle(s.c, s._C(cx * s.sc + s.ox, cy * s.sc + s.oy), max(1, int(50 * s.sc)), GREEN, -1)
        pts = [s._C((cx - 25) * s.sc + s.ox, cy * s.sc + s.oy), s._C((cx - 7) * s.sc + s.ox, (cy + 20) * s.sc + s.oy),
               s._C((cx + 27) * s.sc + s.ox, (cy - 20) * s.sc + s.oy)]
        cv2.polylines(s.c, [np.array(pts, np.int32)], False, (255, 255, 255), s._L(8), cv2.LINE_AA)
        s.ctext("TURN IN COMPLETE", (SB, 276, W - SB, 50), s.P["tx"], 2.4)
        s.ctext("Your PPE scan was recorded.", (SB, 322, W - SB, 30), s.P["sub"], 1.)
        for i, (t, tgt) in enumerate([("Start New", "detect"), ("See Records", "records"), ("Go Home", "home")]):
            if s.button((SB + 120 + i * 250, 390, 220, 52), t, outline=i > 0): s.res = None; s.go(tgt)

    # ---------- 6 records ----------
    def filtered(s):
        f, today, out = s.flt, dt.date.today(), []; lim = {"Today": 0, "7 days": 7, "30 days": 30}.get(f["Date"])
        for r in s.recs:
            if f["Branch"] not in ("All", r["branch"]) or f["Gender"] not in ("All", r["gender"]): continue
            if lim is not None and (today - dt.date.fromisoformat(r["date"])).days > lim: continue
            out.append(r)
        return out[::-1]

    def export(s, rows):
        p = f"{D}/records_export.csv"
        with open(p, "w", newline="") as fh:
            w = csv.writer(fh); w.writerow(["ID", "Name", "Branch", "Gender", "Time", "Date", "Compliance", "Missing"])
            for r in rows: w.writerow([r["id"], r["name"], r["branch"], r["gender"], r["time"], r["date"], r["status"], ";".join(r["missing"])])
        s.toast("Saved " + p)

    def s_records(s):
        s.top("Records"); x = SB + 40; f = s.flt
        f["Branch"] = s.drop((x, 110, 140, 34), "Branch", ["All"] + BRANCHES, f["Branch"])
        f["Date"] = s.drop((x + 160, 110, 140, 34), "Date", ["All", "Today", "7 days", "30 days"], f["Date"])
        f["Gender"] = s.drop((x + 320, 110, 140, 34), "Gender", ["All"] + GENDERS, f["Gender"])
        rows = s.filtered()
        if s.del_armed is not None and all(r.get("scan_id") != s.del_armed for r in rows): s.del_armed = None
        if s.button((x + 600, 110, 190, 34), "DOWNLOAD"): s.export(rows)
        cnt = {k: sum(r["status"] == k for r in rows) for k in ("SAFE", "PASSED", "DANGER")}; tot = sum(cnt.values()); cx, cy, R = x + 70, 238, 60
        s.txt("Compliance", x, 176, 1.3, s.P["tx"], 2)
        if tot:
            a = -90.
            for k, v in cnt.items():
                if v:
                    cv2.ellipse(s.c, s._C(cx * s.sc + s.ox, cy * s.sc + s.oy), (max(1, int(R * s.sc)), max(1, int(R * s.sc))), 0, a, a + 360 * v / tot, COL[k], -1); a += 360 * v / tot
            cv2.circle(s.c, s._C(cx * s.sc + s.ox, cy * s.sc + s.oy), max(1, int(R * .55 * s.sc)), s.P["bg"], -1)
            s.ctext(str(tot), (cx - 30, cy - 16, 60, 32), s.P["tx"], 1.4)
        else:
            cv2.circle(s.c, s._C(cx * s.sc + s.ox, cy * s.sc + s.oy), max(1, int(R * s.sc)), s.P["line"], -1)
        for i, (k, t) in enumerate([("SAFE", "Green - Safety"), ("PASSED", "Orange - Passed/Missing"), ("DANGER", "Red - Danger")]):
            cv2.circle(s.c, s._C((x + 170) * s.sc + s.ox, (218 + i * 30) * s.sc + s.oy), max(1, int(8 * s.sc)), COL[k], -1)
            s.txt(f"{t}: {cnt[k]}", x + 190, 224 + i * 30)
        cols = [("ID NO.", 0), ("NAME", 120), ("TIME", 360), ("DATE", 460), ("Compliance", 610)]; ty = 322
        tw_ = W - 30 - x
        rrect(s.c, s._CR((x, ty, tw_, 32)), 8 * s.sc, fill=s.acc)
        for h_, o in cols: s.txt(h_, x + 10 + o, ty + 22, .95, (255, 255, 255))
        per = 7; s.pg = max(0, min(s.pg, max(0, (len(rows) - 1) // per)))
        for i, r in enumerate(rows[s.pg * per:(s.pg + 1) * per]):
            y = ty + 32 + i * 32
            if i % 2 == 0:
                cv2.rectangle(s.c, s._C(x * s.sc + s.ox, y * s.sc + s.oy), s._C((x + tw_) * s.sc + s.ox, (y + 32) * s.sc + s.oy), s.P["card"], -1)
            vals = [r["id"], r["name"][:22], r["time"], dt.date.fromisoformat(r["date"]).strftime("%b %d, %Y")]
            for (h_, o), v in zip(cols, vals): s.txt(v, x + 10 + o, y + 22, .95)
            cv2.circle(s.c, s._C((x + 620) * s.sc + s.ox, (y + 16) * s.sc + s.oy), max(1, int(8 * s.sc)), COL[r["status"]], -1)
            s.txt(r["status"], x + 640, y + 22, .95, COL[r["status"]])
            if r["id"] == s.u["id"] and r.get("scan_id") is not None:
                armed = s.del_armed == r["scan_id"]
                if s.button((x + 748, y + 4, 66, 24), "Confirm?" if armed else "Delete", RED, not armed):
                    if armed: s.delete_record(r)
                    else: s.del_armed = r["scan_id"]; s.toast("Click Confirm? again to delete this record")
            cv2.line(s.c, s._C(x * s.sc + s.ox, (y + 32) * s.sc + s.oy), s._C((x + tw_) * s.sc + s.ox, (y + 32) * s.sc + s.oy), s.P["line"], s._L(1))
        if s.button((x, 604, 90, 34), "Prev", outline=True): s.pg -= 1
        if s.button((x + 102, 604, 90, 34), "Next", outline=True): s.pg += 1
        s.txt(f"Page {s.pg + 1} / {max(1, (len(rows) + per - 1) // per)}   ({len(rows)} records)", x + 212, 626, .95, s.P["sub"])
        s.txt("Delete shows only on your own records.", x + 470, 626, .8, s.P["sub"])

    def delete_record(s, r):
        try:
            s.db.delete_record(r["scan_id"])
            s.recs = s.db.load_records()
            try: os.remove(r.get("image", ""))
            except Exception: pass
            s.del_armed = None; s.toast("Record deleted")
        except Exception as e:
            s.toast("Could not delete record: " + str(e)[:55])

    # ---------- 7 profile / 7.2-7.3 edit ----------
    def s_profile(s):
        s.top("Profile Info"); u = s.u; x = SB + 40
        av = avatar(u["id"], 170)
        dcx, dcy = s._C((x + 100) * s.sc + s.ox, 220 * s.sc + s.oy)
        dn = max(1, int(av.shape[0] * s.sc))
        avd = cv2.resize(av, (dn, dn))
        m = np.zeros((dn, dn), np.uint8); cv2.circle(m, (dn // 2, dn // 2), dn // 2, 255, -1)
        roi = s.c[dcy - dn // 2:dcy - dn // 2 + dn, dcx - dn // 2:dcx - dn // 2 + dn]
        if roi.shape[:2] == (dn, dn): roi[m > 0] = avd[m > 0]
        cv2.circle(s.c, (dcx, dcy), dn // 2, (200, 200, 200), s._L(2))
        items = [("ID NO.", u["id"]), ("NAME", u["name"]), ("AGE", u["age"]), ("BRANCH", u["branch"]), ("ADDRESS", u["address"]),
                 ("GENDER", u["gender"]), ("BIRTHDATE", u["birthdate"]), ("CONTACT NO.", u["contact"]), ("EMAIL", u["email"])]
        for i, (k, v) in enumerate(items):
            cx = x + 260 + (i // 5) * 280; y = 120 + (i % 5) * 70
            s.txt(k, cx, y, .85, s.P["sub"]); s.txt(v or "-", cx, y + 28, 1.1)
            cv2.line(s.c, s._C(cx * s.sc + s.ox, (y + 38) * s.sc + s.oy), s._C((cx + 250) * s.sc + s.ox, (y + 38) * s.sc + s.oy), s.P["line"], s._L(1))
        if s.button((x, 340, 210, 46), "EDIT PROFILE"): s.go("edit")
        if s.button((x, 400, 210, 46), "DOWNLOAD RESUME", outline=True): s.resume()

    def resume(s):
        u = s.u; im = np.full((900, 700, 3), 255, np.uint8); cv2.rectangle(im, (0, 0), (700, 110), s.acc, -1)
        cv2.putText(im, "PPE VISUALIZER - EMPLOYEE RESUME", (30, 65), F, .9, (255, 255, 255), 2, cv2.LINE_AA); paste_circle(im, avatar(u["id"], 150), 110, 210)
        for i, k in enumerate(["id", "name", "age", "branch", "address", "gender", "birthdate", "contact", "email"]):
            cv2.putText(im, f"{k.upper()}: {u[k] or '-'}", (220, 150 + i * 40), F, .7, (30, 30, 30), 1, cv2.LINE_AA)
        mine = [r for r in s.recs if r["id"] == u["id"]]; cv2.putText(im, "PPE COMPLIANCE HISTORY", (30, 580), F, .8, (30, 30, 30), 2, cv2.LINE_AA)
        for i, k in enumerate(("SAFE", "PASSED", "DANGER")):
            cv2.circle(im, (45, 620 + i * 40), 8, COL[k], -1); cv2.putText(im, f"{k}: {sum(r['status'] == k for r in mine)}", (65, 627 + i * 40), F, .7, (30, 30, 30), 1, cv2.LINE_AA)
        cv2.putText(im, "Generated by PPE Visualizer - Capixer Tech Corp.", (30, 862), F, .65, (130, 130, 130), 1, cv2.LINE_AA)
        p = f"{D}/resume_{u['id']}.png"; cv2.imwrite(p, im); s.toast("Saved " + p)

    def s_edit(s):
        s.top("Edit Profile"); u = s.u; f = s.form; x = SB + 40
        av = avatar(u["id"], 150)
        dcx, dcy = s._C((x + 100) * s.sc + s.ox, 210 * s.sc + s.oy)
        dn = max(1, int(av.shape[0] * s.sc))
        avd = cv2.resize(av, (dn, dn))
        m = np.zeros((dn, dn), np.uint8); cv2.circle(m, (dn // 2, dn // 2), dn // 2, 255, -1)
        roi = s.c[dcy - dn // 2:dcy - dn // 2 + dn, dcx - dn // 2:dcx - dn // 2 + dn]
        if roi.shape[:2] == (dn, dn): roi[m > 0] = avd[m > 0]
        cv2.circle(s.c, (dcx, dcy), dn // 2, (200, 200, 200), s._L(2))
        s.field("e_path", (x, 330, 210, 34), "Image path")
        if s.button((x, 380, 210, 38), "CHANGE PICTURE" if os.path.exists(f"{D}/avatars/{u['id']}.png") else "UPLOAD PICTURE"): s.set_avatar()
        c1, c2 = x + 260, x + 560
        s.field("", (c1, 120, 250, 36), "ID NO.", val=u["id"]); s.field("e_name", (c1, 190, 250, 36), "NAME"); s.field("e_age", (c1, 260, 250, 36), "AGE")
        f["e_branch"] = s.drop((c1, 330, 250, 36), "BRANCH", BRANCHES, f["e_branch"]); s.field("e_addr", (c1, 400, 250, 36), "ADDRESS")
        f["e_gender"] = s.drop((c2, 120, 250, 36), "GENDER", GENDERS, f["e_gender"]); s.field("e_bd", (c2, 190, 250, 36), "BIRTHDATE (YYYY-MM-DD)")
        s.field("e_ct", (c2, 260, 250, 36), "CONTACT NO."); s.field("e_em", (c2, 330, 250, 36), "EMAIL")
        if s.button((c2, 400, 250, 44), "UPDATE PROFILE"): s.update()
        if s.button((x, 440, 210, 38), "CANCEL", outline=True): s.go("profile")

    def set_avatar(s):
        p = pick_image() or s.form.get("e_path", "").strip().strip('"'); im = read_img(p) if p else None
        if im is None: return s.toast("No image selected")
        h, w = im.shape[:2]; m = min(h, w); im = im[(h - m) // 2:(h + m) // 2, (w - m) // 2:(w + m) // 2]
        cv2.imwrite(f"{D}/avatars/{s.u['id']}.png", cv2.resize(im, (256, 256))); AV.clear(); s.toast("Picture updated")

    def update(s):
        f, u = s.form, s.u
        u.update(name=f["e_name"].strip() or u["name"], age=f["e_age"], address=f["e_addr"], branch=f["e_branch"], gender=f["e_gender"],
                 birthdate=f["e_bd"], contact=f["e_ct"], email=f["e_em"])
        try:
            s.db.update_user(s.user, u)
            s.toast("Profile updated")
            s.go("profile")
        except Exception as e:
            s.toast("Could not update profile: " + str(e)[:60])

    def portal(s, r):  # glassy card with accent top strip
        x, y, w, h = r
        rrect(s.c, s._CR(r), 14 * s.sc, fill=s.P["card"], line=s.P["line"], lth=s._L(1), shadow=int(8 * s.sc))
        rrect(s.c, s._CR((x, y, w, 6)), 3 * s.sc, fill=s.acc)

    # ---------- settings ----------
    def s_settings(s):
        s.top("Settings"); t = s.tmp; x = SB + 40
        s.txt("Dark Mode", x, 123, 1.2); t["dark"] = s.toggle(x + 200, 104, t["dark"])
        t["lang"] = s.drop((x, 180, 260, 36), "Language", ["English", "Filipino"], t["lang"])
        s.txt("Application Theme", x, 263, 1.2)
        s.txt("Click a colour to preview instantly", x + 230, 296, .8, s.P["sub"])
        sx = x + 230
        for i, ac in enumerate(ACC):
            r = (sx + i * 44, 244, 36, 36)
            rrect(s.c, s._CR(r), 10 * s.sc, fill=ac, line=s.P["line"], lth=s._L(1))
            if i == t["accent"]:
                rrect(s.c, s._CR((r[0] - 4, r[1] - 4, r[2] + 8, r[3] + 8)), 12 * s.sc, line=(255, 255, 255), lth=s._L(2))
            if s.hit(r): t["accent"] = i
        t["font"] = int(s.drop((x, 345, 120, 36), "Font Size", ["10", "11", "12", "13", "14", "16"], str(t["font"])))
        s.txt("Press SAVE CHANGES to apply theme, language and font.", x, 438, .85, s.P["sub"])
        s.txt("PPE Requirements", x + 560, 123, 1.2, s.acc, 2)
        for i, k in enumerate(PK):
            s.txt(LBL[k], x + 560, 173 + i * 50, 1.1); t["req"][k] = s.toggle(x + 780, 155 + i * 50, t["req"][k])
        if s.button((x, 520, 200, 46), "SAVE CHANGES"):
            s.u["set"] = copy.deepcopy(t)
            try:
                s.db.update_user(s.user, s.u)
                s.toast("Settings saved")
            except Exception as e:
                s.toast("Could not save settings: " + str(e)[:55])
        if s.button((x + 220, 520, 200, 46), "RESET DEFAULT", RED, True): s.tmp = copy.deepcopy(DEF)


def main():
    app = App()
    cv2.namedWindow(WIN, cv2.WINDOW_NORMAL)
    try:
        cv2.setWindowProperty(WIN, cv2.WND_PROP_FULLSCREEN, cv2.WINDOW_FULLSCREEN)
        app.full = True
    except Exception:
        try:
            cv2.resizeWindow(WIN, app.disp_w, app.disp_h)
        except Exception:
            pass
        app.full = False
    cv2.setMouseCallback(WIN, app.mouse)
    try:
        while True:
            app.frame()
            k = cv2.waitKey(15)
            try:
                if cv2.getWindowProperty(WIN, cv2.WND_PROP_VISIBLE) < 1: break
            except Exception:
                pass
            app.keys(k)
            if app.frame_n % 30 == 0:
                try:
                    _, _, ww, wh = cv2.getWindowImageRect(WIN)
                    app.set_disposed(ww, wh)
                except Exception:
                    pass
    except SystemExit:
        pass
    finally:
        app.cam_close()
        app.db.close()
        cv2.destroyAllWindows()

if __name__ == "__main__":
    main()
