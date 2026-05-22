# sprites.py
import pygame
import random
from settings import *

class ParallaxStarfield:
    def __init__(self):
        self.stars = [
            [[random.randint(0, WIDTH), random.randint(0, HEIGHT), 1, (100, 100, 100)] for _ in range(50)],
            [[random.randint(0, WIDTH), random.randint(0, HEIGHT), 2, (170, 170, 170)] for _ in range(30)],
            [[random.randint(0, WIDTH), random.randint(0, HEIGHT), 4, WHITE] for _ in range(15)]
        ]

    def update_and_draw(self, surface, dy_offset=0):
        for layer in self.stars:
            for star in layer:
                star[1] += star[2] + dy_offset
                if star[1] > HEIGHT:
                    star[0] = random.randint(0, WIDTH)
                    star[1] = 0
                pygame.draw.circle(surface, star[3], (int(star[0]), int(star[1])), star[2])


class Player(pygame.sprite.Sprite):
    def __init__(self):
        super().__init__()
        self.image = pygame.Surface((50, 50), pygame.SRCALPHA)
        pygame.draw.polygon(self.image, CYAN, [(25, 0), (0, 50), (25, 40), (50, 50)])
        self.rect = self.image.get_rect(center=(WIDTH // 2, HEIGHT - 40))
        self.radius = 20
        
        self.speed = 7
        self.health = 100
        self.weapon_level = 1
        self.last_shot = pygame.time.get_ticks()
        self.shoot_delay = 200

    def update(self):
        keys = pygame.key.get_pressed()
        if (keys[pygame.K_LEFT] or keys[pygame.K_a]) and self.rect.left > 0:
            self.rect.x -= self.speed
        if (keys[pygame.K_RIGHT] or keys[pygame.K_d]) and self.rect.right < WIDTH:
            self.rect.x += self.speed
        if (keys[pygame.K_UP] or keys[pygame.K_w]) and self.rect.top > 0:
            self.rect.y -= self.speed
        if (keys[pygame.K_DOWN] or keys[pygame.K_s]) and self.rect.bottom < HEIGHT:
            self.rect.y += self.speed

    def shoot(self, all_sprites, bullets):
        now = pygame.time.get_ticks()
        if now - self.last_shot > self.shoot_delay:
            self.last_shot = now
            if self.weapon_level == 1:
                b = Bullet(self.rect.centerx, self.rect.top)
                all_sprites.add(b); bullets.add(b)
            elif self.weapon_level == 2:
                b1 = Bullet(self.rect.left + 10, self.rect.centery)
                b2 = Bullet(self.rect.right - 10, self.rect.centery)
                all_sprites.add(b1, b2); bullets.add(b1, b2)
            else:
                b1 = Bullet(self.rect.centerx, self.rect.top)
                b2 = Bullet(self.rect.left, self.rect.centery, -3)
                b3 = Bullet(self.rect.right, self.rect.centery, 3)
                all_sprites.add(b1, b2, b3); bullets.add(b1, b2, b3)


class BaseEnemy(pygame.sprite.Sprite):
    def __init__(self, size, hp, color):
        super().__init__()
        self.size = size
        self.hp = hp
        self.image = pygame.Surface((size, size), pygame.SRCALPHA)
        pygame.draw.circle(self.image, color, (size//2, size//2), size//2)
        self.rect = self.image.get_rect(center=(random.randint(size, WIDTH-size), random.randint(-150, -50)))
        self.radius = int(size * 0.85 / 2)
        self.speed_y = random.uniform(2, 5)
        self.speed_x = random.uniform(-1.5, 1.5)

    def update(self):
        self.rect.y += self.speed_y
        self.rect.x += self.speed_x
        if self.rect.top > HEIGHT + 10 or self.rect.left < -50 or self.rect.right > WIDTH + 50:
            self.kill()


class Asteroid(BaseEnemy):
    def __init__(self):
        super().__init__(size=random.randint(30, 60), hp=3, color=RED)
        pygame.draw.circle(self.image, DARK_RED, (self.size//2, self.size//2), self.size//3)


class Chaser(BaseEnemy):
    def __init__(self, target):
        super().__init__(size=30, hp=1, color=PURPLE)
        self.target = target
        self.speed_y = 6

    def update(self):
        if self.target.rect.centerx > self.rect.centerx: self.speed_x = 2
        elif self.target.rect.centerx < self.rect.centerx: self.speed_x = -2
        super().update()


class Boss(pygame.sprite.Sprite):
    def __init__(self, all_sprites, enemy_bullets):
        super().__init__()
        self.all_sprites = all_sprites
        self.enemy_bullets = enemy_bullets
        
        self.image = pygame.Surface((150, 100), pygame.SRCALPHA)
        pygame.draw.ellipse(self.image, DARK_RED, [0, 0, 150, 100])
        pygame.draw.ellipse(self.image, RED, [20, 20, 110, 60])
        self.rect = self.image.get_rect(center=(WIDTH // 2, -100))
        self.radius = 50
        
        self.max_hp = 150
        self.hp = self.max_hp
        self.speed_x = 3
        self.phase = "ENTERING"
        self.last_shot = pygame.time.get_ticks()

    def update(self):
        if self.phase == "ENTERING":
            self.rect.y += 2
            if self.rect.top >= 20: self.phase = "ATTACKING"
        elif self.phase == "ATTACKING":
            self.rect.x += self.speed_x
            if self.rect.right >= WIDTH or self.rect.left <= 0:
                self.speed_x *= -1
            
            now = pygame.time.get_ticks()
            if now - self.last_shot > 800:
                self.last_shot = now
                for angle in [-2, 0, 2]:
                    b = Bullet(self.rect.centerx, self.rect.bottom, speed_x=angle, color=RED, direction=1)
                    self.all_sprites.add(b)
                    self.enemy_bullets.add(b)


class Bullet(pygame.sprite.Sprite):
    def __init__(self, x, y, speed_x=0, color=YELLOW, direction=-1):
        super().__init__()
        self.image = pygame.Surface((6, 15), pygame.SRCALPHA)
        pygame.draw.ellipse(self.image, color, [0, 0, 6, 15])
        self.rect = self.image.get_rect(midbottom=(x, y) if direction == -1 else (x, y))
        self.speed_y = 12 * direction
        self.speed_x = speed_x

    def update(self):
        self.rect.y += self.speed_y
        self.rect.x += self.speed_x
        if self.rect.bottom < 0 or self.rect.top > HEIGHT:
            self.kill()


class Particle(pygame.sprite.Sprite):
    def __init__(self, center, color):
        super().__init__()
        self.image = pygame.Surface((6, 6), pygame.SRCALPHA)
        pygame.draw.circle(self.image, color, (3, 3), 3)
        self.rect = self.image.get_rect(center=center)
        self.vel_x = random.uniform(-5, 5)
        self.vel_y = random.uniform(-5, 5)
        self.lifetime = random.randint(15, 30)

    def update(self):
        self.rect.x += self.vel_x
        self.rect.y += self.vel_y
        self.lifetime -= 1
        if self.lifetime <= 0: self.kill()


class PowerUp(pygame.sprite.Sprite):
    def __init__(self, center):
        super().__init__()
        self.type = 'weapon' if random.random() > 0.5 else 'health'
        self.image = pygame.Surface((20, 20), pygame.SRCALPHA)
        color = PURPLE if self.type == 'weapon' else GREEN
        pygame.draw.rect(self.image, color, [0, 0, 20, 20], border_radius=4)
        self.rect = self.image.get_rect(center=center)
        self.speed_y = 3

    def update(self):
        self.rect.y += self.speed_y
        if self.rect.top > HEIGHT: self.kill()