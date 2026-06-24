"""
NickiPlay2 - 键盘音游 (直接导入 osu2key 模块)
启动时自动扫描 music/ 下所有 osu! 谱面
操作: D F J K | ↑↓选歌 Enter确认 ESC退出
"""
import pygame, sys, os, math

# 直接导入 osu2key 模块
import osu2key

pygame.init()
pygame.mixer.init()

W, H = 420, 620
screen = pygame.display.set_mode((W, H))
pygame.display.set_caption("Nicki Play")
pygame.key.stop_text_input()#禁用文本输入
clock = pygame.time.Clock()#控制帧率
MUSIC_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'music')

try:#黑体粗体
    f24 = pygame.font.SysFont('simhei', 24, bold=True)
    f32 = pygame.font.SysFont('simhei', 32, bold=True)
    f20 = pygame.font.SysFont('simhei', 20, bold=True)
    f18 = pygame.font.SysFont('simhei', 18, bold=True)
    f16 = pygame.font.SysFont('simhei', 16)
    f13 = pygame.font.SysFont('simhei', 13)
except:
    f24 = pygame.font.Font(None, 30)#默认字体
    f32 = pygame.font.Font(None, 40)
    f20 = pygame.font.Font(None, 28)
    f18 = pygame.font.Font(None, 24)
    f16 = pygame.font.Font(None, 22)
    f13 = pygame.font.Font(None, 18)

# =========== 常量 ===========
KEYS = [pygame.K_d, pygame.K_f, pygame.K_j, pygame.K_k]
KEY_CH = ['D', 'F', 'J', 'K']
COLS = 4
LW, LG = 75, 12#轨道宽度和间隔
LX = (W - (COLS * LW + (COLS - 1) * LG)) // 2#左边界x坐标
JY = 560#判定线y坐标
SCROLL_MS = 1800#顶部到底滚动时间
HIT_W = {'perfect': 25, 'great': 55, 'good': 95, 'bad': 145}#判定规则
SCORE_M = {'perfect': 300, 'great': 200, 'good': 100, 'bad': 50, 'miss': 0}#基础分数
JUDGE_C = {'perfect': (255, 215, 0), 'great': (85, 187, 255), 'good': (85, 255, 85),
           'bad': (255, 170, 0), 'miss': (255, 68, 68)}#颜色设置，金色，淡蓝，淡绿，橙色，红色

PINK = (255, 151, 203)#主题颜色
PINK_L = (255, 187, 221)#副主题颜色
WHITE = (255, 255, 255)
LANE_C = [(40, 15, 30), (40, 20, 32), (40, 15, 28), (25, 25, 28)]#轨道颜色
LANE_HI = [(80, 25, 55), (80, 35, 60), (80, 25, 50), (45, 45, 50)]#轨道按下后的颜色
NOTE_C = [PINK, PINK_L, (255, 113, 184), (80, 80, 80)]#音符颜色
NOTE_HI = [(255, 200, 230), (255, 232, 245), (255, 184, 220), (160, 160, 160)]#音符按下后的颜色

# 计算轨道x坐标
def cx(col):
    return LX + col * (LW + LG)

# =========== 启动时扫描谱面 ===========
print("[NickiPlay2] 正在扫描谱面...")
_all_songs = osu2key.find_all_songs(MUSIC_DIR)
# 过滤：>= 550 个音符
SONGS = [s for s in _all_songs if s['note_count'] >= 550]
print(f"\n[NickiPlay2] {len(_all_songs)} 首 -> 过滤后 {len(SONGS)} 首 (>=550 notes)")
if not SONGS:
    print("[NickiPlay2] 错误: 没有符合条件的谱面！")
    sys.exit(1)

# =========== 音符类 ===========
class Note:


    def __init__(self, d):
        self.t = d[0]
        self.col = d[1]
        # osu2key 输出 4 元组 (t, col, is_hold, end)
        # songs_data 可能是 2 元组 (t, col) 或 4 元组 (t, col, True, end)
        self.hold = len(d) >= 4 and d[2] is True
        self.end = d[3] if (len(d) >= 4 and d[2] is True) else self.t
        self.hit = False
        self.missed = False
        self.head_hit = False
    def y(self, now):
        return JY - (self.t - now) * (JY / SCROLL_MS)
    def end_y(self, now):#计算hold的y坐标
        return JY - (self.end - now) * (JY / SCROLL_MS)

# =========== 游戏类 ===========
class Game:
    def __init__(self):
        self.song = None
        self.reset()#初始化所有状态

    def load_song(self, song):
        self.song = song
        self.reset()

    def reset(self):
        self.state = 'idle'#开始画面，等待玩家按键
        self.notes = []
        self.time = 0
        self.score = 0
        self.combo = 0
        self.max_c = 0#最大连击数
        self.hits = 0
        self.j = {'perfect': 0, 'great': 0, 'good': 0, 'bad': 0, 'miss': 0}
        self.popup = None#判定弹出的文字
        self.pulse = 0.0
        self.glow = [0.0] * 4
        self.hold = [None] * 4
        self.start_t = 0
        self._prev = [False] * 4#清除之前的
        if self.song:
            self.notes = [Note(d) for d in self.song['note_data']]

    def total_notes(self):
        return len(self.notes)

    def acc(self):#得分情况
        t = sum(self.j.values())
        return 0 if t == 0 else (self.j['perfect'] * 300 + self.j['great'] * 200 +
                                  self.j['good'] * 100 + self.j['bad'] * 50) / (t * 300) * 100

    def grade(self):#评级
        a = self.acc()
        if a >= 99: return 'SS'
        if a >= 95: return 'S'
        if a >= 90: return 'A'
        if a >= 80: return 'B'
        if a >= 70: return 'C'
        if a >= 60: return 'D'
        return 'F'

#按键按下判定
    def press(self, col, now):
        best, bd = None, float('inf')
        for n in self.notes:
            if n.col != col or n.hit or n.missed or (n.hold and n.head_hit):
                continue
            d = abs(n.t - now)
            #循环找到最接近的音符
            if d < HIT_W['bad'] and d < bd:
                bd, best = d, n
        if not best: return
        #best分级
        if bd <= HIT_W['perfect']: j = 'perfect'
        elif bd <= HIT_W['great']: j = 'great'
        elif bd <= HIT_W['good']: j = 'good'
        elif bd <= HIT_W['bad']: j = 'bad'
        else: return
        #处理hold和普通音符，令hit== True
        if best.hold:
            best.head_hit = True
            self.hold[col] = best
        else:
            best.hit = True
        self._judge(j, now)

    #松手判定
    def release(self, col, now):
        h = self.hold[col]#取出hold
        if not h: return
        d = abs(h.end - now)#松手长按时间
        if d <= HIT_W['perfect']: j = 'perfect'
        elif d <= HIT_W['great']: j = 'great'
        elif d <= HIT_W['good']: j = 'good'
        elif d <= HIT_W['bad']: j = 'bad'
        else: j = 'bad' if now < h.end else 'great'
        h.hit = True
        self.hold[col] = None#标记处理
        self._judge(j, now)

    def _judge(self, j, now):
        self.j[j] += 1
        self.combo = 0 if j == 'miss' else self.combo + 1
        self.max_c = max(self.max_c, self.combo)#最大连击数
        mul = 2.0 if self.combo >= 50 else (1.5 if self.combo >= 20 else 1.0)#连击倍率
        self.score += int(SCORE_M[j] * mul)
        self.hits += 1#已判定音符
        self.popup = (j.upper(), JUDGE_C[j], now + 600)#弹窗以及持续时间
        if j != 'miss': self.pulse = 1.0#给个视觉冲击

    def check_miss(self, now):
        for n in self.notes:
            if n.hit or n.missed: continue
            if n.hold and n.head_hit:#对hold进行miss判定
                if now > n.end + HIT_W['bad']:
                    n.missed = True
                    if self.hold[n.col] is n: self.hold[n.col] = None
                continue
            if now - n.t > HIT_W['bad']:#对普通音符进行miss判定
                n.missed = True
                self._judge('miss', now)
   #防止音符被重复判定
    def poll_keys(self):
        p = pygame.key.get_pressed()
        cur = [p[k] for k in KEYS]
        for c in range(4):
            if cur[c] and not self._prev[c]:
                self.glow[c] = 1.0
                self.press(c, self.time)
            elif not cur[c] and self._prev[c]:
                self.release(c, self.time)
        self._prev = cur

    def update(self):
        if self.state != 'playing': return
        self.time = pygame.time.get_ticks() - self.start_t#歌曲开始经过的时间
        if self.song and self.song.get('audio') and os.path.exists(self.song['audio']):
            pos = pygame.mixer.music.get_pos()#获取音频位置
            if pos > 0: self.time = pos
        self.poll_keys()
        self.check_miss(self.time)
        for i in range(4): self.glow[i] = max(0, self.glow[i] - 0.06)
        self.pulse = max(0, self.pulse - 0.03)
        for i in range(4):
            h = self.hold[i]
            if h and self.time > h.end + HIT_W['bad']:
                h.missed = True
                self.hold[i] = None
        if sum(1 for n in self.notes if not n.hit and not n.missed) == 0:#统计未被处理的音符的数量
            self.state = 'ended'

    def start_play(self):
        self.state = 'playing'
        self.start_t = pygame.time.get_ticks()
        self._prev = [False] * 4#清除上一首歌曲D，F，J，K的状态
        if self.song and self.song.get('audio') and os.path.exists(self.song['audio']):
            try:
                pygame.mixer.music.load(self.song['audio'])#加载歌曲
                pygame.mixer.music.play(0)
            except:
                pass

     #停止音频
    def stop_audio(self):
        try:
            pygame.mixer.music.stop()
        except:
            pass


game = Game()
if SONGS:
    game.load_song(SONGS[0])#第一首歌为默认值

# =========== 菜单 ===========
menu_idx = 0
in_menu = True

def draw_menu():
    screen.fill((10, 4, 8))#填充背景颜色
    t = f32.render("Nicki Play", True, PINK)
    screen.blit(t, (W // 2 - t.get_width() // 2, 15))#水平居中，靠近顶部
    t2 = f13.render("UP/DOWN Select ENTER Confirm ESC Back", True, (130, 90, 110))
    screen.blit(t2, (W // 2 - t2.get_width() // 2, 52))#放在标题下

    items = len(SONGS)
    max_visible = min(items, 6)#菜单最大显示数
    scroll = max(0, min(menu_idx - max_visible // 2, items - max_visible))

    y_start = 80#菜单开始位置
    for i in range(scroll, min(scroll + max_visible, items)):
        s = SONGS[i]
        y = y_start + (i - scroll) * 82
        selected = i == menu_idx
        if selected:#选中状态
            pygame.draw.rect(screen, (55, 22, 42), (30, y - 8, W - 60, 74), 0, 8)
            pygame.draw.rect(screen, (PINK[0], PINK[1], PINK[2], 50), (30, y - 8, W - 60, 74), 2, 8)#边框
        else:#未选中状态
            pygame.draw.rect(screen, (22, 10, 18), (30, y - 8, W - 60, 74), 0, 8)
            pygame.draw.rect(screen, (45, 18, 32), (30, y - 8, W - 60, 74), 1, 8)
        if selected:
            cur = f18.render("->", True, PINK)
            screen.blit(cur, (15, y + 8))

        title_c = PINK if selected else PINK_L
        tt = f18.render(s['title'][:28], True, title_c)
        screen.blit(tt, (48, y))
        sub_c = (170, 130, 150) if selected else (110, 80, 95)
        st = f13.render(s.get('artist', '')[:30] + ' - ' + s.get('version', '')[:25], True, sub_c)
        screen.blit(st, (48, y + 26))
        nc = (190, 160, 170) if selected else (90, 70, 80)
        nt = f13.render(f"{s['note_count']} notes", True, nc)
        screen.blit(nt, (W - 48 - nt.get_width(), y + 26))
        # 统计 hold 数
        holds = sum(1 for n in s['note_data'] if len(n) >= 4 and n[2] is True)
        nt2 = f13.render(f"{holds} holds", True, nc)
        screen.blit(nt2, (W - 48 - nt2.get_width(), y + 46))
        if s.get('audio') and os.path.exists(s['audio']):
            aic = (100, 200, 120) if selected else (60, 130, 70)
        else:
            aic = (180, 100, 100) if selected else (110, 60, 60)
        at = f13.render("A" if s.get('audio') and os.path.exists(s['audio']) else "X", True, aic)
        screen.blit(at, (48, y + 46))

# =========== 开始画面 ===========
def draw_start():
    screen.fill((10, 4, 8))
    t = f32.render(game.song['title'][:25], True, PINK)
    screen.blit(t, (W // 2 - t.get_width() // 2, H // 2 - 150))
    t2 = f20.render(game.song.get('artist', '')[:30], True, PINK_L)
    screen.blit(t2, (W // 2 - t2.get_width() // 2, H // 2 - 105))
    t3 = f13.render(game.song.get('version', '')[:35], True, (150, 110, 130))
    screen.blit(t3, (W // 2 - t3.get_width() // 2, H // 2 - 78))
    ky = H // 2 - 30
    for i, ch in enumerate(KEY_CH):
        kx = W // 2 - 75 + i * 50
        pygame.draw.rect(screen, (80, 30, 55), (kx - 18, ky - 15, 36, 36), 2, 6)
        lbl = f24.render(ch, True, PINK)
        screen.blit(lbl, (kx - lbl.get_width() // 2, ky - lbl.get_height() // 2))
    # 统计 hold 数
    holds = sum(1 for n in game.notes if n.hold)
    cnt = f16.render(f"{game.total_notes()} notes  {holds} holds", True, (120, 80, 100))
    screen.blit(cnt, (W // 2 - cnt.get_width() // 2, H // 2 + 95))
    bck = f13.render("ESC to Menu", True, (100, 70, 85))
    screen.blit(bck, (W // 2 - bck.get_width() // 2, H // 2 + 120))

# =========== 游戏渲染 ===========
def draw_lanes(g):
    p = g.pulse * math.sin(g.pulse * math.pi) if g.pulse > 0 else 0  # 脉冲强度，页面渲染
    screen.fill((min(18 + int(12 * p), 255), min(8 + int(6 * p), 255), min(14 + int(10 * p), 255)))


    for i in range(COLS):
        x = cx(i)
        gl = min(g.glow[i], 1.0)
        c1, c2 = LANE_C[i], LANE_HI[i]#轨道基础颜色，轨道高亮颜色
        c = (int(c1[0] + (c2[0] - c1[0]) * gl), int(c1[1] + (c2[1] - c1[1]) * gl), int(c1[2] + (c2[2] - c1[2]) * gl))
        pygame.draw.rect(screen, c, (x, 0, LW, H))
        pygame.draw.line(screen, (60, 25, 42), (x, 0), (x, H), 1)
        if i == COLS - 1:
            pygame.draw.line(screen, (60, 25, 42), (x + LW, 0), (x + LW, H), 1)
        kc = NOTE_HI[i] if pygame.key.get_pressed()[KEYS[i]] else (150, 110, 130)
        kl = f18.render(KEY_CH[i], True, kc)
        screen.blit(kl, (x + LW // 2 - kl.get_width() // 2, JY + 25))
        if gl > 0.01:
            s = pygame.Surface((LW, H - JY), pygame.SRCALPHA)
            s.fill((PINK[0], PINK[1], PINK[2], int(gl * 40)))
            screen.blit(s, (x, JY))
    lx, lw = LX, COLS * LW + (COLS - 1) * LG
    for yy in range(-2, 3):
        a = max(0, min(255, 15 + abs(yy) * 12))
        pygame.draw.line(screen, (PINK[0], PINK[1], PINK[2], a), (lx, JY + yy), (lx + lw, JY + yy), 2)
    for i in range(COLS):
        pygame.draw.circle(screen, (255, 151, 203, 50), (cx(i) + LW // 2, JY), 5)

def draw_notes(g):
    if g.state not in ('playing', 'ended'): return
    now = g.time if g.state == 'playing' else 0
    for n in g.notes:
        if n.hit or n.missed: continue
        if g.state == 'playing' and n.t > now + SCROLL_MS + 200: continue
        y = n.y(now)
        if y < -50 and (not n.hold or not n.head_hit): continue
        x = cx(n.col)
        pad, nw = LW * 0.15, LW - LW * 0.3
        nh = 16
        holding = n.head_hit and not n.hit and g.hold[n.col] is n

        if n.hold:
            ey = n.end_y(now)
            # 长按
            if n.head_hit:
                # 已按下：从判定线到尾部
                body_top = JY
                body_bot = ey - nh / 2
            else:
                # 未按下：从头到尾部
                body_top = y + nh / 2
                body_bot = ey - nh / 2
            if body_bot > body_top:
                bw = LW * 0.40
                bx = x + (LW - bw) / 2
                col = NOTE_HI[n.col] if holding else NOTE_C[n.col]#按住了是高亮
                a = 180 if holding else (140 if n.head_hit else 55)
                sa = pygame.Surface((W, H), pygame.SRCALPHA)
                pygame.draw.rect(sa, col + (a,), (bx, body_top, bw, body_bot - body_top), 0, 4)
                screen.blit(sa, (0, 0))
            # 头部
            if y > -20 and y < H + 20:#头部在屏幕内
                c = NOTE_HI[n.col] if holding else NOTE_C[n.col]
                pygame.draw.rect(screen, c, (x + pad, y - nh / 2, nw, nh), 0, 6)
                hl = pygame.Surface((nw - 6, 5), pygame.SRCALPHA)
                hl.fill((255, 255, 255, 70))
                screen.blit(hl, (x + pad + 3, y - nh / 2 + 3))
            # 尾部标记（未按下时）
            if not n.head_hit:
                ty = max(ey, y + 15)
                if ty > -20 and ty < H + 20:
                    s2 = pygame.Surface((W, H), pygame.SRCALPHA)
                    bw2 = LW * 0.25
                    pygame.draw.rect(s2, NOTE_C[n.col] + (90,), (x + (LW - bw2) / 2, ty - 3, bw2, 6), 0, 3)
                    screen.blit(s2, (0, 0))
        else:
            if y > -20 and y < H + 20:
                c = NOTE_C[n.col]
                pygame.draw.rect(screen, c, (x + pad, y - nh / 2, nw, nh), 0, 6)
                hl = pygame.Surface((nw - 6, 5), pygame.SRCALPHA)
                hl.fill((255, 255, 255, 60))
                screen.blit(hl, (x + pad + 3, y - nh / 2 + 3))

#上方条显示
def draw_hud(g):
    now = g.time
    sc = f24.render(f"{g.score:,}", True, PINK_L)
    screen.blit(sc, (12, 8))
    ac = f13.render(f"{g.acc():.2f}%", True, (160, 120, 140))
    screen.blit(ac, (W - ac.get_width() - 12, 12))
    if g.combo >= 2:
        co = f32.render(f"{g.combo}", True, PINK)
        screen.blit(co, (W // 2 - co.get_width() // 2, 22))
        co2 = f13.render("COMBO", True, PINK_L)
        screen.blit(co2, (W // 2 - co2.get_width() // 2, 56))
    if g.popup:
        text, color, et = g.popup
        if now < et:
            prog = (now - (et - 600)) / 600
            a = int(255 * (1 - prog))
            yoff = -20 * prog
            sf = f24.render(text, True, color)
            fs = pygame.Surface(sf.get_size(), pygame.SRCALPHA)
            fs.blit(sf, (0, 0))
            fs.set_alpha(max(0, min(255, a)))
            screen.blit(fs, (W // 2 - sf.get_width() // 2, JY - 60 + yoff))
    if g.song and g.song.get('song_len', 0) > 0:
        prog = min(now / g.song['song_len'], 1)
        bw = COLS * LW + (COLS - 1) * LG
        pygame.draw.rect(screen, (50, 22, 36), (LX, 4, bw, 3), 0, 2)
        if prog > 0:
            pygame.draw.rect(screen, PINK, (LX, 4, int(bw * prog), 3), 0, 2)

def draw_end(g):
    draw_notes(g)
    draw_hud(g)
    s_ = pygame.Surface((W, H), pygame.SRCALPHA)
    s_.fill((10, 4, 8, 215))
    screen.blit(s_, (0, 0))
    gr = f32.render(g.grade(), True, PINK)
    screen.blit(gr, (W // 2 - gr.get_width() // 2, 70))
    sc = f24.render(f"{g.score:,}", True, WHITE)
    screen.blit(sc, (W // 2 - sc.get_width() // 2, 115))
    y = 165
    for label, val in [("Accuracy", f"{g.acc():.2f}%"), ("MaxComb", f"{g.max_c}x"),
                        ("Total", f"{sum(g.j.values())}/{g.total_notes()}")]:
        t = f16.render(f"{label}: {val}", True, PINK_L)
        screen.blit(t, (W // 2 - t.get_width() // 2, y)); y += 28
    y += 6
    for nm in ('perfect', 'great', 'good', 'bad', 'miss'):
        t = f16.render(f"{nm.upper()}  {g.j[nm]}", True, JUDGE_C[nm])
        screen.blit(t, (W // 2 - t.get_width() // 2, y)); y += 24
    y += 18
    rp = f20.render("— Press Any Key —", True, PINK)
    screen.blit(rp, (W // 2 - rp.get_width() // 2, y))
    bck = f13.render("ESC to Menu", True, (100, 70, 85))
    screen.blit(bck, (W // 2 - bck.get_width() // 2, y + 28))

# =========== 主循环 ===========
running = True
while running:
    clock.tick(60)#限定帧率

    if in_menu:
        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                running = False
            elif event.type == pygame.KEYDOWN:
                if event.key == pygame.K_ESCAPE:
                    running = False
                elif event.key == pygame.K_UP:
                    menu_idx = (menu_idx - 1) % len(SONGS)
                elif event.key == pygame.K_DOWN:
                    menu_idx = (menu_idx + 1) % len(SONGS)
                elif event.key in (pygame.K_RETURN, pygame.K_SPACE):
                    game.load_song(SONGS[menu_idx])
                    in_menu = False
        draw_menu()
        pygame.display.flip()
        continue

    # 游戏内事件
    for event in pygame.event.get():
        if event.type == pygame.QUIT:
            running = False
        elif event.type == pygame.KEYDOWN:
            if event.key == pygame.K_ESCAPE:
                if game.state in ('idle', 'ended'):
                    game.stop_audio()
                    in_menu = True
                    continue
                else:
                    running = False
            if game.state == 'idle':
                game.start_play()
                continue
            if game.state == 'ended':
                game.start_play()
                continue

    if game.state == 'playing':
        game.update()

    if game.state == 'idle':
        draw_start()
    elif game.state == 'playing':
        draw_lanes(game)
        draw_notes(game)
        draw_hud(game)
    elif game.state == 'ended':
        draw_lanes(game)
        draw_end(game)

    pygame.display.flip()

pygame.quit()
sys.exit()
