import math
import os
import random
import struct
import wave
from kivy.app import App
from kivy.clock import Clock
from kivy.core.audio import SoundLoader
from kivy.core.window import Window
from kivy.graphics import Color, Ellipse, Line, Rectangle, PushMatrix, PopMatrix, Rotate
from kivy.metrics import dp, sp
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.button import Button
from kivy.uix.label import Label
from kivy.uix.widget import Widget

Window.clearcolor = (0.06, 0.08, 0.06, 1)

UNIT_SPECS = {
    "infantry": {"name": "Пехота", "cost": 60, "hp": 55, "speed": 68, "range": 115, "dmg": 9, "cd": 0.65, "radius": 9, "vision": 165, "air": False, "splash": 0},
    "light_tank": {"name": "Л.Танк", "cost": 150, "hp": 165, "speed": 92, "range": 155, "dmg": 24, "cd": 1.15, "radius": 15, "vision": 195, "air": False, "splash": 0},
    "heavy_tank": {"name": "Т.Танк", "cost": 280, "hp": 350, "speed": 58, "range": 195, "dmg": 52, "cd": 1.70, "radius": 19, "vision": 190, "air": False, "splash": 18},
    "heli": {"name": "Вертолёт", "cost": 240, "hp": 145, "speed": 118, "range": 175, "dmg": 32, "cd": 0.95, "radius": 15, "vision": 240, "air": True, "splash": 14},
    "mlrs": {"name": "РСЗО", "cost": 320, "hp": 135, "speed": 54, "range": 265, "dmg": 65, "cd": 2.60, "radius": 16, "vision": 185, "air": False, "splash": 48},
    "turret": {"name": "Турель", "cost": 180, "hp": 280, "speed": 0, "range": 215, "dmg": 30, "cd": 0.90, "radius": 16, "vision": 235, "air": False, "splash": 0},
}

MISSIONS = [
    {"id": 1, "name": "1: Плацдарм", "river": False, "enemy_turrets": 1, "enemy_hq_hp": 1350, "start_money": 450},
    {"id": 2, "name": "2: Речной рубеж", "river": True, "enemy_turrets": 3, "enemy_hq_hp": 1700, "start_money": 520},
    {"id": 3, "name": "3: Цитадель", "river": True, "enemy_turrets": 5, "enemy_hq_hp": 2200, "start_money": 620},
]

DIFFICULTIES = {
    "Лёгкий": {"ai_cd": (3.8, 5.2), "enemy_income": 16},
    "Средний": {"ai_cd": (2.6, 4.0), "enemy_income": 22},
    "Тяжёлый": {"ai_cd": (1.8, 2.9), "enemy_income": 30},
}

class SoundBank:
    def __init__(self, cache_dir):
        self.enabled = True
        self.sounds = {}
        try:
            os.makedirs(cache_dir, exist_ok=True)
            for kind, dur in (("mg", 0.09), ("cannon", 0.22), ("boom", 0.42), ("rocket", 0.28), ("click", 0.06)):
                path = os.path.join(cache_dir, f"{kind}.wav")
                self._gen_wav(path, dur, kind)
                s = SoundLoader.load(path)
                if s:
                    s.volume = 0.45 if kind in ("mg", "click") else 0.70
                    self.sounds[kind] = s
        except Exception:
            pass

    def _gen_wav(self, path, duration, kind):
        if os.path.exists(path):
            return
        sr = 16000
        n = int(sr * duration)
        frames = bytearray()
        for i in range(n):
            t = i / sr
            env = max(0.0, 1.0 - (t / duration))
            noise = random.uniform(-1.0, 1.0)
            if kind == "mg":
                val = (noise * 0.7 + math.sin(2 * math.pi * 240 * t) * 0.3) * (env ** 2)
            elif kind == "cannon":
                freq = 130 * (1.0 - 0.6 * (t / duration))
                val = (math.sin(2 * math.pi * freq * t) * 0.65 + noise * 0.45) * (env ** 1.5)
            elif kind == "boom":
                freq = 75 * (1.0 - 0.5 * (t / duration))
                val = (math.sin(2 * math.pi * freq * t) * 0.55 + noise * 0.65) * (env ** 1.3)
            elif kind == "rocket":
                freq = 420 + 380 * (t / duration)
                val = (noise * 0.6 + math.sin(2 * math.pi * freq * t) * 0.35) * env
            else:
                val = math.sin(2 * math.pi * 680 * t) * (env ** 2) * 0.5
            sample = max(-32767, min(32767, int(val * 26000)))
            frames.extend(struct.pack("<h", sample))
        with wave.open(path, "wb") as wf:
            wf.setnchannels(1)
            wf.setsampwidth(2)
            wf.setframerate(sr)
            wf.writeframes(bytes(frames))

    def play(self, key):
        if not self.enabled:
            return
        s = self.sounds.get(key)
        if s:
            try:
                if s.state == "play":
                    s.stop()
                s.play()
            except Exception:
                pass

class Entity:
    def __init__(self, team, kind, x, y, is_building=False, custom_hp=None):
        self.team = team
        self.kind = kind
        self.x = x
        self.y = y
        self.is_building = is_building
        self.selected = False
        self.target_x = x
        self.target_y = y
        self.has_move_order = False
        self.attack_target = None
        self.angle = 90.0 if team == "player" else 270.0
        self.rotor_angle = 0.0
        self.cooldown = 0.0
        self.muzzle_flash = 0.0
        self.recoil = 0.0
        self.smoke_timer = 0.0
        self.track_timer = 0.0
        self.repair_glow = 0.0
        self.kills = 0
        self.rank = 0
        self.is_air = False
        self.splash = 0

        if is_building:
            if kind == "hq":
                self.max_hp = custom_hp or 1350
                self.radius = 32
                self.range = 175
                self.dmg = 18
                self.cd = 1.2
                self.vision = 250
            elif kind == "barracks":
                self.max_hp = 650
                self.radius = 22
                self.range = 0
                self.dmg = 0
                self.cd = 0
                self.vision = 185
            elif kind == "factory":
                self.max_hp = 800
                self.radius = 24
                self.range = 0
                self.dmg = 0
                self.cd = 0
                self.vision = 185
            elif kind == "solar":
                self.max_hp = 420
                self.radius = 21
                self.range = 0
                self.dmg = 0
                self.cd = 0
                self.vision = 170
            elif kind == "derrick":
                self.max_hp = 480
                self.radius = 21
                self.range = 0
                self.dmg = 0
                self.cd = 0
                self.vision = 180
        else:
            spec = UNIT_SPECS[kind]
            self.max_hp = custom_hp or spec["hp"]
            self.speed = spec["speed"]
            self.range = spec["range"]
            self.dmg = spec["dmg"]
            self.cd = spec["cd"]
            self.radius = spec["radius"]
            self.vision = spec["vision"]
            self.is_air = spec["air"]
            self.splash = spec["splash"]

        self.hp = self.max_hp

    def add_kill(self):
        if self.is_building:
            return
        self.kills += 1
        new_rank = min(3, self.kills // 2)
        if new_rank > self.rank:
            self.rank = new_rank
            self.max_hp = int(self.max_hp * 1.15)
            self.hp = min(self.max_hp, self.hp + int(self.max_hp * 0.25))
            
class BattleField(Widget):
    def __init__(self, hud_callback, sound_bank, **kwargs):
        super().__init__(**kwargs)
        self.hud_callback = hud_callback
        self.sfx = sound_bank
        self.mission_idx = 0
        self.difficulty = "Средний"
        self.show_minimap = True
        self.entities = []
        self.projectiles = []
        self.explosions = []
        self.craters = []
        self.wrecks = []
        self.tracks = []
        self.smoke_puffs = []
        self.sparks = []
        self.decor_props = []
        self.ground_patches = []
        self.rock_ridges = []
        self.road_points = []
        self.reeds = []
        self.oil_spots = []
        self.explored_zones = []
        self.player_money = 450
        self.enemy_money = 450
        self.income_timer = 0.0
        self.ai_timer = 2.2
        self.airstrike_cd = 0.0
        self.anim_phase = 0.0
        self.placing_mode = None
        self.aiming_airstrike = False
        self.drag_start = None
        self.drag_current = None
        self.game_over = None
        self.initialized = False

        self.bind(size=self.on_resize)
        Clock.schedule_interval(self.update, 1.0 / 30.0)

    def on_resize(self, *_):
        if not self.initialized and self.width > 100 and self.height > 100:
            self.reset_battle()

    def next_mission(self):
        self.mission_idx = (self.mission_idx + 1) % len(MISSIONS)
        self.reset_battle()

    def cycle_difficulty(self):
        order = ["Лёгкий", "Средний", "Тяжёлый"]
        self.difficulty = order[(order.index(self.difficulty) + 1) % len(order)]

    def toggle_minimap(self):
        self.show_minimap = not self.show_minimap
        self.sfx.play("click")

    def reset_battle(self):
        self.initialized = True
        self.entities.clear()
        self.projectiles.clear()
        self.explosions.clear()
        self.craters.clear()
        self.wrecks.clear()
        self.tracks.clear()
        self.smoke_puffs.clear()
        self.sparks.clear()
        self.explored_zones.clear()
        self.decor_props.clear()
        self.ground_patches.clear()
        self.rock_ridges.clear()
        self.road_points.clear()
        self.reeds.clear()

        m = MISSIONS[self.mission_idx]
        self.player_money = m["start_money"]
        self.enemy_money = m["start_money"]
        self.airstrike_cd = 15.0
        self.game_over = None
        self.placing_mode = None
        self.aiming_airstrike = False
        self.drag_start = None
        self.drag_current = None

        w, h = self.width, self.height
        self.oil_spots = [
            (self.x + w * 0.20, self.y + h * 0.24),
            (self.x + w * 0.80, self.y + h * 0.26),
            (self.x + w * 0.20, self.y + h * 0.74),
            (self.x + w * 0.80, self.y + h * 0.72),
        ]

        # Извилистая грунтовая дорога как в классическом Art of War
        self.road_points = [
            self.center_x, self.y + dp(56),
            self.center_x - w * 0.16, self.y + h * 0.26,
            self.x + w * 0.25, self.center_y - dp(25),
            self.x + w * 0.25, self.center_y + dp(25),
            self.center_x + w * 0.14, self.y + h * 0.72,
            self.center_x, self.top - dp(56),
        ]

        # Непроходимые скальные гряды и каменные пики (как на 1-м и 5-м скриншотах Art of War)
        self.rock_ridges = [
            (self.x + w * 0.14, self.y + h * 0.37, dp(38), dp(14)),
            (self.x + w * 0.86, self.y + h * 0.38, dp(38), dp(14)),
            (self.x + w * 0.15, self.y + h * 0.62, dp(36), dp(14)),
            (self.x + w * 0.85, self.y + h * 0.61, dp(36), dp(14)),
        ]

        for _ in range(52):
            px = random.uniform(self.x, self.right)
            py = random.uniform(self.y, self.top)
            pr = random.uniform(dp(18), dp(46))
            tone = random.choice([(0.10, 0.17, 0.09, 0.45), (0.18, 0.27, 0.13, 0.42), (0.24, 0.21, 0.14, 0.32)])
            self.ground_patches.append((px, py, pr, tone))

        if m["river"]:
            for _ in range(26):
                rx = random.uniform(self.x + dp(10), self.right - dp(10))
                if abs(rx - self.x - w * 0.25) < dp(36) or abs(rx - self.x - w * 0.75) < dp(36):
                    continue
                side = random.choice([-1, 1])
                ry = self.center_y + side * random.uniform(dp(20), dp(27))
                self.reeds.append((rx, ry, random.uniform(dp(6), dp(11))))

        # Густые рощи деревьев со стволами
        grove_centers = [
            (self.x + w * 0.36, self.y + h * 0.36),
            (self.x + w * 0.64, self.y + h * 0.38),
            (self.x + w * 0.38, self.y + h * 0.63),
            (self.x + w * 0.65, self.y + h * 0.64),
        ]
        for gx, gy in grove_centers:
            for _ in range(5):
                dx = gx + random.uniform(-dp(24), dp(24))
                dy = gy + random.uniform(-dp(20), dp(20))
                self.decor_props.append(("tree", dx, dy, random.uniform(dp(9), dp(13))))

        for _ in range(22):
            dx = random.uniform(self.x + dp(16), self.right - dp(16))
            dy = random.uniform(self.y + dp(105), self.top - dp(105))
            if abs(dx - self.center_x) < dp(44) or (m["river"] and abs(dy - self.center_y) < dp(42)):
                continue
            if dx < self.x + dp(110) and dy > self.top - dp(110):
                continue
            kind = "tree" if random.random() < 0.65 else "bush"
            rad = random.uniform(dp(9), dp(13)) if kind == "tree" else random.uniform(dp(5), dp(8))
            self.decor_props.append((kind, dx, dy, rad))

        # База игрока и врага (Командный центр, Казарма, Завод, Электростанция с градирнями)
        self.entities.append(Entity("player", "hq", self.center_x, self.y + dp(56), is_building=True, custom_hp=1350))
        self.entities.append(Entity("player", "barracks", self.center_x - dp(68), self.y + dp(50), is_building=True))
        self.entities.append(Entity("player", "factory", self.center_x + dp(68), self.y + dp(50), is_building=True))
        self.entities.append(Entity("player", "solar", self.center_x - dp(122), self.y + dp(46), is_building=True))

        self.entities.append(Entity("enemy", "hq", self.center_x, self.top - dp(56), is_building=True, custom_hp=m["enemy_hq_hp"]))
        self.entities.append(Entity("enemy", "barracks", self.center_x - dp(68), self.top - dp(50), is_building=True))
        self.entities.append(Entity("enemy", "factory", self.center_x + dp(68), self.top - dp(50), is_building=True))
        self.entities.append(Entity("enemy", "solar", self.center_x + dp(122), self.top - dp(46), is_building=True))

        self.entities.append(Entity("player", "light_tank", self.center_x + dp(55), self.y + dp(105)))
        self.entities.append(Entity("player", "infantry", self.center_x - dp(55), self.y + dp(105)))
        self.entities.append(Entity("player", "infantry", self.center_x - dp(32), self.y + dp(105)))
        self.entities.append(Entity("enemy", "light_tank", self.center_x, self.top - dp(115)))
        self.entities.append(Entity("enemy", "infantry", self.center_x - dp(40), self.top - dp(115)))

        turret_positions = [
            (self.center_x - dp(80), self.top - dp(110)),
            (self.center_x + dp(80), self.top - dp(110)),
            (self.x + w * 0.25, self.center_y + dp(55)),
            (self.x + w * 0.75, self.center_y + dp(55)),
            (self.center_x, self.top - dp(145)),
        ]
        for idx in range(min(m["enemy_turrets"], len(turret_positions))):
            tx, ty = turret_positions[idx]
            self.entities.append(Entity("enemy", "turret", tx, ty))
            
    def is_blocked_terrain(self, x, y):
        if MISSIONS[self.mission_idx]["river"]:
            if abs(y - self.center_y) < dp(20):
                b1 = self.x + self.width * 0.25
                b2 = self.x + self.width * 0.75
                if abs(x - b1) > dp(32) and abs(x - b2) > dp(32):
                    return True
        for rx, ry, rw, rh in self.rock_ridges:
            if abs(x - rx) < rw * 0.85 and abs(y - ry) < rh * 0.85:
                return True
        return False

    def get_building(self, team, kind):
        for e in self.entities:
            if e.team == team and e.is_building and e.kind == kind:
                return e
        return None

    def get_hq(self, team):
        return self.get_building(team, "hq")

    def spawn_unit(self, team, kind):
        if self.game_over:
            return False
        spec = UNIT_SPECS[kind]
        if team == "player":
            if self.player_money < spec["cost"]:
                return False
            hq = self.get_hq("player")
            if not hq:
                return False
            anchor = (self.get_building("player", "barracks") if kind == "infantry" else self.get_building("player", "factory")) or hq
            self.player_money -= spec["cost"]
            sx = max(self.x + dp(22), min(self.right - dp(22), anchor.x + random.uniform(-dp(24), dp(24))))
            u = Entity("player", kind, sx, anchor.y + dp(46))
            u.selected = True
            self.entities.append(u)
            self.sfx.play("click")
            return True
        else:
            if self.enemy_money < spec["cost"]:
                return False
            hq = self.get_hq("enemy")
            if not hq:
                return False
            anchor = (self.get_building("enemy", "barracks") if kind == "infantry" else self.get_building("enemy", "factory")) or hq
            self.enemy_money -= spec["cost"]
            sx = max(self.x + dp(22), min(self.right - dp(22), anchor.x + random.uniform(-dp(24), dp(24))))
            self.entities.append(Entity("enemy", kind, sx, anchor.y - dp(46)))
            return True

    def toggle_build_mode(self, mode):
        if self.game_over:
            return
        self.aiming_airstrike = False
        cost = UNIT_SPECS["turret"]["cost"] if mode == "turret" else 160
        if self.placing_mode == mode:
            self.placing_mode = None
        elif self.player_money >= cost:
            self.placing_mode = mode
            self.sfx.play("click")

    def toggle_airstrike(self):
        if self.game_over or self.airstrike_cd > 0:
            return
        self.placing_mode = None
        self.aiming_airstrike = not self.aiming_airstrike
        self.sfx.play("click")

    def trigger_airstrike(self, tx, ty):
        self.aiming_airstrike = False
        self.airstrike_cd = 45.0
        self.sfx.play("rocket")
        for _ in range(5):
            bx = tx + random.uniform(-dp(42), dp(42))
            by = ty + random.uniform(-dp(42), dp(42))
            self.explosions.append([bx, by, dp(38), 0.58])
            self.craters.append((bx, by, dp(14)))
            if len(self.craters) > 55:
                self.craters.pop(0)
            for other in list(self.entities):
                if other.team == "enemy" and math.hypot(other.x - bx, other.y - by) <= dp(48):
                    other.hp -= 130
                    if other.hp <= 0:
                        self.destroy_entity(other)
        self.sfx.play("boom")

    def destroy_entity(self, ent):
        if ent in self.entities:
            self.entities.remove(ent)
        if not ent.is_air and ent.kind != "infantry":
            self.wrecks.append([ent.x, ent.y, ent.angle, dp(ent.radius), 18.0])
            if len(self.wrecks) > 25:
                self.wrecks.pop(0)

    def build_oil_derrick(self):
        if self.game_over or self.player_money < 200:
            return False
        for ox, oy in self.oil_spots:
            if not any(math.hypot(e.x - ox, e.y - oy) < dp(28) for e in self.entities):
                self.player_money -= 200
                self.entities.append(Entity("player", "derrick", ox, oy, is_building=True))
                self.sfx.play("click")
                return True
        return False

    def select_all_player_units(self):
        self.placing_mode = None
        self.aiming_airstrike = False
        for e in self.entities:
            if e.team == "player" and not e.is_building and e.kind != "turret":
                e.selected = True
        self.sfx.play("click")

    def is_visible_to_player(self, x, y):
        return any(e.team == "player" and math.hypot(e.x - x, e.y - y) <= e.vision for e in self.entities)

    def on_touch_down(self, touch):
        if not self.collide_point(*touch.pos):
            return super().on_touch_down(touch)
        if self.game_over:
            self.next_mission() if "ПОБЕДА" in self.game_over else self.reset_battle()
            return True

        tx, ty = touch.x, touch.y
        if self.aiming_airstrike:
            self.trigger_airstrike(tx, ty)
            return True

        if self.placing_mode:
            is_turret = (self.placing_mode == "turret")
            cost = UNIT_SPECS["turret"]["cost"] if is_turret else 160
            if self.player_money >= cost and not self.is_blocked_terrain(tx, ty):
                if not any(math.hypot(e.x - tx, e.y - ty) < e.radius + dp(18) for e in self.entities):
                    self.player_money -= cost
                    px = max(self.x + dp(22), min(self.right - dp(22), tx))
                    py = max(self.y + dp(22), min(self.top - dp(22), ty))
                    if is_turret:
                        self.entities.append(Entity("player", "turret", px, py))
                    else:
                        self.entities.append(Entity("player", "solar", px, py, is_building=True))
                    self.placing_mode = None
                    self.sfx.play("click")
            else:
                self.placing_mode = None
            return True

        self.drag_start = (tx, ty)
        self.drag_current = (tx, ty)
        return True

    def on_touch_move(self, touch):
        if self.drag_start and self.collide_point(*touch.pos):
            self.drag_current = (touch.x, touch.y)
            return True
        return super().on_touch_move(touch)

    def on_touch_up(self, touch):
        if not self.drag_start:
            return super().on_touch_up(touch)
        sx, sy = self.drag_start
        ex, ey = touch.x, touch.y
        self.drag_start = None
        self.drag_current = None

        if math.hypot(ex - sx, ey - sy) > dp(18):
            min_x, max_x = min(sx, ex), max(sx, ex)
            min_y, max_y = min(sy, ey), max(sy, ey)
            found = [e for e in self.entities if e.team == "player" and not e.is_building and e.kind != "turret" and min_x <= e.x <= max_x and min_y <= e.y <= max_y]
            if found:
                for other in self.entities:
                    other.selected = False
                for u in found:
                    u.selected = True
                self.sfx.play("click")
            return True

        tx, ty = ex, ey
        clicked_enemy = next((e for e in self.entities if e.team == "enemy" and self.is_visible_to_player(e.x, e.y) and math.hypot(e.x - tx, e.y - ty) <= e.radius + dp(14)), None)
        if clicked_enemy:
            selected_units = [u for u in self.entities if u.team == "player" and u.selected and not u.is_building and u.kind != "turret"]
            if not selected_units:
                self.select_all_player_units()
                selected_units = [u for u in self.entities if u.team == "player" and u.selected and not u.is_building and u.kind != "turret"]
            for u in selected_units:
                u.attack_target = clicked_enemy
                u.has_move_order = False
            return True

        for e in self.entities:
            if e.team == "player" and not e.is_building and e.kind != "turret" and math.hypot(e.x - tx, e.y - ty) <= e.radius + dp(14):
                for other in self.entities:
                    other.selected = False
                e.selected = True
                self.sfx.play("click")
                return True

        selected_units = [u for u in self.entities if u.team == "player" and u.selected and not u.is_building and u.kind != "turret"]
        if selected_units:
            count = len(selected_units)
            for idx, u in enumerate(selected_units):
                angle = (2 * math.pi * idx) / max(1, count)
                spread = dp(18) if count > 1 else 0
                u.target_x = max(self.x + dp(20), min(self.right - dp(20), tx + math.cos(angle) * spread))
                u.target_y = max(self.y + dp(20), min(self.top - dp(20), ty + math.sin(angle) * spread))
                u.has_move_order = True
                u.attack_target = None
        return True
        
    def move_unit_smart(self, u, dest_x, dest_y, dt):
        dx = dest_x - u.x
        dy = dest_y - u.y
        dist = math.hypot(dx, dy)
        if dist <= dp(5):
            return True

        if not u.is_air and MISSIONS[self.mission_idx]["river"]:
            crossing_river = (u.y - self.center_y) * (dest_y - self.center_y) < 0 or abs(u.y - self.center_y) < dp(24)
            if crossing_river:
                b1 = self.x + self.width * 0.25
                b2 = self.x + self.width * 0.75
                bridge_x = b1 if abs(u.x - b1) < abs(u.x - b2) else b2
                if abs(u.x - bridge_x) > dp(22):
                    dx = bridge_x - u.x
                    dy = self.center_y - u.y
                    dist = math.hypot(dx, dy)

        base_ang = math.atan2(dy, dx)
        step = min(dist, u.speed * dt)
        moved = False
        for offset in (0.0, 0.55, -0.55, 1.1, -1.1):
            ang = base_ang + offset
            nx = u.x + math.cos(ang) * step
            ny = u.y + math.sin(ang) * step
            if u.is_air or not self.is_blocked_terrain(nx, ny):
                u.x = nx
                u.y = ny
                u.angle = math.degrees(ang)
                moved = True
                break

        if moved and not u.is_air and u.kind != "infantry":
            u.track_timer -= dt
            if u.track_timer <= 0:
                u.track_timer = 0.20
                self.tracks.append([u.x, u.y, u.angle, 5.5])
                if len(self.tracks) > 100:
                    self.tracks.pop(0)
                if random.random() < 0.45:
                    self.smoke_puffs.append([u.x, u.y, dp(3.0), 0.35])
        return False

    def get_income_rate(self, team):
        derricks = sum(1 for e in self.entities if e.team == team and e.kind == "derrick")
        solars = sum(1 for e in self.entities if e.team == team and e.kind == "solar")
        base = 14 if team == "player" else DIFFICULTIES[self.difficulty]["enemy_income"]
        return base + derricks * 15 + solars * 10

    def update(self, dt):
        if not self.initialized:
            return
        self.anim_phase = (self.anim_phase + dt * 4.0) % (2 * math.pi)
        if self.game_over:
            self.draw_scene()
            return

        if self.airstrike_cd > 0:
            self.airstrike_cd = max(0.0, self.airstrike_cd - dt)

        for e in self.entities:
            if e.team == "player":
                if not any(math.hypot(zx - e.x, zy - e.y) < dp(42) for zx, zy, _ in self.explored_zones):
                    self.explored_zones.append((e.x, e.y, e.vision))

        self.income_timer += dt
        if self.income_timer >= 1.0:
            self.income_timer = 0.0
            self.player_money += self.get_income_rate("player")
            self.enemy_money += self.get_income_rate("enemy")

            for team in ("player", "enemy"):
                hq = self.get_hq(team)
                fac = self.get_building(team, "factory")
                for u in self.entities:
                    if u.team == team and not u.is_building and u.kind != "turret" and u.hp < u.max_hp:
                        near_hq = hq and math.hypot(u.x - hq.x, u.y - hq.y) < dp(88)
                        near_fac = fac and math.hypot(u.x - fac.x, u.y - fac.y) < dp(75)
                        if near_hq or near_fac:
                            u.hp = min(u.max_hp, u.hp + max(6, int(u.max_hp * 0.08)))
                            u.repair_glow = 0.6

        self.ai_timer -= dt
        if self.ai_timer <= 0:
            lo, hi = DIFFICULTIES[self.difficulty]["ai_cd"]
            self.ai_timer = random.uniform(lo, hi)
            pool = ["infantry", "light_tank"]
            if self.mission_idx >= 1:
                pool.extend(["heavy_tank", "heli"])
            if self.mission_idx >= 2:
                pool.append("mlrs")
            self.spawn_unit("enemy", random.choice(pool))

        for e in list(self.entities):
            if e.cooldown > 0:
                e.cooldown = max(0.0, e.cooldown - dt)
            if e.muzzle_flash > 0:
                e.muzzle_flash = max(0.0, e.muzzle_flash - dt)
            if e.recoil > 0:
                e.recoil = max(0.0, e.recoil - dt * 18.0)
            if e.repair_glow > 0:
                e.repair_glow = max(0.0, e.repair_glow - dt)
            if e.kind == "heli":
                e.rotor_angle = (e.rotor_angle + dt * 950.0) % 360.0

            if e.hp < e.max_hp * 0.45:
                e.smoke_timer -= dt
                if e.smoke_timer <= 0:
                    e.smoke_timer = 0.24
                    self.smoke_puffs.append([e.x + random.uniform(-4, 4), e.y + random.uniform(-4, 4), dp(5.2), 0.78])

            if e.attack_target and e.attack_target not in self.entities:
                e.attack_target = None

            target = e.attack_target
            if not target and e.range > 0:
                best_d = e.range + dp(25)
                for other in self.entities:
                    if other.team != e.team:
                        d = math.hypot(other.x - e.x, other.y - e.y)
                        if d <= best_d:
                            best_d = d
                            target = other

            if target and e.range > 0:
                d = math.hypot(target.x - e.x, target.y - e.y)
                if d <= e.range:
                    e.angle = math.degrees(math.atan2(target.y - e.y, target.x - e.x))
                    if e.cooldown <= 0:
                        vet_mult = 1.0 + 0.25 * e.rank
                        e.cooldown = e.cd / (1.0 + 0.15 * e.rank)
                        e.muzzle_flash = 0.09
                        e.recoil = dp(4.5)
                        proj_kind = "bullet"
                        if e.kind in ("light_tank", "heavy_tank"):
                            proj_kind = "shell"
                            self.sfx.play("cannon")
                        elif e.kind in ("mlrs", "heli"):
                            proj_kind = "rocket"
                            self.sfx.play("rocket")
                        else:
                            self.sfx.play("mg")
                        self.projectiles.append({
                            "x": e.x, "y": e.y,
                            "tx": target.x, "ty": target.y,
                            "target": target, "shooter": e, "team": e.team,
                            "dmg": int(e.dmg * vet_mult), "splash": e.splash,
                            "speed": dp(340) if proj_kind == "bullet" else dp(260),
                            "kind": proj_kind,
                        })
                elif not e.is_building and e.kind != "turret":
                    self.move_unit_smart(e, target.x, target.y, dt)
            elif not e.is_building and e.kind != "turret":
                if e.has_move_order:
                    if self.move_unit_smart(e, e.target_x, e.target_y, dt):
                        e.has_move_order = False
                elif e.team == "enemy":
                    p_hq = self.get_hq("player")
                    if p_hq:
                        self.move_unit_smart(e, p_hq.x, p_hq.y, dt)

        for p in list(self.projectiles):
            if p["target"] in self.entities:
                p["tx"] = p["target"].x
                p["ty"] = p["target"].y
            dx = p["tx"] - p["x"]
            dy = p["ty"] - p["y"]
            dist = math.hypot(dx, dy)
            step = p["speed"] * dt
            if dist <= step:
                hx, hy = p["tx"], p["ty"]
                shooter = p.get("shooter")
                for _ in range(4):
                    ang = random.uniform(0, 2 * math.pi)
                    spd = random.uniform(dp(25), dp(65))
                    self.sparks.append([hx, hy, math.cos(ang) * spd, math.sin(ang) * spd, 0.22])
                if p["splash"] > 0:
                    self.explosions.append([hx, hy, dp(p["splash"]), 0.40])
                    self.sfx.play("boom")
                    if p["splash"] >= 30:
                        self.craters.append((hx, hy, dp(10)))
                        if len(self.craters) > 55:
                            self.craters.pop(0)
                    for other in list(self.entities):
                        if other.team != p["team"] and math.hypot(other.x - hx, other.y - hy) <= dp(p["splash"]):
                            other.hp -= p["dmg"]
                            if other.hp <= 0:
                                self.destroy_entity(other)
                                if shooter and shooter in self.entities:
                                    shooter.add_kill()
                else:
                    if p["target"] in self.entities:
                        p["target"].hp -= p["dmg"]
                        self.explosions.append([hx, hy, dp(10), 0.18])
                        if p["target"].hp <= 0:
                            self.explosions.append([hx, hy, dp(25), 0.40])
                            self.sfx.play("boom")
                            self.destroy_entity(p["target"])
                            if shooter and shooter in self.entities:
                                shooter.add_kill()
                self.projectiles.remove(p)
            else:
                p["x"] += (dx / max(1e-5, dist)) * step
                p["y"] += (dy / max(1e-5, dist)) * step
                if p["kind"] == "rocket" and random.random() < 0.70:
                    self.smoke_puffs.append([p["x"], p["y"], dp(2.8), 0.32])

        for wk in list(self.wrecks):
            wk[4] -= dt
            if wk[4] <= 0:
                self.wrecks.remove(wk)

        for sp_item in list(self.sparks):
            sp_item[0] += sp_item[2] * dt
            sp_item[1] += sp_item[3] * dt
            sp_item[4] -= dt
            if sp_item[4] <= 0:
                self.sparks.remove(sp_item)

        for tr in list(self.tracks):
            tr[3] -= dt
            if tr[3] <= 0:
                self.tracks.remove(tr)

        for ex in list(self.explosions):
            ex[3] -= dt
            if ex[3] <= 0:
                self.explosions.remove(ex)

        for sm in list(self.smoke_puffs):
            sm[1] += dp(12) * dt
            sm[2] += dp(7) * dt
            sm[3] -= dt
            if sm[3] <= 0:
                self.smoke_puffs.remove(sm)

        if not self.get_hq("enemy"):
            self.game_over = "ПОБЕДА! Нажмите для следующей миссии"
        elif not self.get_hq("player"):
            self.game_over = "ПОРАЖЕНИЕ! Нажмите для рестарта"

        self.draw_scene()
        if self.hud_callback:
            self.hud_callback()
            
    def draw_minimap(self):
        if not self.show_minimap:
            return
        mw, mh = dp(84), dp(94)
        mx, my = self.x + dp(8), self.top - mh - dp(8)
        Color(0.28, 0.30, 0.28, 1)
        Rectangle(pos=(mx - dp(3), my - dp(3)), size=(mw + dp(6), mh + dp(6)))
        Color(0.05, 0.08, 0.05, 0.92)
        Rectangle(pos=(mx, my), size=(mw, mh))
        Color(0.45, 0.85, 0.45, 0.90)
        Line(rectangle=(mx, my, mw, mh), width=1.4)

        if MISSIONS[self.mission_idx]["river"]:
            Color(0.15, 0.45, 0.75, 0.85)
            Rectangle(pos=(mx + 2, my + mh * 0.46), size=(mw - 4, mh * 0.08))

        sw = max(1.0, self.width)
        sh = max(1.0, self.height)
        for ox, oy in self.oil_spots:
            px = mx + ((ox - self.x) / sw) * mw
            py = my + ((oy - self.y) / sh) * mh
            Color(0.85, 0.70, 0.20, 0.9)
            Ellipse(pos=(px - 1.5, py - 1.5), size=(3, 3))

        for e in self.entities:
            if e.team == "enemy" and not self.is_visible_to_player(e.x, e.y):
                continue
            px = mx + ((e.x - self.x) / sw) * mw
            py = my + ((e.y - self.y) / sh) * mh
            sz = dp(4.2) if e.is_building else dp(2.6)
            Color(0.25, 0.75, 1.0, 1) if e.team == "player" else Color(1.0, 0.30, 0.25, 1)
            Rectangle(pos=(px - sz * 0.5, py - sz * 0.5), size=(sz, sz))

        rad_a = self.anim_phase * 0.9
        cx, cy = mx + mw * 0.5, my + mh * 0.5
        Color(0.25, 1.0, 0.35, 0.45)
        Line(points=[cx, cy, cx + math.cos(rad_a) * mw * 0.45, cy + math.sin(rad_a) * mh * 0.45], width=1.1)

    def draw_scene(self):
        self.canvas.clear()
        with self.canvas:
            Color(0.15, 0.24, 0.12, 1)
            Rectangle(pos=self.pos, size=self.size)

            for px, py, pr, tone in self.ground_patches:
                Color(*tone)
                Ellipse(pos=(px - pr, py - pr * 0.75), size=(pr * 2, pr * 1.5))

            Color(0.18, 0.27, 0.16, 0.25)
            step = dp(48)
            gx = self.x
            while gx < self.right:
                Line(points=[gx, self.y, gx, self.top], width=1)
                gx += step
            gy = self.y
            while gy < self.top:
                Line(points=[self.x, gy, self.right, gy], width=1)
                gy += step

            # Грунтовые площадки баз
            Color(0.32, 0.24, 0.15, 0.88)
            Rectangle(pos=(self.center_x - dp(146), self.y + dp(20)), size=(dp(292), dp(74)))
            Rectangle(pos=(self.center_x - dp(146), self.top - dp(94)), size=(dp(292), dp(74)))
            Color(0.22, 0.17, 0.11, 0.9)
            Line(rectangle=(self.center_x - dp(146), self.y + dp(20), dp(292), dp(74)), width=1.4)
            Line(rectangle=(self.center_x - dp(146), self.top - dp(94), dp(292), dp(74)), width=1.4)

            # Извилистая грунтовая дорога с двойной колеёй (как в классическом Art of War)
            if len(self.road_points) >= 4:
                Color(0.42, 0.35, 0.23, 0.85)
                Line(points=self.road_points, width=dp(13), cap="round", joint="round")
                Color(0.27, 0.21, 0.14, 0.92)
                Line(points=self.road_points, width=dp(9), cap="round", joint="round")
                Color(0.36, 0.29, 0.19, 0.85)
                Line(points=self.road_points, width=dp(2.5), cap="round", joint="round")

            # Непроходимые скальные гряды и каменные пики
            for rx, ry, rw, rh in self.rock_ridges:
                Color(0.08, 0.10, 0.08, 0.55)
                Ellipse(pos=(rx - rw * 0.95 + dp(3), ry - rh * 0.9 - dp(3)), size=(rw * 1.9, rh * 1.8))
                Color(0.28, 0.28, 0.26, 1)
                Ellipse(pos=(rx - rw * 0.9, ry - rh * 0.85), size=(rw * 1.8, rh * 1.7))
                Color(0.45, 0.44, 0.40, 0.95)
                Ellipse(pos=(rx - rw * 0.65, ry - rh * 0.5), size=(rw * 1.3, rh * 1.2))
                Color(0.62, 0.60, 0.54, 0.85)
                Ellipse(pos=(rx - rw * 0.35, ry - rh * 0.15), size=(rw * 0.7, rh * 0.85))
                Color(0.18, 0.18, 0.17, 0.8)
                Line(points=[rx - rw * 0.5, ry - rh * 0.2, rx, ry + rh * 0.5, rx + rw * 0.55, ry - rh * 0.1], width=1.4)

            for tx, ty, tang, tlife in self.tracks:
                Color(0.10, 0.14, 0.09, min(0.45, tlife * 0.11))
                PushMatrix()
                Rotate(angle=tang, origin=(tx, ty))
                Rectangle(pos=(tx - dp(4), ty - dp(6)), size=(dp(8), dp(2.2)))
                Rectangle(pos=(tx - dp(4), ty + dp(3.8)), size=(dp(8), dp(2.2)))
                PopMatrix()

            for cx, cy, cr in self.craters:
                Color(0.07, 0.07, 0.06, 0.75)
                Ellipse(pos=(cx - cr, cy - cr), size=(cr * 2, cr * 2))

            for wx, wy, wang, wr, wlife in self.wrecks:
                Color(0.14, 0.14, 0.14, min(0.85, wlife * 0.12))
                PushMatrix()
                Rotate(angle=wang, origin=(wx, wy))
                Rectangle(pos=(wx - wr * 0.8, wy - wr * 0.55), size=(wr * 1.6, wr * 1.1))
                Color(0.06, 0.06, 0.06, min(0.85, wlife * 0.12))
                Ellipse(pos=(wx - wr * 0.4, wy - wr * 0.4), size=(wr * 0.8, wr * 0.8))
                PopMatrix()

            pulse = 1.0 + 0.08 * math.sin(self.anim_phase * 1.5)
            for ox, oy in self.oil_spots:
                Color(0.04, 0.04, 0.06, 0.90)
                Ellipse(pos=(ox - dp(17) * pulse, oy - dp(11) * pulse), size=(dp(34) * pulse, dp(22) * pulse))
                Color(0.28, 0.24, 0.36, 0.50)
                Ellipse(pos=(ox - dp(9), oy - dp(5)), size=(dp(18), dp(10)))

            if MISSIONS[self.mission_idx]["river"]:
                ry = self.center_y - dp(20)
                Color(0.36, 0.29, 0.18, 1)
                Rectangle(pos=(self.x, ry - dp(5)), size=(self.width, dp(50)))
                Color(0.10, 0.36, 0.60, 1)
                Rectangle(pos=(self.x, ry), size=(self.width, dp(40)))
                Color(0.28, 0.58, 0.82, 0.55)
                wave_off = math.sin(self.anim_phase) * dp(7)
                Line(points=[self.x + wave_off, self.center_y + dp(6), self.right + wave_off, self.center_y + dp(6)], width=1.4)
                Line(points=[self.x - wave_off, self.center_y - dp(6), self.right - wave_off, self.center_y - dp(6)], width=1.4)

                for rx, ry_reed, rh in self.reeds:
                    Color(0.22, 0.42, 0.16, 0.9)
                    Line(points=[rx, ry_reed, rx - dp(2), ry_reed + rh], width=1.3)
                    Line(points=[rx + dp(2), ry_reed, rx + dp(4), ry_reed + rh * 0.85], width=1.3)

                for bx in (self.x + self.width * 0.25, self.x + self.width * 0.75):
                    Color(0.40, 0.31, 0.21, 1)
                    Rectangle(pos=(bx - dp(30), ry - dp(4)), size=(dp(60), dp(48)))
                    Color(0.20, 0.15, 0.10, 1)
                    Line(rectangle=(bx - dp(30), ry - dp(4), dp(60), dp(48)), width=1.6)
                    for plank in range(-22, 26, 8):
                        Line(points=[bx + dp(plank), ry - dp(3), bx + dp(plank), ry + dp(43)], width=1.0)

            for kind, dx, dy, rad in self.decor_props:
                if kind == "tree":
                    Color(0.05, 0.09, 0.05, 0.55)
                    Ellipse(pos=(dx - rad * 0.7 + dp(4), dy - rad * 0.9 - dp(2)), size=(rad * 1.6, rad * 1.1))
                    Color(0.34, 0.21, 0.11, 1)
                    Rectangle(pos=(dx - dp(2.2), dy - rad * 0.85), size=(dp(4.4), rad * 1.1))
                    Color(0.22, 0.13, 0.07, 1)
                    Line(points=[dx - dp(4), dy - rad * 0.85, dx + dp(4), dy - rad * 0.85], width=1.4)
                    cy_tree = dy + rad * 0.35
                    Color(0.07, 0.24, 0.09, 1)
                    Ellipse(pos=(dx - rad, cy_tree - rad * 0.85), size=(rad * 2.0, rad * 1.7))
                    Color(0.13, 0.36, 0.13, 0.95)
                    Ellipse(pos=(dx - rad * 0.78, cy_tree - rad * 0.62), size=(rad * 1.56, rad * 1.32))
                    Color(0.21, 0.48, 0.19, 0.85)
                    Ellipse(pos=(dx - rad * 0.45, cy_tree - rad * 0.32), size=(rad * 0.90, rad * 0.78))
                else:
                    Color(0.13, 0.32, 0.13, 0.92)
                    Ellipse(pos=(dx - rad, dy - rad * 0.8), size=(rad * 2, rad * 1.6))
                    Color(0.20, 0.43, 0.18, 0.85)
                    Ellipse(pos=(dx - rad * 0.5, dy - rad * 0.4), size=(rad, rad * 0.8))
                    
            for e in self.entities:
                if e.team == "enemy" and not self.is_visible_to_player(e.x, e.y):
                    continue

                r = dp(e.radius)
                is_p = (e.team == "player")
                base_col = (0.20, 0.56, 0.92, 1) if is_p else (0.88, 0.24, 0.21, 1)
                dark_col = (0.11, 0.30, 0.52, 1) if is_p else (0.52, 0.13, 0.11, 1)
                light_col = (0.45, 0.75, 1.0, 1) if is_p else (1.0, 0.50, 0.45, 1)

                # Жёлтые тактические уголки выделения (как в оригинальной Art of War!)
                if e.selected:
                    Color(1.0, 0.92, 0.20, 0.98)
                    sr = r + dp(5)
                    cl = dp(5)
                    for sx_m, sy_m in ((-1, -1), (1, -1), (-1, 1), (1, 1)):
                        cx_p, cy_p = e.x + sx_m * sr, e.y + sy_m * sr
                        Line(points=[cx_p - sx_m * cl, cy_p, cx_p, cy_p, cx_p, cy_p - sy_m * cl], width=1.7)
                    if e.has_move_order:
                        Color(1.0, 0.92, 0.20, 0.45)
                        Line(points=[e.x, e.y, e.target_x, e.target_y], width=1.1)

                if e.repair_glow > 0:
                    Color(0.2, 1.0, 0.45, e.repair_glow)
                    Line(circle=(e.x, e.y, r + dp(7)), width=2.0)

                shadow_off = dp(10) if e.is_air else dp(3)
                Color(0, 0, 0, 0.42)
                Ellipse(pos=(e.x - r + shadow_off, e.y - r - shadow_off), size=(r * 2, r * 2))

                if e.is_building:
                    if e.kind == "hq":
                        # Командный центр Art of War: серый восьмиугольный купол + переход + синяя башня с маяком
                        Color(0.42, 0.44, 0.45, 1)
                        Ellipse(pos=(e.x - r * 0.25, e.y - r * 0.78), size=(r * 1.45, r * 1.35))
                        Color(0.65, 0.67, 0.68, 1)
                        Ellipse(pos=(e.x - r * 0.05, e.y - r * 0.55), size=(r * 1.05, r * 0.95))
                        Color(0.22, 0.23, 0.24, 1)
                        Line(circle=(e.x + r * 0.48, e.y - r * 0.1, r * 0.52), width=1.4)
                        
                        # Переходный туннель
                        Color(0.52, 0.54, 0.56, 1)
                        Rectangle(pos=(e.x - r * 0.55, e.y - r * 0.22), size=(r * 0.85, r * 0.36))
                        # Обзорная башня слева
                        Color(0.48, 0.50, 0.52, 1)
                        Rectangle(pos=(e.x - r * 1.05, e.y - r * 0.85), size=(r * 0.75, r * 1.35))
                        Color(*base_col)
                        Rectangle(pos=(e.x - r * 0.98, e.y - r * 0.30), size=(r * 0.60, r * 0.55))
                        Color(0.25, 0.88, 0.95, 0.95)
                        Ellipse(pos=(e.x - r * 0.95, e.y + r * 0.25), size=(r * 0.55, r * 0.45))
                    elif e.kind == "barracks":
                        # Казарма Art of War: светло-серый корпус с рядами чёрных окон
                        Color(0.66, 0.68, 0.67, 1)
                        Rectangle(pos=(e.x - r * 1.05, e.y - r * 0.78), size=(r * 2.1, r * 1.56))
                        Color(0.32, 0.34, 0.33, 1)
                        Rectangle(pos=(e.x - r * 0.92, e.y + r * 0.15), size=(r * 1.84, r * 0.48))
                        Color(*base_col)
                        Rectangle(pos=(e.x - r * 1.05, e.y - r * 0.05), size=(r * 2.1, r * 0.18))
                        Color(0.10, 0.10, 0.10, 1)
                        for wx_i in (-0.75, -0.35, 0.05, 0.45):
                            Rectangle(pos=(e.x + r * wx_i, e.y - r * 0.55), size=(r * 0.25, r * 0.32))
                    elif e.kind == "factory":
                        # Военный завод Art of War: бункер с наклонным пандусом и воротами
                        Color(0.45, 0.43, 0.40, 1)
                        Rectangle(pos=(e.x - r * 1.05, e.y - r * 0.85), size=(r * 2.1, r * 1.7))
                        Color(0.60, 0.58, 0.54, 1)
                        Rectangle(pos=(e.x - r * 0.85, e.y - r * 0.35), size=(r * 1.7, r * 1.05))
                        Color(*base_col)
                        Rectangle(pos=(e.x - r * 0.85, e.y + r * 0.45), size=(r * 1.7, r * 0.25))
                        Color(0.12, 0.12, 0.12, 1)
                        Rectangle(pos=(e.x - r * 0.52, e.y - r * 0.85), size=(r * 1.04, r * 0.52))
                    elif e.kind == "solar":
                        # Электростанция Art of War: 2 конические градирни + синий реактор-сфера
                        Color(0.62, 0.64, 0.63, 1)
                        Rectangle(pos=(e.x - r * 1.08, e.y - r * 0.78), size=(r * 2.16, r * 1.45))
                        # Две градирни
                        for gx_off in (-0.58, -0.05):
                            Color(0.46, 0.48, 0.47, 1)
                            Ellipse(pos=(e.x + r * gx_off - r * 0.26, e.y - r * 0.25), size=(r * 0.52, r * 0.85))
                            Color(0.16, 0.17, 0.17, 1)
                            Ellipse(pos=(e.x + r * gx_off - r * 0.18, e.y + r * 0.32), size=(r * 0.36, r * 0.22))
                        # Синий энергетический купол-сфера справа
                        Color(0.15, 0.65, 0.95, 0.95)
                        Ellipse(pos=(e.x + r * 0.38, e.y - r * 0.55), size=(r * 0.62, r * 0.62))
                        Color(0.75, 0.95, 1.0, 0.85)
                        Ellipse(pos=(e.x + r * 0.48, e.y - r * 0.38), size=(r * 0.26, r * 0.26))
                    elif e.kind == "derrick":
                        Color(0.22, 0.22, 0.25, 1)
                        Rectangle(pos=(e.x - r * 0.85, e.y - r * 0.85), size=(r * 1.7, r * 1.7))
                        Color(*base_col)
                        Line(points=[e.x - r, e.y - r, e.x, e.y + r, e.x + r, e.y - r], width=2.2)
                        pump_y = e.y + math.sin(self.anim_phase * 2.0) * dp(5)
                        Color(0.95, 0.80, 0.25, 1)
                        Line(points=[e.x - dp(9), pump_y, e.x + dp(9), e.y * 2 - pump_y], width=2.6)
                else:
                    PushMatrix()
                    Rotate(angle=e.angle, origin=(e.x, e.y))
                    if e.kind == "infantry":
                        Color(*dark_col)
                        Ellipse(pos=(e.x - r * 0.7, e.y - r * 1.05), size=(r * 1.4, r * 2.1))
                        Color(*base_col)
                        Ellipse(pos=(e.x - r * 0.72, e.y - r * 0.72), size=(r * 1.44, r * 1.44))
                        Color(0.12, 0.12, 0.12, 1)
                        Line(points=[e.x, e.y + dp(2), e.x + r * 1.5, e.y + dp(2)], width=2.2)
                    elif e.kind in ("light_tank", "heavy_tank"):
                        Color(0.13, 0.14, 0.13, 1)
                        Rectangle(pos=(e.x - r * 1.08, e.y - r * 0.90), size=(r * 2.16, r * 0.36))
                        Rectangle(pos=(e.x - r * 1.08, e.y + r * 0.54), size=(r * 2.16, r * 0.36))
                        Color(*base_col)
                        Rectangle(pos=(e.x - r * 0.92, e.y - r * 0.66), size=(r * 1.84, r * 1.32))
                        Color(*light_col)
                        Rectangle(pos=(e.x - r * 0.75, e.y - r * 0.48), size=(r * 1.45, r * 0.96))
                        barrel_len = r * 1.50 - e.recoil
                        Color(0.18, 0.19, 0.18, 1)
                        Line(points=[e.x, e.y, e.x + barrel_len, e.y], width=3.4 if e.kind == "heavy_tank" else 2.4)
                        Color(*dark_col)
                        Ellipse(pos=(e.x - r * 0.56, e.y - r * 0.56), size=(r * 1.12, r * 1.12))
                    elif e.kind == "mlrs":
                        Color(*base_col)
                        Rectangle(pos=(e.x - r * 1.05, e.y - r * 0.72), size=(r * 2.1, r * 1.44))
                        Color(0.24, 0.26, 0.22, 1)
                        Rectangle(pos=(e.x - r * 0.90, e.y - r * 0.58), size=(r * 1.35, r * 1.16))
                        Color(0.85, 0.35, 0.15, 1)
                        for ry_off in (-0.35, 0.0, 0.35):
                            Line(points=[e.x - r * 0.8, e.y + r * ry_off, e.x + r * 0.35, e.y + r * ry_off], width=2.0)
                    elif e.kind == "turret":
                        Color(0.26, 0.28, 0.30, 1)
                        Ellipse(pos=(e.x - r, e.y - r), size=(r * 2, r * 2))
                        Color(*dark_col)
                        Ellipse(pos=(e.x - r * 0.75, e.y - r * 0.75), size=(r * 1.5, r * 1.5))
                        Color(0.18, 0.19, 0.20, 1)
                        Line(points=[e.x, e.y - dp(3), e.x + r * 1.35, e.y - dp(3)], width=2.2)
                        Line(points=[e.x, e.y + dp(3), e.x + r * 1.35, e.y + dp(3)], width=2.2)
                        Color(*base_col)
                        Ellipse(pos=(e.x - r * 0.52, e.y - r * 0.52), size=(r * 1.04, r * 1.04))
                    elif e.kind == "heli":
                        Color(*base_col)
                        Ellipse(pos=(e.x - r * 1.1, e.y - r * 0.45), size=(r * 2.0, r * 0.9))
                        Color(*light_col)
                        Ellipse(pos=(e.x + r * 0.15, e.y - r * 0.28), size=(r * 0.65, r * 0.56))
                        Color(*dark_col)
                        Line(points=[e.x - r * 1.55, e.y, e.x - r * 0.8, e.y], width=2.8)
                    PopMatrix()

                    if e.kind == "heli":
                        PushMatrix()
                        Rotate(angle=e.rotor_angle, origin=(e.x, e.y))
                        Color(0.88, 0.93, 0.98, 0.65)
                        Line(points=[e.x - r * 1.55, e.y, e.x + r * 1.55, e.y], width=1.7)
                        Line(points=[e.x, e.y - r * 1.55, e.x, e.y + r * 1.55], width=1.7)
                        PopMatrix()

                if e.muzzle_flash > 0:
                    Color(1.0, 0.92, 0.35, 0.92)
                    rad_ang = math.radians(e.angle)
                    fx = e.x + math.cos(rad_ang) * (r + dp(7))
                    fy = e.y + math.sin(rad_ang) * (r + dp(7))
                    Ellipse(pos=(fx - dp(4.5), fy - dp(4.5)), size=(dp(9), dp(9)))

                if e.hp < e.max_hp:
                    bw = r * 2.0
                    bh = dp(3.5)
                    ratio = max(0.0, e.hp / e.max_hp)
                    Color(0.1, 0.1, 0.1, 0.85)
                    Rectangle(pos=(e.x - r, e.y + r + dp(4)), size=(bw, bh))
                    Color(0.2, 0.9, 0.2, 1) if ratio > 0.45 else Color(0.95, 0.25, 0.2, 1)
                    Rectangle(pos=(e.x - r, e.y + r + dp(4)), size=(bw * ratio, bh))

                if e.rank > 0:
                    Color(1.0, 0.85, 0.15, 1)
                    for rk in range(e.rank):
                        sx_r = e.x - dp(4) * (e.rank - 1) + rk * dp(8)
                        sy_r = e.y + r + dp(10)
                        Ellipse(pos=(sx_r - dp(2.2), sy_r - dp(2.2)), size=(dp(4.4), dp(4.4)))

            for p in self.projectiles:
                if p["kind"] == "rocket":
                    Color(1.0, 0.55, 0.15, 1)
                    Ellipse(pos=(p["x"] - dp(3.5), p["y"] - dp(3.5)), size=(dp(7), dp(7)))
                elif p["kind"] == "shell":
                    Color(1.0, 0.90, 0.35, 1)
                    Ellipse(pos=(p["x"] - dp(2.8), p["y"] - dp(2.8)), size=(dp(5.6), dp(5.6)))
                else:
                    Color(1.0, 1.0, 0.75, 1)
                    Ellipse(pos=(p["x"] - dp(1.8), p["y"] - dp(1.8)), size=(dp(3.6), dp(3.6)))

            for sx_p, sy_p, _, _, slife in self.sparks:
                Color(1.0, 0.85, 0.25, min(1.0, slife * 4.5))
                Ellipse(pos=(sx_p - dp(1.6), sy_p - dp(1.6)), size=(dp(3.2), dp(3.2)))

            for sm in self.smoke_puffs:
                alpha = max(0.0, sm[3])
                Color(0.22, 0.22, 0.22, alpha * 0.65)
                Ellipse(pos=(sm[0] - sm[2], sm[1] - sm[2]), size=(sm[2] * 2, sm[2] * 2))

            for ex in self.explosions:
                alpha = max(0.0, ex[3] * 2.0)
                rad = ex[2] * (1.25 - ex[3])
                Color(1.0, 0.45, 0.10, min(1.0, alpha))
                Ellipse(pos=(ex[0] - rad, ex[1] - rad), size=(rad * 2, rad * 2))
                Color(1.0, 0.92, 0.35, min(1.0, alpha))
                Ellipse(pos=(ex[0] - rad * 0.5, ex[1] - rad * 0.5), size=(rad, rad))

            if self.drag_start and self.drag_current:
                sx, sy = self.drag_start
                cx, cy = self.drag_current
                Color(1.0, 0.92, 0.20, 0.9)
                Line(rectangle=(min(sx, cx), min(sy, cy), abs(cx - sx), abs(cy - sy)), width=1.5)

            if self.placing_mode:
                Color(0.2, 0.85, 1.0, 0.22)
                Rectangle(pos=self.pos, size=self.size)
            elif self.aiming_airstrike:
                Color(1.0, 0.25, 0.2, 0.22)
                Rectangle(pos=self.pos, size=self.size)

            self.draw_minimap()

class RTSGameApp(App):
    def build(self):
        self.title = "Art of War 8.0"
        self.sfx = SoundBank(os.path.join(self.user_data_dir, "sfx_cache"))

        root = BoxLayout(orientation="vertical", padding=(0, dp(32), 0, dp(48)))

        top_bar = BoxLayout(size_hint_y=None, height=dp(52), padding=(dp(6), dp(2)), spacing=dp(3))
        self.money_lbl = Label(text="$450", font_size=sp(12.5), bold=True, color=(1.0, 0.88, 0.22, 1), halign="left", valign="middle")
        self.money_lbl.bind(size=self.money_lbl.setter("text_size"))

        map_btn = Button(text="MAP", size_hint_x=None, width=dp(46), font_size=sp(10.5))
        map_btn.bind(on_release=lambda *_: self.field.toggle_minimap())
        miss_btn = Button(text="Миссия", size_hint_x=None, width=dp(58), font_size=sp(10.5))
        miss_btn.bind(on_release=lambda *_: self.field.next_mission())
        diff_btn = Button(text="Сложн.", size_hint_x=None, width=dp(56), font_size=sp(10.5))
        diff_btn.bind(on_release=self.on_diff)
        reset_btn = Button(text="Сброс", size_hint_x=None, width=dp(52), font_size=sp(10.5))
        reset_btn.bind(on_release=lambda *_: self.field.reset_battle())

        top_bar.add_widget(self.money_lbl)
        top_bar.add_widget(map_btn)
        top_bar.add_widget(miss_btn)
        top_bar.add_widget(diff_btn)
        top_bar.add_widget(reset_btn)
        root.add_widget(top_bar)

        self.field = BattleField(hud_callback=self.refresh_hud, sound_bank=self.sfx)
        root.add_widget(self.field)

        bottom_panel = BoxLayout(orientation="vertical", size_hint_y=None, height=dp(90), padding=dp(3), spacing=dp(3))
        row1 = BoxLayout(spacing=dp(3))
        row2 = BoxLayout(spacing=dp(3))

        for kind in ("infantry", "light_tank", "heavy_tank", "heli", "mlrs"):
            sp_info = UNIT_SPECS[kind]
            btn = Button(text=f"{sp_info['name']}\n${sp_info['cost']}", font_size=sp(10.5), halign="center")
            btn.bind(on_release=lambda _, k=kind: self.field.spawn_unit("player", k))
            row1.add_widget(btn)

        btn_turret = Button(text=f"Турель\n${UNIT_SPECS['turret']['cost']}", font_size=sp(10), halign="center")
        btn_turret.bind(on_release=lambda *_: self.field.toggle_build_mode("turret"))

        btn_solar = Button(text="Станция\n$160", font_size=sp(10), halign="center")
        btn_solar.bind(on_release=lambda *_: self.field.toggle_build_mode("solar"))

        btn_oil = Button(text="Вышка\n$200", font_size=sp(10), halign="center")
        btn_oil.bind(on_release=lambda *_: self.field.build_oil_derrick())

        self.btn_air = Button(text="Авиаудар\nГотов", font_size=sp(10), halign="center")
        self.btn_air.bind(on_release=lambda *_: self.field.toggle_airstrike())

        btn_all = Button(text="Вся\nармия", font_size=sp(10), halign="center")
        btn_all.bind(on_release=lambda *_: self.field.select_all_player_units())

        row2.add_widget(btn_turret)
        row2.add_widget(btn_solar)
        row2.add_widget(btn_oil)
        row2.add_widget(self.btn_air)
        row2.add_widget(btn_all)

        bottom_panel.add_widget(row1)
        bottom_panel.add_widget(row2)
        root.add_widget(bottom_panel)

        return root

    def on_diff(self, *_):
        self.field.cycle_difficulty()
        self.refresh_hud()

    def refresh_hud(self):
        m_name = MISSIONS[self.field.mission_idx]["name"]
        p_hq = self.field.get_hq("player")
        e_hq = self.field.get_hq("enemy")
        p_hp = int(p_hq.hp) if p_hq else 0
        e_hp = int(e_hq.hp) if e_hq else 0
        army_cnt = sum(1 for e in self.field.entities if e.team == "player" and not e.is_building and e.kind != "turret")
        inc = self.field.get_income_rate("player")

        if self.field.game_over:
            self.money_lbl.text = self.field.game_over
        elif self.field.placing_mode == "turret":
            self.money_lbl.text = "Нажмите на поле:\nпоставить ТУРЕЛЬ"
        elif self.field.placing_mode == "solar":
            self.money_lbl.text = "Нажмите на поле:\nпостроить СТАНЦИЮ"
        elif self.field.aiming_airstrike:
            self.money_lbl.text = "Нажмите на цель\nдля АВИАУДАРА!"
        else:
            self.money_lbl.text = f"${self.field.player_money} (+{inc}/с) | Армия: {army_cnt}\n{m_name} ({self.field.difficulty}) | Штаб: {p_hp}/{e_hp}"

        if self.field.airstrike_cd > 0:
            self.btn_air.text = f"Авиаудар\n{int(self.field.airstrike_cd)}с"
        else:
            self.btn_air.text = "Авиаудар\nГОТОВ"

if __name__ == "__main__":
    RTSGameApp().run()
    
