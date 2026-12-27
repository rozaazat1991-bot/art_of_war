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
from kivy.utils import platform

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
            self._gen_wav(os.path.join(cache_dir, "mg.wav"), 0.09, kind="mg")
            self._gen_wav(os.path.join(cache_dir, "cannon.wav"), 0.22, kind="cannon")
            self._gen_wav(os.path.join(cache_dir, "boom.wav"), 0.42, kind="boom")
            self._gen_wav(os.path.join(cache_dir, "rocket.wav"), 0.28, kind="rocket")
            self._gen_wav(os.path.join(cache_dir, "click.wav"), 0.06, kind="click")
            for k in ("mg", "cannon", "boom", "rocket", "click"):
                s = SoundLoader.load(os.path.join(cache_dir, f"{k}.wav"))
                if s:
                    s.volume = 0.45 if k in ("mg", "click") else 0.70
                    self.sounds[k] = s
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

        # Генерация деревьев и валунов по краям карты для реалистичного ландшафта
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
            self.income_timer -= 1.0
            p_derricks = sum(1 for e in self.entities if e.team == "player" and e.is_building and e.kind == "derrick")
            e_derricks = sum(1 for e in self.entities if e.team == "enemy" and e.is_building and e.kind == "derrick")
            self.player_money += 18 + p_derricks * 24
            self.enemy_money += DIFFICULTIES[self.difficulty]["enemy_income"] + e_derricks * 22

        self.ai_timer -= dt
        if self.ai_timer <= 0:
            cd_min, cd_max = DIFFICULTIES[self.difficulty]["ai_cd"]
            self.ai_timer = random.uniform(cd_min, cd_max)
            self.spawn_unit("enemy", random.choice(["infantry", "light_tank", "heavy_tank", "heli", "mlrs"]))
            for e in self.entities:
                if e.team == "enemy" and not e.is_building and not e.has_move_order:
                    p_hq = self.get_hq("player")
                    if p_hq:
                        e.target_x = p_hq.x + random.uniform(-dp(55), dp(55))
                        e.target_y = p_hq.y + dp(60)
                        e.has_move_order = True

        for e in list(self.entities):
            if e.kind == "heli":
                e.rotor_angle = (e.rotor_angle + 980 * dt) % 360
            if e.cooldown > 0:
                e.cooldown -= dt
            if e.muzzle_flash > 0:
                e.muzzle_flash -= dt
            if e.hp < e.max_hp * 0.55 and not e.is_building:
                e.smoke_timer -= dt
                if e.smoke_timer <= 0:
                    e.smoke_timer = 0.25
                    self.smoke_puffs.append([e.x, e.y, dp(6), 0.7])

            if e.attack_target and e.attack_target not in self.entities:
                e.attack_target = None

            if e.range > 0 and not e.attack_target:
                nearest = None
                best_d = e.range * 1.25
                for other in self.entities:
                    if other.team != e.team:
                        d = math.hypot(other.x - e.x, other.y - e.y)
                        if d <= best_d:
                            best_d = d
                            nearest = other
                if nearest:
                    e.attack_target = nearest

            if e.attack_target:
                dx = e.attack_target.x - e.x
                dy = e.attack_target.y - e.y
                dist = math.hypot(dx, dy)
                e.angle = math.degrees(math.atan2(dy, dx))
                if dist <= e.range:
                    if e.cooldown <= 0:
                        e.cooldown = e.cd
                        e.muzzle_flash = 0.12
                        tx, ty = e.attack_target.x, e.attack_target.y
                        self.projectiles.append([e.x, e.y, tx, ty, 0.16, e.team, e.kind])
                        if self.is_visible_to_player(e.x, e.y):
                            if e.kind == "mlrs":
                                self.sfx.play("rocket")
                            elif e.kind in ("light_tank", "heavy_tank"):
                                self.sfx.play("cannon")
                            else:
                                self.sfx.play("mg")
                        if e.splash > 0:
                            self.explosions.append([tx, ty, e.splash, 0.3])
                            for victim in list(self.entities):
                                if victim.team != e.team and math.hypot(victim.x - tx, victim.y - ty) <= e.splash:
                                    victim.hp -= e.dmg
                                    if victim.hp <= 0:
                                        self.destroy_entity(victim)
                        else:
                            e.attack_target.hp -= e.dmg
                            if e.attack_target.hp <= 0:
                                self.destroy_entity(e.attack_target)
                        if e.attack_target not in self.entities:
                            e.attack_target = None
                elif not e.is_building and e.speed > 0:
                    self.move_unit_smart(e, e.attack_target.x, e.attack_target.y, dt)
            elif not e.is_building and e.has_move_order and e.speed > 0:
                if self.move_unit_smart(e, e.target_x, e.target_y, dt):
                    e.has_move_order = False

        units = [u for u in self.entities if not u.is_building and u.speed > 0 and not u.is_air]
        for i in range(len(units)):
            for j in range(i + 1, len(units)):
                u1, u2 = units[i], units[j]
                dx, dy = u2.x - u1.x, u2.y - u1.y
                d = math.hypot(dx, dy)
                min_d = u1.radius + u2.radius + dp(3)
                if 0 < d < min_d:
                    push = (min_d - d) * 0.5
                    nx, ny = dx / d, dy / d
                    if not self.is_blocked_by_river(u1.x - nx * push, u1.y - ny * push):
                        u1.x -= nx * push
                        u1.y -= ny * push
                    if not self.is_blocked_by_river(u2.x + nx * push, u2.y + ny * push):
                        u2.x += nx * push
                        u2.y += ny * push

        for p in list(self.projectiles):
            p[4] -= dt
            if p[4] <= 0:
                self.projectiles.remove(p)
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
            m_name = MISSIONS[self.mission_idx]["name"]
            self.game_over = f"ПОБЕДА в миссии «{m_name}»!\nНажмите на экран для следующей миссии."
        elif not self.get_hq("player"):
            self.game_over = "ПОРАЖЕНИЕ! Ваш штаб разрушен.\nНажмите на экран, чтобы переиграть миссию."

        self.hud_callback()
        self.draw_scene()

    def destroy_entity(self, victim):
        if self.is_visible_to_player(victim.x, victim.y):
            self.sfx.play("boom")
        self.explosions.append([victim.x, victim.y, victim.radius * 1.8, 0.42])
        self.craters.append((victim.x, victim.y, victim.radius * 0.95))
        if len(self.craters) > 50:
            self.craters.pop(0)
        if victim in self.entities:
            self.entities.remove(victim)

    def draw_scene(self):
        self.canvas.clear()
        with self.canvas:
            # Реалистичный полевой грунт с мягкой сеткой
            Color(0.20, 0.28, 0.17, 1)
            Rectangle(pos=self.pos, size=self.size)

            Color(0.23, 0.31, 0.19, 1)
            step = dp(48)
            x = self.x
            while x < self.right:
                Line(points=[x, self.y, x, self.top], width=1)
                x += step
            y = self.y
            while y < self.top:
                Line(points=[self.x, y, self.right, y], width=1)
                y += step

            # Грунтовая дорога с обочиной и колеёй
            Color(0.28, 0.26, 0.21, 1)
            Rectangle(pos=(self.center_x - dp(24), self.y), size=(dp(48), self.height))
            Color(0.39, 0.36, 0.29, 1)
            Rectangle(pos=(self.center_x - dp(19), self.y), size=(dp(38), self.height))
            Color(0.30, 0.28, 0.22, 0.8)
            Line(points=[self.center_x - dp(8), self.y, self.center_x - dp(8), self.top], width=1.2)
            Line(points=[self.center_x + dp(8), self.y, self.center_x + dp(8), self.top], width=1.2)

            # Река с песчаным берегом и деревянно-бетонными мостами
            if MISSIONS[self.mission_idx]["river"]:
                Color(0.45, 0.41, 0.30, 1)
                Rectangle(pos=(self.x, self.center_y - dp(24)), size=(self.width, dp(48)))
                Color(0.11, 0.31, 0.50, 1)
                Rectangle(pos=(self.x, self.center_y - dp(19)), size=(self.width, dp(38)))
                Color(0.22, 0.46, 0.68, 0.5)
                Line(points=[self.x, self.center_y - dp(6), self.right, self.center_y - dp(6)], width=1.2)
                Line(points=[self.x, self.center_y + dp(7), self.right, self.center_y + dp(7)], width=1.2)
                for bx in (self.x + self.width * 0.25, self.x + self.width * 0.75):
                    Color(0.44, 0.39, 0.31, 1)
                    Rectangle(pos=(bx - dp(30), self.center_y - dp(24)), size=(dp(60), dp(48)))
                    Color(0.22, 0.20, 0.16, 1)
                    Line(rectangle=(bx - dp(30), self.center_y - dp(24), dp(60), dp(48)), width=2)
                    for plank in range(-18, 20, 6):
                        Line(points=[bx - dp(28), self.center_y + dp(plank), bx + dp(28), self.center_y + dp(plank)], width=1)

            # Воронки
            for cx, cy, crad in self.craters:
                Color(0.11, 0.13, 0.10, 0.8)
                Ellipse(pos=(cx - crad, cy - crad), size=(crad * 2, crad * 2))

            # Природный декор (деревья с тенями и камни)
            for kind, dx, dy, rad in self.decor_props:
                if kind == "tree":
                    Color(0.06, 0.08, 0.05, 0.45)
                    Ellipse(pos=(dx - rad + dp(4), dy - rad - dp(4)), size=(rad * 2, rad * 2))
                    Color(0.13, 0.24, 0.11, 1)
                    Ellipse(pos=(dx - rad, dy - rad), size=(rad * 2, rad * 2))
                    Color(0.19, 0.33, 0.15, 1)
                    Ellipse(pos=(dx - rad * 0.65, dy - rad * 0.55), size=(rad * 1.3, rad * 1.3))
                else:
                    Color(0.32, 0.33, 0.31, 1)
                    Ellipse(pos=(dx - rad, dy - rad * 0.75), size=(rad * 2, rad * 1.5))

            # Нефтяные жилы
            for ox, oy in self.oil_spots:
                Color(0.06, 0.06, 0.07, 1)
                Ellipse(pos=(ox - dp(15), oy - dp(15)), size=(dp(30), dp(30)))
                Color(0.85, 0.65, 0.15, 0.9)
                Line(circle=(ox, oy, dp(16)), width=1.6)

            # Отрисовка техники и построек с тенями и деталями
            for e in self.entities:
                is_p = e.team == "player"
                if not is_p and not self.is_visible_to_player(e.x, e.y):
                    continue

                if e.selected and is_p:
                    Color(0.2, 0.95, 0.35, 0.9)
                    Line(circle=(e.x, e.y, e.radius + dp(6)), width=1.8)

                # Тень на земле (у вертолётов смещена дальше для эффекта высоты)
                sh_off = dp(12) if e.is_air else dp(4)
                Color(0.04, 0.05, 0.04, 0.45)
                if e.is_building:
                    Rectangle(pos=(e.x - e.radius + sh_off, e.y - e.radius - sh_off), size=(e.radius * 2, e.radius * 2))
                else:
                    Ellipse(pos=(e.x - e.radius + sh_off, e.y - e.radius - sh_off), size=(e.radius * 1.9, e.radius * 1.6))

                if e.is_building:
                    if e.kind == "hq":
                        # Бетонное основание и корпус штаба
                        Color(0.26, 0.28, 0.30, 1)
                        Rectangle(pos=(e.x - e.radius, e.y - e.radius), size=(e.radius * 2, e.radius * 2))
                        Color(0.16, 0.44, 0.82, 1) if is_p else Color(0.80, 0.20, 0.20, 1)
                        Rectangle(pos=(e.x - e.radius * 0.78, e.y - e.radius * 0.78), size=(e.radius * 1.56, e.radius * 1.56))
                        Color(0.92, 0.92, 0.92, 0.85)
                        Line(circle=(e.x, e.y, e.radius * 0.38), width=1.6)
                        # Вращающийся радар штаба
                        rx = e.x + math.cos(self.anim_phase) * dp(11)
                        ry = e.y + math.sin(self.anim_phase) * dp(11)
                        Line(points=[e.x, e.y, rx, ry], width=2)
                    else:
                        # Нефтяная вышка с качалкой
                        Color(0.22, 0.24, 0.26, 1)
                        Rectangle(pos=(e.x - e.radius, e.y - e.radius), size=(e.radius * 2, e.radius * 2))
                        Color(0.88, 0.66, 0.14, 1)
                        Line(rectangle=(e.x - e.radius, e.y - e.radius, e.radius * 2, e.radius * 2), width=2)
                        pump_y = e.y + math.sin(self.anim_phase * 1.5) * dp(8)
                        Color(0.9, 0.9, 0.9, 1)
                        Line(points=[e.x - dp(12), e.y, e.x + dp(12), pump_y], width=3)
                else:
                    PushMatrix()
                    Rotate(angle=e.angle, origin=(e.x, e.y))
                    if e.kind == "infantry":
                        Color(0.18, 0.42, 0.72, 1) if is_p else Color(0.72, 0.20, 0.20, 1)
                        Ellipse(pos=(e.x - e.radius, e.y - e.radius), size=(e.radius * 2, e.radius * 2))
                        Color(0.32, 0.68, 0.98, 1) if is_p else Color(0.98, 0.36, 0.36, 1)
                        Ellipse(pos=(e.x - e.radius * 0.55, e.y - e.radius * 0.55), size=(e.radius * 1.1, e.radius * 1.1))
                        Color(0.1, 0.1, 0.1, 1)
                        Line(points=[e.x, e.y, e.x + e.radius + dp(6), e.y], width=2.2)
                    elif e.kind in ("light_tank", "heavy_tank"):
                        # Тёмные гусеницы по бокам
                        Color(0.12, 0.13, 0.14, 1)
                        Rectangle(pos=(e.x - e.radius * 1.05, e.y - e.radius * 0.92), size=(e.radius * 2.1, e.radius * 0.32))
                        Rectangle(pos=(e.x - e.radius * 1.05, e.y + e.radius * 0.60), size=(e.radius * 2.1, e.radius * 0.32))
                        # Бронекорпус
                        Color(0.16, 0.46, 0.80, 1) if is_p else Color(0.78, 0.20, 0.20, 1)
                        Rectangle(pos=(e.x - e.radius * 0.92, e.y - e.radius * 0.66), size=(e.radius * 1.84, e.radius * 1.32))
                        # Башня и люк
                        Color(0.11, 0.30, 0.56, 1) if is_p else Color(0.54, 0.13, 0.13, 1)
                        Ellipse(pos=(e.x - e.radius * 0.54, e.y - e.radius * 0.54), size=(e.radius * 1.08, e.radius * 1.08))
                        Color(0.88, 0.90, 0.92, 1)
                        Line(points=[e.x, e.y, e.x + e.radius + dp(10), e.y], width=3.2 if e.kind == "heavy_tank" else 2.2)
                    elif e.kind == "mlrs":
                        Color(0.12, 0.13, 0.14, 1)
                        Rectangle(pos=(e.x - e.radius, e.y - e.radius * 0.88), size=(e.radius * 2, e.radius * 1.76))
                        Color(0.15, 0.42, 0.72, 1) if is_p else Color(0.76, 0.20, 0.20, 1)
                        Rectangle(pos=(e.x - e.radius * 0.88, e.y - e.radius * 0.68), size=(e.radius * 1.76, e.radius * 1.36))
                        Color(0.95, 0.65, 0.15, 1)
                        for offset in (-dp(5), 0, dp(5)):
                            Line(points=[e.x - dp(7), e.y + offset, e.x + dp(9), e.y + offset], width=2)
                    elif e.kind == "heli":
                        # Хвостовая балка и фюзеляж
                        Color(0.16, 0.44, 0.75, 1) if is_p else Color(0.78, 0.20, 0.20, 1)
                        Line(points=[e.x - e.radius * 1.35, e.y, e.x, e.y], width=3.5)
                        Ellipse(pos=(e.x - e.radius * 0.85, e.y - e.radius * 0.55), size=(e.radius * 1.85, e.radius * 1.1))
                        Color(0.75, 0.92, 1.0, 0.85)
                        Ellipse(pos=(e.x + e.radius * 0.25, e.y - e.radius * 0.35), size=(e.radius * 0.65, e.radius * 0.7))
                    elif e.kind == "turret":
                        Color(0.24, 0.26, 0.28, 1)
                        Ellipse(pos=(e.x - e.radius, e.y - e.radius), size=(e.radius * 2, e.radius * 2))
                        Color(0.20, 0.50, 0.78, 1) if is_p else Color(0.78, 0.22, 0.22, 1)
                        Ellipse(pos=(e.x - e.radius * 0.7, e.y - e.radius * 0.7), size=(e.radius * 1.4, e.radius * 1.4))
                        Color(1, 0.85, 0.2, 1)
                        Line(points=[e.x, e.y, e.x + e.radius + dp(9), e.y], width=2.8)

                    # Вспышка выстрела на срезе ствола
                    if e.muzzle_flash > 0:
                        Color(1.0, 0.92, 0.35, 0.95)
                        Ellipse(pos=(e.x + e.radius + dp(4), e.y - dp(5)), size=(dp(10), dp(10)))
                    PopMatrix()

                    if e.kind == "heli":
                        PushMatrix()
                        Rotate(angle=e.rotor_angle, origin=(e.x, e.y))
                        Color(0.92, 0.96, 1.0, 0.7)
                        Line(points=[e.x - e.radius * 1.45, e.y, e.x + e.radius * 1.45, e.y], width=1.8)
                        Line(points=[e.x, e.y - e.radius * 1.45, e.x, e.y + e.radius * 1.45], width=1.8)
                        PopMatrix()

                bar_w = e.radius * 2
                hp_ratio = max(0.0, e.hp / e.max_hp)
                Color(0.1, 0.1, 0.1, 0.85)
                Rectangle(pos=(e.x - e.radius, e.y + e.radius + dp(4)), size=(bar_w, dp(4)))
                Color(0.2, 0.9, 0.3, 1) if is_p else Color(0.95, 0.25, 0.25, 1)
                Rectangle(pos=(e.x - e.radius, e.y + e.radius + dp(4)), size=(bar_w * hp_ratio, dp(4)))

            for sx, sy, srad, stimer in self.smoke_puffs:
                Color(0.22, 0.22, 0.22, stimer * 0.75)
                Ellipse(pos=(sx - srad, sy - srad), size=(srad * 2, srad * 2))

            for x1, y1, x2, y2, _, team, kind in self.projectiles:
                if kind == "mlrs":
                    Color(1.0, 0.55, 0.15, 1)
                    Line(points=[x1, y1, x2, y2], width=2.6)
                else:
                    Color(1.0, 0.92, 0.35, 1) if team == "player" else Color(1.0, 0.45, 0.25, 1)
                    Line(points=[x1, y1, x2, y2], width=1.8)

            for ex, ey, rad, timer in self.explosions:
                Color(1.0, 0.55, 0.1, timer * 2.2)
                Ellipse(pos=(ex - rad, ey - rad), size=(rad * 2, rad * 2))

            max_seen_y = self.y + dp(160)
            for zx, zy, zrad in self.explored_zones:
                if zy + zrad * 0.85 > max_seen_y:
                    max_seen_y = zy + zrad * 0.85
            if max_seen_y < self.top:
                Color(0.05, 0.07, 0.05, 0.52)
                Rectangle(pos=(self.x, max_seen_y), size=(self.width, self.top - max_seen_y))

                        if self.drag_start and self.drag_current:
                sx, sy = self.drag_start
                cx, cy = self.drag_current
                if math.hypot(cx - sx, cy - sy) > dp(10):
                    rx, ry = min(sx, cx), min(sy, cy)
                    rw, rh = abs(cx - sx), abs(cy - sy)
                    Color(0.2, 0.95, 0.35, 0.18)
                    Rectangle(pos=(rx, ry), size=(rw, rh))
                    Color(0.2, 0.95, 0.35, 0.95)
                    Line(rectangle=(rx, ry, rw, rh), width=1.6)

class ArtOfWarApp(App):
    def build(self):
        self.title = "Art of War 4.0"
        self.sfx = SoundBank(os.path.join(self.user_data_dir, "sfx"))
        is_android = platform == "android"
        top_pad = dp(26) if is_android else dp(4)
        bot_pad = dp(46) if is_android else dp(4)

        root = BoxLayout(orientation="vertical", padding=(0, top_pad, 0, bot_pad))

        meta_bar = BoxLayout(size_hint_y=None, height=dp(36), padding=(dp(6), dp(2)), spacing=dp(5))
        self.btn_mission = Button(text="Миссия 1: Плацдарм", size_hint_x=0.42, background_normal="", background_color=(0.24, 0.36, 0.48, 1), bold=True, font_size=sp(12.5))
        self.btn_diff = Button(text="Средний", size_hint_x=0.31, background_normal="", background_color=(0.35, 0.40, 0.45, 1), bold=True, font_size=sp(12.5))
        self.btn_snd = Button(text="Звук: ВКЛ", size_hint_x=0.27, background_normal="", background_color=(0.20, 0.52, 0.34, 1), bold=True, font_size=sp(12.5))
        meta_bar.add_widget(self.btn_mission)
        meta_bar.add_widget(self.btn_diff)
        meta_bar.add_widget(self.btn_snd)
        root.add_widget(meta_bar)

        top_hud = BoxLayout(size_hint_y=None, height=dp(42), padding=(dp(6), dp(2)), spacing=dp(5))
        self.lbl_money = Label(text="$380", bold=True, font_size=sp(17), color=(0.98, 0.86, 0.28, 1), halign="left")
        self.lbl_money.bind(size=lambda inst, val: setattr(inst, "text_size", val))

        btn_all = Button(text="Все", size_hint_x=None, width=dp(66), background_normal="", background_color=(0.20, 0.58, 0.35, 1), bold=True, font_size=sp(14))
        btn_oil = Button(text="Вышка $200", size_hint_x=None, width=dp(106), background_normal="", background_color=(0.55, 0.42, 0.18, 1), bold=True, font_size=sp(13.5))
        self.btn_air = Button(text="Авиаудар", size_hint_x=None, width=dp(102), background_normal="", background_color=(0.75, 0.28, 0.22, 1), bold=True, font_size=sp(13.5))
        top_hud.add_widget(self.lbl_money)
        top_hud.add_widget(btn_all)
        top_hud.add_widget(btn_oil)
        top_hud.add_widget(self.btn_air)
        root.add_widget(top_hud)

        self.battle = BattleField(hud_callback=self.update_hud, sound_bank=self.sfx)
        root.add_widget(self.battle)

        self.lbl_banner = Label(text="", size_hint_y=None, height=dp(0), bold=True, font_size=sp(15.5), color=(1, 1, 1, 1), halign="center")
        root.add_widget(self.lbl_banner)

        bot_hud = BoxLayout(size_hint_y=None, height=dp(52), padding=dp(3), spacing=dp(3))
        for kind, label_txt in [
            ("infantry", "Пехота\n$60"),
            ("light_tank", "Л.Танк\n$150"),
            ("heavy_tank", "Т.Танк\n$280"),
            ("heli", "Вертолёт\n$240"),
            ("mlrs", "РСЗО\n$320"),
        ]:
            b = Button(text=label_txt, background_normal="", background_color=(0.22, 0.34, 0.48, 1), bold=True, font_size=sp(12), halign="center")
            b.bind(on_release=lambda inst, k=kind: self.battle.spawn_unit("player", k))
            bot_hud.add_widget(b)

        self.btn_turret = Button(text="Турель\n$180", background_normal="", background_color=(0.22, 0.34, 0.48, 1), bold=True, font_size=sp(12), halign="center")
        self.btn_turret.bind(on_release=lambda *_: self.battle.toggle_turret_placement())
        bot_hud.add_widget(self.btn_turret)

        self.btn_mission.bind(on_release=lambda *_: self.battle.next_mission())
        self.btn_diff.bind(on_release=lambda *_: (self.battle.cycle_difficulty(), self.update_hud()))
        self.btn_snd.bind(on_release=self.toggle_sound)
        btn_all.bind(on_release=lambda *_: self.battle.select_all_player_units())
        btn_oil.bind(on_release=lambda *_: self.battle.build_oil_derrick())
        self.btn_air.bind(on_release=lambda *_: self.battle.toggle_airstrike())
        root.add_widget(bot_hud)
        return root

    def toggle_sound(self, *_):
        self.sfx.enabled = not self.sfx.enabled
        self.btn_snd.text = "Звук: ВКЛ" if self.sfx.enabled else "Звук: ВЫКЛ"
        self.btn_snd.background_color = (0.20, 0.52, 0.34, 1) if self.sfx.enabled else (0.45, 0.30, 0.30, 1)

    def update_hud(self):
        b = self.battle
        self.lbl_money.text = f"${b.player_money}"
        self.btn_mission.text = f"Миссия {MISSIONS[b.mission_idx]['name']}"
        self.btn_diff.text = b.difficulty

        if b.placing_turret:
            self.btn_turret.text = "Точка..."
            self.btn_turret.background_color = (0.85, 0.48, 0.12, 1)
        else:
            self.btn_turret.text = "Турель\n$180"
            self.btn_turret.background_color = (0.22, 0.34, 0.48, 1)

        if b.aiming_airstrike:
            self.btn_air.text = "Цель!.."
            self.btn_air.background_color = (0.95, 0.55, 0.10, 1)
        elif b.airstrike_cd > 0:
            self.btn_air.text = f"Авиа {int(b.airstrike_cd)}с"
            self.btn_air.background_color = (0.35, 0.38, 0.42, 1)
        else:
            self.btn_air.text = "Авиаудар"
            self.btn_air.background_color = (0.78, 0.24, 0.20, 1)

        if b.game_over:
            self.lbl_banner.text = b.game_over
            self.lbl_banner.height = dp(54)
        else:
            self.lbl_banner.text = ""
            self.lbl_banner.height = dp(0)

if __name__ == "__main__":
    ArtOfWarApp().run()
    
