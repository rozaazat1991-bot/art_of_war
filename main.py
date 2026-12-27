import math
import random
from kivy.app import App
from kivy.clock import Clock
from kivy.core.window import Window
from kivy.graphics import Color, Ellipse, Line, Rectangle, PushMatrix, PopMatrix, Rotate
from kivy.metrics import dp, sp
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.button import Button
from kivy.uix.label import Label
from kivy.uix.widget import Widget
from kivy.utils import platform

Window.clearcolor = (0.12, 0.15, 0.12, 1)

UNIT_SPECS = {
    "infantry": {"name": "Пехота", "cost": 60, "hp": 55, "speed": 68, "range": 115, "dmg": 9, "cd": 0.65, "radius": 9},
    "light_tank": {"name": "Лёгкий танк", "cost": 150, "hp": 160, "speed": 92, "range": 155, "dmg": 24, "cd": 1.15, "radius": 15},
    "heavy_tank": {"name": "Тяжёлый танк", "cost": 300, "hp": 340, "speed": 58, "range": 195, "dmg": 52, "cd": 1.75, "radius": 19},
    "turret": {"name": "Турель", "cost": 180, "hp": 260, "speed": 0, "range": 210, "dmg": 30, "cd": 0.95, "radius": 16},
}

class Entity:
    def __init__(self, team, kind, x, y, is_building=False):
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
        self.angle = 0.0 if team == "player" else 180.0
        self.cooldown = 0.0

        if is_building:
            if kind == "hq":
                self.max_hp = 1200
                self.radius = 34
                self.range = 170
                self.dmg = 18
                self.cd = 1.2
            elif kind == "derrick":
                self.max_hp = 450
                self.radius = 22
                self.range = 0
                self.dmg = 0
                self.cd = 0
        else:
            spec = UNIT_SPECS[kind]
            self.max_hp = spec["hp"]
            self.speed = spec["speed"]
            self.range = spec["range"]
            self.dmg = spec["dmg"]
            self.cd = spec["cd"]
            self.radius = spec["radius"]

        self.hp = self.max_hp

class BattleField(Widget):
    def __init__(self, hud_callback, **kwargs):
        super().__init__(**kwargs)
        self.hud_callback = hud_callback
        self.entities = []
        self.projectiles = []
        self.explosions = []
        self.oil_spots = []
        self.player_money = 350
        self.enemy_money = 350
        self.income_timer = 0.0
        self.ai_timer = 2.0
        self.game_over = None
        self.initialized = False

        # Режим установки турели и рамка выделения
        self.placing_turret = False
        self.drag_start = None
        self.drag_current = None

        self.bind(size=self.on_resize)
        Clock.schedule_interval(self.update, 1.0 / 30.0)

    def on_resize(self, *_):
        if not self.initialized and self.width > 100 and self.height > 100:
            self.reset_battle()

    def reset_battle(self):
        self.initialized = True
        self.entities.clear()
        self.projectiles.clear()
        self.explosions.clear()
        self.player_money = 350
        self.enemy_money = 350
        self.game_over = None
        self.placing_turret = False
        self.drag_start = None
        self.drag_current = None

        w, h = self.width, self.height
        self.oil_spots = [
            (self.x + w * 0.25, self.y + h * 0.24),
            (self.x + w * 0.75, self.y + h * 0.76),
            (self.x + w * 0.22, self.y + h * 0.72),
            (self.x + w * 0.78, self.y + h * 0.28),
        ]

        self.entities.append(Entity("player", "hq", self.center_x, self.y + dp(62), is_building=True))
        self.entities.append(Entity("enemy", "hq", self.center_x, self.top - dp(62), is_building=True))
        self.entities.append(Entity("player", "light_tank", self.center_x - dp(35), self.y + dp(130)))
        self.entities.append(Entity("player", "infantry", self.center_x + dp(15), self.y + dp(130)))
        self.entities.append(Entity("player", "infantry", self.center_x + dp(40), self.y + dp(130)))
        self.entities.append(Entity("enemy", "light_tank", self.center_x, self.top - dp(130)))
        self.entities.append(Entity("enemy", "infantry", self.center_x - dp(35), self.top - dp(130)))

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
            sx = hq.x + random.uniform(-dp(55), dp(55))
            sy = hq.y + dp(55)
            u = Entity("player", kind, sx, sy)
            u.selected = True
            self.entities.append(u)
            return True
        else:
            if self.enemy_money < spec["cost"]:
                return False
            self.enemy_money -= spec["cost"]
            hq = self.get_hq("enemy")
            if not hq:
                return False
            sx = hq.x + random.uniform(-dp(55), dp(55))
            sy = hq.y - dp(55)
            self.entities.append(Entity("enemy", kind, sx, sy))
            return True

    def toggle_turret_placement(self):
        if self.game_over:
            return
        if self.placing_turret:
            self.placing_turret = False
        elif self.player_money >= UNIT_SPECS["turret"]["cost"]:
            self.placing_turret = True
        self.hud_callback(self.player_money, self.game_over, self.placing_turret)

    def build_oil_derrick(self):
        if self.game_over or self.player_money < 200:
            return False
        for ox, oy in self.oil_spots:
            occupied = any(math.hypot(e.x - ox, e.y - oy) < dp(28) for e in self.entities)
            if not occupied:
                self.player_money -= 200
                self.entities.append(Entity("player", "derrick", ox, oy, is_building=True))
                return True
        return False

    def select_all_player_units(self):
        self.placing_turret = False
        for e in self.entities:
            if e.team == "player" and not e.is_building and e.kind != "turret":
                e.selected = True

    def get_hq(self, team):
        for e in self.entities:
            if e.team == team and e.is_building and e.kind == "hq":
                return e
        return None
        
    def on_touch_down(self, touch):
        if not self.collide_point(*touch.pos):
            return super().on_touch_down(touch)
        if self.game_over:
            self.reset_battle()
            return True

        tx, ty = touch.x, touch.y

        # Если включён режим постройки турели в выбранную точку
        if self.placing_turret:
            cost = UNIT_SPECS["turret"]["cost"]
            if self.player_money >= cost:
                blocked = any(math.hypot(e.x - tx, e.y - ty) < e.radius + dp(18) for e in self.entities)
                if not blocked:
                    self.player_money -= cost
                    px = max(self.x + dp(22), min(self.right - dp(22), tx))
                    py = max(self.y + dp(22), min(self.top - dp(22), ty))
                    self.entities.append(Entity("player", "turret", px, py))
                    self.placing_turret = False
                    self.hud_callback(self.player_money, self.game_over, self.placing_turret)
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

        # Если провели пальцем/мышью рамку (> 18 dp) — выделяем все свои войска внутри рамки
        if math.hypot(ex - sx, ey - sy) > dp(18):
            min_x, max_x = min(sx, ex), max(sx, ex)
            min_y, max_y = min(sy, ey), max(sy, ey)
            found = []
            for e in self.entities:
                if e.team == "player" and not e.is_building and e.kind != "turret":
                    if min_x <= e.x <= max_x and min_y <= e.y <= max_y:
                        found.append(e)
            if found:
                for other in self.entities:
                    other.selected = False
                for u in found:
                    u.selected = True
            return True

        # Одиночный клик: проверка атаки по врагу
        tx, ty = ex, ey
        clicked_enemy = None
        for e in self.entities:
            if e.team == "enemy" and math.hypot(e.x - tx, e.y - ty) <= e.radius + dp(14):
                clicked_enemy = e
                break

        if clicked_enemy:
            selected_units = [u for u in self.entities if u.team == "player" and u.selected and not u.is_building and u.kind != "turret"]
            if not selected_units:
                self.select_all_player_units()
                selected_units = [u for u in self.entities if u.team == "player" and u.selected and not u.is_building and u.kind != "turret"]
            for u in selected_units:
                u.attack_target = clicked_enemy
                u.has_move_order = False
            return True

        # Одиночный клик по своему юниту — выделение
        for e in self.entities:
            if e.team == "player" and not e.is_building and e.kind != "turret":
                if math.hypot(e.x - tx, e.y - ty) <= e.radius + dp(14):
                    for other in self.entities:
                        other.selected = False
                    e.selected = True
                    return True

        # Иначе — движение выделенных войск в точку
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

    def update(self, dt):
        if not self.initialized or self.game_over:
            self.draw_scene()
            return

        self.income_timer += dt
        if self.income_timer >= 1.0:
            self.income_timer -= 1.0
            p_derricks = sum(1 for e in self.entities if e.team == "player" and e.is_building and e.kind == "derrick")
            e_derricks = sum(1 for e in self.entities if e.team == "enemy" and e.is_building and e.kind == "derrick")
            self.player_money += 18 + p_derricks * 22
            self.enemy_money += 20 + e_derricks * 22

        self.ai_timer -= dt
        if self.ai_timer <= 0:
            self.ai_timer = random.uniform(2.6, 4.2)
            choice = random.choice(["infantry", "infantry", "light_tank", "heavy_tank"])
            self.spawn_unit("enemy", choice)
            for e in self.entities:
                if e.team == "enemy" and not e.is_building and not e.has_move_order:
                    p_hq = self.get_hq("player")
                    if p_hq:
                        e.target_x = p_hq.x + random.uniform(-dp(45), dp(45))
                        e.target_y = p_hq.y + dp(60)
                        e.has_move_order = True

        for e in list(self.entities):
            if e.cooldown > 0:
                e.cooldown -= dt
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
                        self.projectiles.append([e.x, e.y, e.attack_target.x, e.attack_target.y, 0.14, e.team])
                        e.attack_target.hp -= e.dmg
                        if e.attack_target.hp <= 0:
                            self.explosions.append([e.attack_target.x, e.attack_target.y, e.attack_target.radius * 1.6, 0.35])
                            if e.attack_target in self.entities:
                                self.entities.remove(e.attack_target)
                            e.attack_target = None
                elif not e.is_building and e.speed > 0:
                    step = min(dist, e.speed * dt)
                    e.x += (dx / max(1e-5, dist)) * step
                    e.y += (dy / max(1e-5, dist)) * step
            elif not e.is_building and e.has_move_order and e.speed > 0:
                dx = e.target_x - e.x
                dy = e.target_y - e.y
                dist = math.hypot(dx, dy)
                if dist <= dp(6):
                    e.has_move_order = False
                else:
                    e.angle = math.degrees(math.atan2(dy, dx))
                    step = min(dist, e.speed * dt)
                    e.x += (dx / dist) * step
                    e.y += (dy / dist) * step

        units = [u for u in self.entities if not u.is_building and u.speed > 0]
        for i in range(len(units)):
            for j in range(i + 1, len(units)):
                u1, u2 = units[i], units[j]
                dx, dy = u2.x - u1.x, u2.y - u1.y
                d = math.hypot(dx, dy)
                min_d = u1.radius + u2.radius + dp(3)
                if 0 < d < min_d:
                    push = (min_d - d) * 0.5
                    nx, ny = dx / d, dy / d
                    u1.x -= nx * push
                    u1.y -= ny * push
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

        if not self.get_hq("enemy"):
            self.game_over = "ПОБЕДА! Вражеский штаб уничтожен!\nНажмите на экран, чтобы сыграть снова."
        elif not self.get_hq("player"):
            self.game_over = "ПОРАЖЕНИЕ! Ваш штаб разрушен.\nНажмите на экран, чтобы начать заново."

        self.hud_callback(self.player_money, self.game_over, self.placing_turret)
        self.draw_scene()

    def draw_scene(self):
        self.canvas.clear()
        with self.canvas:
            Color(0.22, 0.30, 0.20, 1)
            Rectangle(pos=self.pos, size=self.size)

            Color(0.26, 0.34, 0.23, 1)
            step = dp(48)
            x = self.x
            while x < self.right:
                Line(points=[x, self.y, x, self.top], width=1)
                x += step
            y = self.y
            while y < self.top:
                Line(points=[self.x, y, self.right, y], width=1)
                y += step

            Color(0.36, 0.34, 0.28, 1)
            Rectangle(pos=(self.center_x - dp(22), self.y), size=(dp(44), self.height))

            for ox, oy in self.oil_spots:
                Color(0.08, 0.08, 0.09, 1)
                Ellipse(pos=(ox - dp(14), oy - dp(14)), size=(dp(28), dp(28)))
                Color(0.85, 0.65, 0.15, 1)
                Line(circle=(ox, oy, dp(15)), width=1.5)

            for e in self.entities:
                is_p = e.team == "player"
                if e.selected and is_p:
                    Color(0.2, 0.95, 0.35, 0.9)
                    Line(circle=(e.x, e.y, e.radius + dp(5)), width=1.8)

                if e.is_building:
                    Color(0.18, 0.45, 0.85, 1) if is_p else Color(0.82, 0.22, 0.22, 1)
                    Rectangle(pos=(e.x - e.radius, e.y - e.radius), size=(e.radius * 2, e.radius * 2))
                    Color(0.12, 0.15, 0.18, 1)
                    Line(rectangle=(e.x - e.radius, e.y - e.radius, e.radius * 2, e.radius * 2), width=2)
                else:
                    PushMatrix()
                    Rotate(angle=e.angle, origin=(e.x, e.y))
                    if e.kind == "infantry":
                        Color(0.25, 0.65, 0.98, 1) if is_p else Color(0.95, 0.32, 0.32, 1)
                        Ellipse(pos=(e.x - e.radius, e.y - e.radius), size=(e.radius * 2, e.radius * 2))
                        Color(0.1, 0.1, 0.1, 1)
                        Line(points=[e.x, e.y, e.x + e.radius + dp(5), e.y], width=2)
                    elif e.kind in ("light_tank", "heavy_tank"):
                        Color(0.16, 0.48, 0.85, 1) if is_p else Color(0.82, 0.22, 0.22, 1)
                        Rectangle(pos=(e.x - e.radius, e.y - e.radius * 0.78), size=(e.radius * 2, e.radius * 1.56))
                        Color(0.12, 0.28, 0.52, 1) if is_p else Color(0.55, 0.14, 0.14, 1)
                        Ellipse(pos=(e.x - e.radius * 0.55, e.y - e.radius * 0.55), size=(e.radius * 1.1, e.radius * 1.1))
                        Color(0.9, 0.9, 0.9, 1)
                        Line(points=[e.x, e.y, e.x + e.radius + dp(9), e.y], width=3 if e.kind == "heavy_tank" else 2)
                    elif e.kind == "turret":
                        Color(0.22, 0.52, 0.78, 1)
                        Ellipse(pos=(e.x - e.radius, e.y - e.radius), size=(e.radius * 2, e.radius * 2))
                        Color(1, 0.85, 0.2, 1)
                        Line(points=[e.x, e.y, e.x + e.radius + dp(8), e.y], width=2.5)
                    PopMatrix()

                bar_w = e.radius * 2
                hp_ratio = max(0.0, e.hp / e.max_hp)
                Color(0.1, 0.1, 0.1, 0.8)
                Rectangle(pos=(e.x - e.radius, e.y + e.radius + dp(4)), size=(bar_w, dp(4)))
                Color(0.2, 0.9, 0.3, 1) if is_p else Color(0.95, 0.25, 0.25, 1)
                Rectangle(pos=(e.x - e.radius, e.y + e.radius + dp(4)), size=(bar_w * hp_ratio, dp(4)))

            for x1, y1, x2, y2, _, team in self.projectiles:
                Color(1.0, 0.92, 0.35, 1) if team == "player" else Color(1.0, 0.45, 0.25, 1)
                Line(points=[x1, y1, x2, y2], width=2)

            for ex, ey, rad, timer in self.explosions:
                Color(1.0, 0.55, 0.1, timer * 2.5)
                Ellipse(pos=(ex - rad, ey - rad), size=(rad * 2, rad * 2))

            # Зелёная тактическая рамка выделения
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
        self.title = "Art of War: Battle"
        is_android = platform == "android"
        top_pad = dp(26) if is_android else dp(4)
        bot_pad = dp(46) if is_android else dp(4)

        root = BoxLayout(orientation="vertical", padding=(0, top_pad, 0, bot_pad))

        top_hud = BoxLayout(size_hint_y=None, height=dp(44), padding=(dp(8), dp(4)), spacing=dp(6))
        self.lbl_money = Label(text="$350", bold=True, font_size=sp(18), color=(0.98, 0.86, 0.28, 1), halign="left")
        self.lbl_money.bind(size=lambda inst, val: setattr(inst, "text_size", val))

        btn_all = Button(text="Все войска", size_hint_x=None, width=dp(115), background_normal="", background_color=(0.20, 0.58, 0.35, 1), bold=True, font_size=sp(14.5))
        btn_oil = Button(text="Вышка $200", size_hint_x=None, width=dp(115), background_normal="", background_color=(0.55, 0.42, 0.18, 1), bold=True, font_size=sp(14.5))
        top_hud.add_widget(self.lbl_money)
        top_hud.add_widget(btn_all)
        top_hud.add_widget(btn_oil)
        root.add_widget(top_hud)

        self.battle = BattleField(hud_callback=self.update_hud)
        root.add_widget(self.battle)

        self.lbl_banner = Label(text="", size_hint_y=None, height=dp(0), bold=True, font_size=sp(16), color=(1, 1, 1, 1), halign="center")
        root.add_widget(self.lbl_banner)

        bot_hud = BoxLayout(size_hint_y=None, height=dp(54), padding=dp(4), spacing=dp(4))
        for kind, label_txt in [
            ("infantry", "Пехота\n$60"),
            ("light_tank", "Л.Танк\n$150"),
            ("heavy_tank", "Т.Танк\n$300"),
        ]:
            b = Button(text=label_txt, background_normal="", background_color=(0.22, 0.34, 0.48, 1), bold=True, font_size=sp(13.5), halign="center")
            b.bind(on_release=lambda inst, k=kind: self.battle.spawn_unit("player", k))
            bot_hud.add_widget(b)

        self.btn_turret = Button(text="Турель\n$180", background_normal="", background_color=(0.22, 0.34, 0.48, 1), bold=True, font_size=sp(13.5), halign="center")
        self.btn_turret.bind(on_release=lambda *_: self.battle.toggle_turret_placement())
        bot_hud.add_widget(self.btn_turret)

        btn_all.bind(on_release=lambda *_: self.battle.select_all_player_units())
        btn_oil.bind(on_release=lambda *_: self.battle.build_oil_derrick())
        root.add_widget(bot_hud)
        return root

    def update_hud(self, money, game_over_text, placing_turret=False):
        self.lbl_money.text = f"${money}"
        if placing_turret:
            self.btn_turret.text = "Место\nтурели..."
            self.btn_turret.background_color = (0.85, 0.48, 0.12, 1)
        else:
            self.btn_turret.text = "Турель\n$180"
            self.btn_turret.background_color = (0.22, 0.34, 0.48, 1)

        if game_over_text:
            self.lbl_banner.text = game_over_text
            self.lbl_banner.height = dp(56)
        else:
            self.lbl_banner.text = ""
            self.lbl_banner.height = dp(0)

if __name__ == "__main__":
    ArtOfWarApp().run()
    
