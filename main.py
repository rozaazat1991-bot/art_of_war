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

Window.clearcolor = (0.12, 0.15, 0.12, 1)

UNIT_SPECS = {
    "infantry": {"name": "Пехота", "cost": 60, "hp": 55, "speed": 68, "range": 115, "dmg": 9, "cd": 0.65, "radius": 9, "build_t": 2.0},
    "light_tank": {"name": "Лёгкий танк", "cost": 150, "hp": 160, "speed": 92, "range": 155, "dmg": 24, "cd": 1.15, "radius": 15, "build_t": 3.5},
    "heavy_tank": {"name": "Тяжёлый танк", "cost": 300, "hp": 340, "speed": 58, "range": 195, "dmg": 52, "cd": 1.75, "radius": 19, "build_t": 5.5},
    "turret": {"name": "Турель", "cost": 180, "hp": 260, "speed": 0, "range": 210, "dmg": 30, "cd": 0.95, "radius": 16, "build_t": 3.0},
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

        w, h = self.width, self.height
        self.oil_spots = [
            (w * 0.25, h * 0.24),
            (w * 0.75, h * 0.76),
            (w * 0.22, h * 0.72),
            (w * 0.78, h * 0.28),
        ]

        # Базы сторон
        self.entities.append(Entity("player", "hq", w * 0.5, dp(65), is_building=True))
        self.entities.append(Entity("enemy", "hq", w * 0.5, h - dp(65), is_building=True))

        # Стартовые отряды игрока
        self.entities.append(Entity("player", "light_tank", w * 0.42, dp(135)))
        self.entities.append(Entity("player", "infantry", w * 0.52, dp(135)))
        self.entities.append(Entity("player", "infantry", w * 0.58, dp(135)))

        # Стартовые силы противника
        self.entities.append(Entity("enemy", "light_tank", w * 0.50, h - dp(135)))
        self.entities.append(Entity("enemy", "infantry", w * 0.42, h - dp(135)))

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
            if kind == "turret":
                ang = random.uniform(0.3, 2.8)
                sx = max(dp(30), min(self.width - dp(30), hq.x + math.cos(ang) * dp(75)))
                sy = max(dp(30), min(self.height - dp(30), hq.y + math.sin(ang) * dp(75)))
            else:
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
            u = Entity("enemy", kind, sx, sy)
            self.entities.append(u)
            return True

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

        # Проверка нажатия по врагу (приказ атаковать)
        clicked_enemy = None
        for e in self.entities:
            if e.team == "enemy" and math.hypot(e.x - tx, e.y - ty) <= e.radius + dp(14):
                clicked_enemy = e
                break

        if clicked_enemy:
            selected_units = [u for u in self.entities if u.team == "player" and u.selected and not u.is_building]
            if not selected_units:
                self.select_all_player_units()
                selected_units = [u for u in self.entities if u.team == "player" and u.selected and not u.is_building]
            for u in selected_units:
                u.attack_target = clicked_enemy
                u.has_move_order = False
            return True

        # Проверка нажатия по своему юниту (выделение)
        for e in self.entities:
            if e.team == "player" and not e.is_building and e.kind != "turret":
                if math.hypot(e.x - tx, e.y - ty) <= e.radius + dp(14):
                    for other in self.entities:
                        other.selected = False
                    e.selected = True
                    return True

        # Иначе — приказ выделенным войскам двигаться в точку
        selected_units = [u for u in self.entities if u.team == "player" and u.selected and not u.is_building and u.kind != "turret"]
        if selected_units:
            count = len(selected_units)
            for idx, u in enumerate(selected_units):
                angle = (2 * math.pi * idx) / max(1, count)
                spread = dp(18) if count > 1 else 0
                u.target_x = max(dp(20), min(self.width - dp(20), tx + math.cos(angle) * spread))
                u.target_y = max(dp(20), min(self.height - dp(20), ty + math.sin(angle) * spread))
                u.has_move_order = True
                u.attack_target = None
        return True

    def update(self, dt):
        if not self.initialized or self.game_over:
            self.draw_scene()
            return

        # Экономика (базовый доход + нефтевышки)
        self.income_timer += dt
        if self.income_timer >= 1.0:
            self.income_timer -= 1.0
            p_derricks = sum(1 for e in self.entities if e.team == "player" and e.is_building and e.kind == "derrick")
            e_derricks = sum(1 for e in self.entities if e.team == "enemy" and e.is_building and e.kind == "derrick")
            self.player_money += 18 + p_derricks * 22
            self.enemy_money += 20 + e_derricks * 22

        # ИИ противника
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

        # Логика юнитов и стрельбы
        for e in list(self.entities):
            if e.cooldown > 0:
                e.cooldown -= dt

            if e.attack_target and e.attack_target not in self.entities:
                e.attack_target = None

            # Автопоиск ближайшего врага в радиусе огня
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

            # Бой или движение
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

        # Расталкивание юнитов, чтобы не слипались в одну точку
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

        # Снаряды и взрывы
        for p in list(self.projectiles):
            p[4] -= dt
            if p[4] <= 0:
                self.projectiles.remove(p)
        for ex in list(self.explosions):
            ex[3] -= dt
            if ex[3] <= 0:
                self.explosions.remove(ex)

        # Проверка победы/поражения
        if not self.get_hq("enemy"):
            self.game_over = "ПОБЕДА! Вражеский штаб уничтожен!\nНажмите на экран, чтобы сыграть снова."
        elif not self.get_hq("player"):
            self.game_over = "ПОРАЖЕНИЕ! Ваш штаб разрушен.\nНажмите на экран, чтобы начать заново."

        self.hud_callback(self.player_money, self.game_over)
        self.draw_scene()

    def draw_scene(self):
        self.canvas.clear()
        with self.canvas:
            # Фон карты (трава и тактическая сетка)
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

            # Центральная дорога
            Color(0.36, 0.34, 0.28, 1)
            Rectangle(pos=(self.center_x - dp(22), self.y), size=(dp(44), self.height))

            # Нефтяные жилы
            for ox, oy in self.oil_spots:
                Color(0.08, 0.08, 0.09, 1)
                Ellipse(pos=(ox - dp(14), oy - dp(14)), size=(dp(28), dp(28)))
                Color(0.85, 0.65, 0.15, 1)
                Line(circle=(ox, oy, dp(15)), width=1.5)

            # Отрисовка зданий и войск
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

                # Полоска здоровья
                bar_w = e.radius * 2
                hp_ratio = max(0.0, e.hp / e.max_hp)
                Color(0.1, 0.1, 0.1, 0.8)
                Rectangle(pos=(e.x - e.radius, e.y + e.radius + dp(4)), size=(bar_w, dp(4)))
                Color(0.2, 0.9, 0.3, 1) if is_p else Color(0.95, 0.25, 0.25, 1)
                Rectangle(pos=(e.x - e.radius, e.y + e.radius + dp(4)), size=(bar_w * hp_ratio, dp(4)))

            # Трассеры выстрелов
            for x1, y1, x2, y2, _, team in self.projectiles:
                Color(1.0, 0.92, 0.35, 1) if team == "player" else Color(1.0, 0.45, 0.25, 1)
                Line(points=[x1, y1, x2, y2], width=2)

            # Взрывы
            for ex, ey, rad, timer in self.explosions:
                Color(1.0, 0.55, 0.1, timer * 2.5)
                Ellipse(pos=(ex - rad, ey - rad), size=(rad * 2, rad * 2))

class ArtOfWarApp(App):
    def build(self):
        self.title = "Art of War: Battle"
        root = BoxLayout(orientation="vertical")

        # Верхняя панель ресурсов и статуса
        top_hud = BoxLayout(size_hint_y=None, height=dp(44), padding=(dp(8), dp(4)), spacing=dp(6))
        self.lbl_money = Label(text="Ресурсы: $350", bold=True, font_size=sp(17), color=(0.98, 0.86, 0.28, 1), halign="left")
        self.lbl_money.bind(size=lambda inst, val: setattr(inst, "text_size", val))

        btn_all = Button(text="Все войска", size_hint_x=None, width=dp(115), background_normal="", background_color=(0.20, 0.58, 0.35, 1), bold=True, font_size=sp(14.5))
        btn_oil = Button(text="Вышка $200", size_hint_x=None, width=dp(115), background_normal="", background_color=(0.55, 0.42, 0.18, 1), bold=True, font_size=sp(14.5))
        top_hud.add_widget(self.lbl_money)
        top_hud.add_widget(btn_all)
        top_hud.add_widget(btn_oil)
        root.add_widget(top_hud)

        # Поле боя
        self.battle = BattleField(hud_callback=self.update_hud)
        root.add_widget(self.battle)

        # Плашка победы/поражения
        self.lbl_banner = Label(text="", size_hint_y=None, height=dp(0), bold=True, font_size=sp(16), color=(1, 1, 1, 1), halign="center")
        root.add_widget(self.lbl_banner)

        # Нижняя панель заказа войск
        bot_hud = BoxLayout(size_hint_y=None, height=dp(54), padding=dp(4), spacing=dp(4))
        for kind, label_txt in [
            ("infantry", "Пехота\n$60"),
            ("light_tank", "Л.Танк\n$150"),
            ("heavy_tank", "Т.Танк\n$300"),
            ("turret", "Турель\n$180"),
        ]:
            b = Button(text=label_txt, background_normal="", background_color=(0.22, 0.34, 0.48, 1), bold=True, font_size=sp(13.5), halign="center")
            b.bind(on_release=lambda inst, k=kind: self.battle.spawn_unit("player", k))
            bot_hud.add_widget(b)

        btn_all.bind(on_release=lambda *_: self.battle.select_all_player_units())
        btn_oil.bind(on_release=lambda *_: self.battle.build_oil_derrick())
        root.add_widget(bot_hud)
        return root

    def update_hud(self, money, game_over_text):
        self.lbl_money.text = f"Ресурсы: ${money}"
        if game_over_text:
            self.lbl_banner.text = game_over_text
            self.lbl_banner.height = dp(56)
        else:
            self.lbl_banner.text = ""
            self.lbl_banner.height = dp(0)

if __name__ == "__main__":
    ArtOfWarApp().run()
    
