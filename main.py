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

Window.clearcolor = (0.10, 0.13, 0.10, 1)

UNIT_SPECS = {
    "infantry": {"name": "Пехота", "cost": 60, "hp": 55, "speed": 68, "range": 115, "dmg": 9, "cd": 0.65, "radius": 9, "vision": 155, "air": False, "splash": 0},
    "light_tank": {"name": "Л.Танк", "cost": 150, "hp": 165, "speed": 92, "range": 155, "dmg": 24, "cd": 1.15, "radius": 15, "vision": 185, "air": False, "splash": 0},
    "heavy_tank": {"name": "Т.Танк", "cost": 280, "hp": 350, "speed": 58, "range": 195, "dmg": 52, "cd": 1.70, "radius": 19, "vision": 180, "air": False, "splash": 18},
    "heli": {"name": "Вертолёт", "cost": 240, "hp": 145, "speed": 118, "range": 175, "dmg": 32, "cd": 0.95, "radius": 15, "vision": 230, "air": True, "splash": 14},
    "mlrs": {"name": "РСЗО", "cost": 320, "hp": 135, "speed": 54, "range": 265, "dmg": 65, "cd": 2.60, "radius": 16, "vision": 175, "air": False, "splash": 48},
    "turret": {"name": "Турель", "cost": 180, "hp": 280, "speed": 0, "range": 215, "dmg": 30, "cd": 0.90, "radius": 16, "vision": 225, "air": False, "splash": 0},
}

MISSIONS = [
    {"id": 1, "name": "1: Плацдарм", "river": False, "enemy_turrets": 1, "enemy_hq_hp": 1200, "start_money": 380},
    {"id": 2, "name": "2: Речной рубеж", "river": True, "enemy_turrets": 3, "enemy_hq_hp": 1500, "start_money": 450},
    {"id": 3, "name": "3: Цитадель", "river": True, "enemy_turrets": 5, "enemy_hq_hp": 2000, "start_money": 550},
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
        self.smoke_timer = 0.0
        self.is_air = False
        self.splash = 0

        if is_building:
            if kind == "hq":
                self.max_hp = custom_hp or 1200
                self.radius = 34
                self.range = 175
                self.dmg = 18
                self.cd = 1.2
                self.vision = 240
            elif kind == "derrick":
                self.max_hp = 450
                self.radius = 22
                self.range = 0
                self.dmg = 0
                self.cd = 0
                self.vision = 170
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
        class BattleField(Widget):
    def __init__(self, hud_callback, sound_bank, **kwargs):
        super().__init__(**kwargs)
        self.hud_callback = hud_callback
        self.sfx = sound_bank
        self.mission_idx = 0
        self.difficulty = "Средний"
        self.entities = []
        self.projectiles = []
        self.explosions = []
        self.craters = []
        self.smoke_puffs = []
        self.decor_props = []
        self.oil_spots = []
        self.explored_zones = []
        self.player_money = 380
        self.enemy_money = 380
        self.income_timer = 0.0
        self.ai_timer = 2.2
        self.airstrike_cd = 0.0
        self.anim_phase = 0.0
        self.placing_turret = False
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

    def reset_battle(self):
        self.initialized = True
        self.entities.clear()
        self.projectiles.clear()
        self.explosions.clear()
        self.craters.clear()
        self.smoke_puffs.clear()
        self.explored_zones.clear()
        self.decor_props.clear()

        m = MISSIONS[self.mission_idx]
        self.player_money = m["start_money"]
        self.enemy_money = m["start_money"]
        self.airstrike_cd = 15.0
        self.game_over = None
        self.placing_turret = False
        self.aiming_airstrike = False
        self.drag_start = None
        self.drag_current = None

        w, h = self.width, self.height
        self.oil_spots = [
            (self.x + w * 0.22, self.y + h * 0.22),
            (self.x + w * 0.78, self.y + h * 0.25),
            (self.x + w * 0.22, self.y + h * 0.76),
            (self.x + w * 0.78, self.y + h * 0.74),
        ]

        for _ in range(28):
            dx = random.uniform(self.x + dp(16), self.right - dp(16))
            dy = random.uniform(self.y + dp(95), self.top - dp(95))
            if abs(dx - self.center_x) < dp(35):
                continue
            if m["river"] and abs(dy - self.center_y) < dp(34):
                continue
            kind = "tree" if random.random() < 0.72 else "rock"
            rad = random.uniform(dp(8), dp(14)) if kind == "tree" else random.uniform(dp(5), dp(9))
            self.decor_props.append((kind, dx, dy, rad))

        self.entities.append(Entity("player", "hq", self.center_x, self.y + dp(60), is_building=True, custom_hp=1300))
        self.entities.append(Entity("enemy", "hq", self.center_x, self.top - dp(60), is_building=True, custom_hp=m["enemy_hq_hp"]))
        self.entities.append(Entity("player", "light_tank", self.center_x - dp(35), self.y + dp(125)))
        self.entities.append(Entity("player", "infantry", self.center_x + dp(15), self.y + dp(125)))
        self.entities.append(Entity("player", "infantry", self.center_x + dp(40), self.y + dp(125)))
        self.entities.append(Entity("enemy", "light_tank", self.center_x, self.top - dp(125)))
        self.entities.append(Entity("enemy", "infantry", self.center_x - dp(35), self.top - dp(125)))
        turret_positions = [
            (self.center_x - dp(75), self.top - dp(115)),
            (self.center_x + dp(75), self.top - dp(115)),
            (self.x + w * 0.25, self.center_y + dp(55)),
            (self.x + w * 0.75, self.center_y + dp(55)),
            (self.center_x, self.top - dp(145)),
        ]
        for idx in range(min(m["enemy_turrets"], len(turret_positions))):
            tx, ty = turret_positions[idx]
            self.entities.append(Entity("enemy", "turret", tx, ty))

    def is_blocked_by_river(self, x, y):
        if not MISSIONS[self.mission_idx]["river"]:
            return False
        if abs(y - self.center_y) < dp(20):
            b1 = self.x + self.width * 0.25
            b2 = self.x + self.width * 0.75
            if abs(x - b1) <= dp(32) or abs(x - b2) <= dp(32):
                return False
            return True
        return False

    def spawn_unit(self, team, kind):
        if self.game_over:
            return False
        spec = UNIT_SPECS[kind]
        if team == "player":
            if self.player_money < spec["cost"]:
                return False
            self.player_money -= spec["cost"]
            hq = self.get_hq("player")
            if not hq:
                return False
            sx = max(self.x + dp(25), min(self.right - dp(25), hq.x + random.uniform(-dp(55), dp(55))))
            u = Entity("player", kind, sx, hq.y + dp(54))
            u.selected = True
            self.entities.append(u)
            self.sfx.play("click")
            return True
        else:
            if self.enemy_money < spec["cost"]:
                return False
            self.enemy_money -= spec["cost"]
            hq = self.get_hq("enemy")
            if not hq:
                return False
            sx = max(self.x + dp(25), min(self.right - dp(25), hq.x + random.uniform(-dp(55), dp(55))))
            self.entities.append(Entity("enemy", kind, sx, hq.y - dp(54)))
            return True

    def toggle_turret_placement(self):
        if self.game_over:
            return
        self.aiming_airstrike = False
        if self.placing_turret:
            self.placing_turret = False
        elif self.player_money >= UNIT_SPECS["turret"]["cost"]:
            self.placing_turret = True
            self.sfx.play("click")

    def toggle_airstrike(self):
        if self.game_over or self.airstrike_cd > 0:
            return
        self.placing_turret = False
        self.aiming_airstrike = not self.aiming_airstrike
        self.sfx.play("click")

    def trigger_airstrike(self, tx, ty):
        self.aiming_airstrike = False
        self.airstrike_cd = 45.0
        self.sfx.play("rocket")
        for _ in range(5):
            bx = tx + random.uniform(-dp(42), dp(42))
            by = ty + random.uniform(-dp(42), dp(42))
            self.explosions.append([bx, by, dp(34), 0.55])
            self.craters.append((bx, by, dp(14)))
            if len(self.craters) > 45:
                self.craters.pop(0)
            for other in list(self.entities):
                if other.team == "enemy" and math.hypot(other.x - bx, other.y - by) <= dp(48):
                    other.hp -= 130
                    if other.hp <= 0 and other in self.entities:
                        self.entities.remove(other)
        self.sfx.play("boom")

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
        self.placing_turret = False
        self.aiming_airstrike = False
        for e in self.entities:
            if e.team == "player" and not e.is_building and e.kind != "turret":
                e.selected = True
        self.sfx.play("click")

    def get_hq(self, team):
        for e in self.entities:
            if e.team == team and e.is_building and e.kind == "hq":
                return e
        return None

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

        if self.placing_turret:
            cost = UNIT_SPECS["turret"]["cost"]
            if self.player_money >= cost and not self.is_blocked_by_river(tx, ty):
                if not any(math.hypot(e.x - tx, e.y - ty) < e.radius + dp(18) for e in self.entities):
                    self.player_money -= cost
                    px = max(self.x + dp(22), min(self.right - dp(22), tx))
                    py = max(self.y + dp(22), min(self.top - dp(22), ty))
                    self.entities.append(Entity("player", "turret", px, py))
                    self.placing_turret = False
                    self.sfx.play("click")
            else:
                self.placing_turret = False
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

        u.angle = math.degrees(math.atan2(dy, dx))
        step = min(dist, u.speed * dt)
        nx = u.x + (dx / max(1e-5, dist)) * step
        ny = u.y + (dy / max(1e-5, dist)) * step
        if u.is_air or not self.is_blocked_by_river(nx, ny):
            u.x = nx
            u.y = ny
        return False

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
                if not any(math.hypot(zx - e.x, zy - e.y) < dp(45) for zx, zy, _ in self.explored_zones):
                    self.explored_zones.append((e.x, e.y, e.vision))

        self.income_timer += dt
        if self.income_timer >= 1.0:
            self.income_timer = 0.0
            p_derricks = sum(1 for e in self.entities if e.team == "player" and e.kind == "derrick")
            e_derricks = sum(1 for e in self.entities if e.team == "enemy" and e.kind == "derrick")
            self.player_money += 16 + p_derricks * 14
            self.enemy_money += DIFFICULTIES[self.difficulty]["enemy_income"] + e_derricks * 14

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
            if e.kind == "heli":
                e.rotor_angle = (e.rotor_angle + dt * 950.0) % 360.0

            if e.hp < e.max_hp * 0.45:
                e.smoke_timer -= dt
                if e.smoke_timer <= 0:
                    e.smoke_timer = 0.25
                    self.smoke_puffs.append([e.x + random.uniform(-4, 4), e.y + random.uniform(-4, 4), dp(5), 0.7])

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
                        e.cooldown = e.cd
                        e.muzzle_flash = 0.08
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
                            "target": target, "team": e.team,
                            "dmg": e.dmg, "splash": e.splash,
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
                if p["splash"] > 0:
                    self.explosions.append([hx, hy, dp(p["splash"]), 0.35])
                    self.sfx.play("boom")
                    if p["splash"] >= 30:
                        self.craters.append((hx, hy, dp(10)))
                        if len(self.craters) > 45:
                            self.craters.pop(0)
                    for other in list(self.entities):
                        if other.team != p["team"] and math.hypot(other.x - hx, other.y - hy) <= dp(p["splash"]):
                            other.hp -= p["dmg"]
                            if other.hp <= 0 and other in self.entities:
                                self.entities.remove(other)
                else:
                    if p["target"] in self.entities:
                        p["target"].hp -= p["dmg"]
                        if p["target"].hp <= 0 and p["target"] in self.entities:
                            self.explosions.append([hx, hy, dp(22), 0.35])
                            self.sfx.play("boom")
                            self.entities.remove(p["target"])
                self.projectiles.remove(p)
            else:
                p["x"] += (dx / max(1e-5, dist)) * step
                p["y"] += (dy / max(1e-5, dist)) * step

        for ex in list(self.explosions):
            ex[3] -= dt
            if ex[3] <= 0:
                self.explosions.remove(ex)

        for sm in list(self.smoke_puffs):
            sm[1] += dp(14) * dt
            sm[2] += dp(8) * dt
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
                def draw_scene(self):
        self.canvas.clear()
        with self.canvas:
            # Трава и тактическая сетка
            Color(0.14, 0.21, 0.14, 1)
            Rectangle(pos=self.pos, size=self.size)

            Color(0.18, 0.26, 0.18, 0.45)
            step = dp(48)
            gx = self.x
            while gx < self.right:
                Line(points=[gx, self.y, gx, self.top], width=1)
                gx += step
            gy = self.y
            while gy < self.top:
                Line(points=[self.x, gy, self.right, gy], width=1)
                gy += step

            # Воронки от взрывов
            for cx, cy, cr in self.craters:
                Color(0.08, 0.08, 0.07, 0.65)
                Ellipse(pos=(cx - cr, cy - cr), size=(cr * 2, cr * 2))

            # Нефтяные пятна
            for ox, oy in self.oil_spots:
                Color(0.05, 0.05, 0.07, 0.85)
                Ellipse(pos=(ox - dp(16), oy - dp(11)), size=(dp(32), dp(22)))
                Color(0.25, 0.22, 0.30, 0.45)
                Ellipse(pos=(ox - dp(10), oy - dp(6)), size=(dp(20), dp(12)))

            # Река и мосты
            if MISSIONS[self.mission_idx]["river"]:
                ry = self.center_y - dp(20)
                Color(0.11, 0.32, 0.52, 1)
                Rectangle(pos=(self.x, ry), size=(self.width, dp(40)))
                Color(0.22, 0.48, 0.68, 0.5)
                wave_off = math.sin(self.anim_phase) * dp(6)
                Line(points=[self.x + wave_off, self.center_y, self.right + wave_off, self.center_y], width=1.4)

                for bx in (self.x + self.width * 0.25, self.x + self.width * 0.75):
                    Color(0.36, 0.28, 0.20, 1)
                    Rectangle(pos=(bx - dp(30), ry - dp(3)), size=(dp(60), dp(46)))
                    Color(0.22, 0.17, 0.12, 1)
                    Line(rectangle=(bx - dp(30), ry - dp(3), dp(60), dp(46)), width=1.5)

            # Деревья и валуны
            for kind, dx, dy, rad in self.decor_props:
                if kind == "tree":
                    Color(0.07, 0.12, 0.07, 0.55)
                    Ellipse(pos=(dx - rad + dp(2), dy - rad - dp(2)), size=(rad * 2, rad * 2))
                    Color(0.11, 0.34, 0.13, 1)
                    Ellipse(pos=(dx - rad, dy - rad), size=(rad * 2, rad * 2))
                    Color(0.18, 0.44, 0.19, 0.8)
                    Ellipse(pos=(dx - rad * 0.55, dy - rad * 0.45), size=(rad * 1.1, rad * 1.1))
                else:
                    Color(0.34, 0.35, 0.36, 1)
                    Ellipse(pos=(dx - rad, dy - rad * 0.8), size=(rad * 2, rad * 1.6))

            # Юниты и здания
            for e in self.entities:
                if e.team == "enemy" and not self.is_visible_to_player(e.x, e.y):
                    continue

                r = dp(e.radius)
                is_p = (e.team == "player")
                base_col = (0.20, 0.55, 0.90, 1) if is_p else (0.88, 0.25, 0.22, 1)
                dark_col = (0.12, 0.32, 0.55, 1) if is_p else (0.55, 0.14, 0.12, 1)

                # Подсветка выделения и радиуса
                if e.selected:
                    Color(0.2, 1.0, 0.3, 0.85)
                    Line(circle=(e.x, e.y, r + dp(5)), width=1.6)
                    if e.has_move_order:
                        Color(0.2, 1.0, 0.3, 0.45)
                        Line(points=[e.x, e.y, e.target_x, e.target_y], width=1.1)

                # Тень
                shadow_off = dp(9) if e.is_air else dp(2.5)
                Color(0, 0, 0, 0.38)
                Ellipse(pos=(e.x - r + shadow_off, e.y - r - shadow_off), size=(r * 2, r * 2))

                if e.is_building:
                    if e.kind == "hq":
                        Color(*dark_col)
                        Rectangle(pos=(e.x - r, e.y - r), size=(r * 2, r * 2))
                        Color(*base_col)
                        Rectangle(pos=(e.x - r * 0.78, e.y - r * 0.78), size=(r * 1.56, r * 1.56))
                        Color(0.95, 0.85, 0.25, 1)
                        Ellipse(pos=(e.x - dp(7), e.y - dp(7)), size=(dp(14), dp(14)))
                    elif e.kind == "derrick":
                        Color(0.25, 0.25, 0.28, 1)
                        Rectangle(pos=(e.x - r * 0.8, e.y - r * 0.8), size=(r * 1.6, r * 1.6))
                        Color(*base_col)
                        Line(points=[e.x - r, e.y - r, e.x, e.y + r, e.x + r, e.y - r], width=2.2)
                else:
                    PushMatrix()
                    Rotate(angle=e.angle, origin=(e.x, e.y))
                    if e.kind == "infantry":
                        Color(*base_col)
                        Ellipse(pos=(e.x - r, e.y - r), size=(r * 2, r * 2))
                        Color(0.15, 0.15, 0.15, 1)
                        Line(points=[e.x, e.y, e.x + r * 1.4, e.y], width=2.0)
                    elif e.kind in ("light_tank", "heavy_tank"):
                        Color(0.15, 0.16, 0.15, 1)
                        Rectangle(pos=(e.x - r * 1.05, e.y - r * 0.88), size=(r * 2.1, r * 0.35))
                        Rectangle(pos=(e.x - r * 1.05, e.y + r * 0.53), size=(r * 2.1, r * 0.35))
                        Color(*base_col)
                        Rectangle(pos=(e.x - r * 0.9, e.y - r * 0.65), size=(r * 1.8, r * 1.3))
                        Color(*dark_col)
                        Ellipse(pos=(e.x - r * 0.55, e.y - r * 0.55), size=(r * 1.1, r * 1.1))
                        Line(points=[e.x, e.y, e.x + r * 1.45, e.y], width=3.0 if e.kind == "heavy_tank" else 2.2)
                    elif e.kind == "mlrs":
                        Color(*base_col)
                        Rectangle(pos=(e.x - r, e.y - r * 0.7), size=(r * 2.0, r * 1.4))
                        Color(0.28, 0.30, 0.25, 1)
                        Rectangle(pos=(e.x - r * 0.85, e.y - r * 0.55), size=(r * 1.3, r * 1.1))
                    elif e.kind == "turret":
                        Color(0.28, 0.30, 0.32, 1)
                        Ellipse(pos=(e.x - r, e.y - r), size=(r * 2, r * 2))
                        Color(*base_col)
                        Ellipse(pos=(e.x - r * 0.65, e.y - r * 0.65), size=(r * 1.3, r * 1.3))
                        Line(points=[e.x, e.y, e.x + r * 1.35, e.y], width=2.8)
                    elif e.kind == "heli":
                        Color(*base_col)
                        Ellipse(pos=(e.x - r * 1.1, e.y - r * 0.45), size=(r * 2.0, r * 0.9))
                        Line(points=[e.x - r * 1.5, e.y, e.x - r * 0.8, e.y], width=2.5)
                    PopMatrix()

                    if e.kind == "heli":
                        PushMatrix()
                        Rotate(angle=e.rotor_angle, origin=(e.x, e.y))
                        Color(0.85, 0.90, 0.95, 0.65)
                        Line(points=[e.x - r * 1.5, e.y, e.x + r * 1.5, e.y], width=1.6)
                        Line(points=[e.x, e.y - r * 1.5, e.x, e.y + r * 1.5], width=1.6)
                        PopMatrix()

                if e.muzzle_flash > 0:
                    Color(1.0, 0.92, 0.35, 0.9)
                    rad_ang = math.radians(e.angle)
                    fx = e.x + math.cos(rad_ang) * (r + dp(6))
                    fy = e.y + math.sin(rad_ang) * (r + dp(6))
                    Ellipse(pos=(fx - dp(4), fy - dp(4)), size=(dp(8), dp(8)))

                # Полоска здоровья
                if e.hp < e.max_hp:
                    bw = r * 2.0
                    bh = dp(3.5)
                    ratio = max(0.0, e.hp / e.max_hp)
                    Color(0.1, 0.1, 0.1, 0.85)
                    Rectangle(pos=(e.x - r, e.y + r + dp(4)), size=(bw, bh))
                    Color(0.2, 0.9, 0.2, 1) if ratio > 0.45 else Color(0.95, 0.25, 0.2, 1)
                    Rectangle(pos=(e.x - r, e.y + r + dp(4)), size=(bw * ratio, bh))

            # Снаряды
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

            # Дым и взрывы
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

            # Рамка выделения пальцем
            if self.drag_start and self.drag_current:
                sx, sy = self.drag_start
                cx, cy = self.drag_current
                Color(0.25, 1.0, 0.35, 0.9)
                Line(rectangle=(min(sx, cx), min(sy, cy), abs(cx - sx), abs(cy - sy)), width=1.5)

            # Подсказка режимов турели / авиаудара
            if self.placing_turret:
                Color(0.2, 0.85, 1.0, 0.22)
                Rectangle(pos=self.pos, size=self.size)
            elif self.aiming_airstrike:
                Color(1.0, 0.25, 0.2, 0.22)
                Rectangle(pos=self.pos, size=self.size)


class RTSGameApp(App):
    def build(self):
        self.title = "Mini RTS"
        self.sfx = SoundBank(os.path.join(self.user_data_dir, "sfx_cache"))

        root = BoxLayout(orientation="vertical")

        # Верхняя панель статуса
        top_bar = BoxLayout(size_hint_y=None, height=dp(38), padding=(dp(6), dp(2)), spacing=dp(4))
        self.status_lbl = Label(text="Загрузка...", font_size=sp(12), halign="left", valign="middle")
        self.status_lbl.bind(size=self.status_lbl.setter("text_size"))

        diff_btn = Button(text="Сложность", size_hint_x=None, width=dp(88), font_size=sp(11))
        diff_btn.bind(on_release=self.on_diff)
        reset_btn = Button(text="Рестарт", size_hint_x=None, width=dp(72), font_size=sp(11))
        reset_btn.bind(on_release=lambda *_: self.field.reset_battle())

        top_bar.add_widget(self.status_lbl)
        top_bar.add_widget(diff_btn)
        top_bar.add_widget(reset_btn)
        root.add_widget(top_bar)

        # Игровое поле
        self.field = BattleField(hud_callback=self.refresh_hud, sound_bank=self.sfx)
        root.add_widget(self.field)

        # Нижняя панель строительства и приказов (2 ряда кнопок)
        bottom_panel = BoxLayout(orientation="vertical", size_hint_y=None, height=dp(86), padding=dp(3), spacing=dp(3))
        row1 = BoxLayout(spacing=dp(3))
        row2 = BoxLayout(spacing=dp(3))

        for kind in ("infantry", "light_tank", "heavy_tank", "heli", "mlrs"):
            sp_info = UNIT_SPECS[kind]
            btn = Button(text=f"{sp_info['name']}\n${sp_info['cost']}", font_size=sp(10.5), halign="center")
            btn.bind(on_release=lambda _, k=kind: self.field.spawn_unit("player", k))
            row1.add_widget(btn)

        btn_turret = Button(text=f"Турель\n${UNIT_SPECS['turret']['cost']}", font_size=sp(10.5), halign="center")
        btn_turret.bind(on_release=lambda *_: self.field.toggle_turret_placement())

        btn_oil = Button(text="Вышка\n$200", font_size=sp(10.5), halign="center")
        btn_oil.bind(on_release=lambda *_: self.field.build_oil_derrick())

        self.btn_air = Button(text="Авиаудар\nГотов", font_size=sp(10.5), halign="center")
        self.btn_air.bind(on_release=lambda *_: self.field.toggle_airstrike())

        btn_all = Button(text="Вся\nармия", font_size=sp(10.5), halign="center")
        btn_all.bind(on_release=lambda *_: self.field.select_all_player_units())

        row2.add_widget(btn_turret)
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

        if self.field.game_over:
            self.status_lbl.text = self.field.game_over
        elif self.field.placing_turret:
            self.status_lbl.text = "Нажмите на поле, чтобы поставить турель"
        elif self.field.aiming_airstrike:
            self.status_lbl.text = "Нажмите на цель для АВИАУДАРА!"
        else:
            self.status_lbl.text = f"${self.field.player_money} | {m_name} ({self.field.difficulty}) | Штаб: {p_hp} / Враг: {e_hp}"

        if self.field.airstrike_cd > 0:
            self.btn_air.text = f"Авиаудар\n{int(self.field.airstrike_cd)}с"
        else:
            self.btn_air.text = "Авиаудар\nГОТОВ"


if __name__ == "__main__":
    RTSGameApp().run()
    
