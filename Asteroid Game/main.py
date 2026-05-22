# main.py
import pygame
import random
from settings import *
from sprites import *

pygame.init()
WIN = pygame.display.set_mode((WIDTH, HEIGHT))
pygame.display.set_caption("Space Defender: Apex")

# Fonts (Must be initialized after pygame.init())
font_large = pygame.font.SysFont("comicsans", 60, bold=True)
font_medium = pygame.font.SysFont("comicsans", 30)
font_small = pygame.font.SysFont("comicsans", 20)

def draw_ui(surface, score, health, boss=None):
    score_text = font_medium.render(f"Score: {score}", True, WHITE)
    surface.blit(score_text, (10, 10))
    pygame.draw.rect(surface, RED, (10, 50, 100, 15))
    pygame.draw.rect(surface, GREEN, (10, 50, max(0, health), 15))
    pygame.draw.rect(surface, WHITE, (10, 50, 100, 15), 2)
    
    if boss and boss.phase == "ATTACKING":
        pygame.draw.rect(surface, DARK_RED, (WIDTH//2 - 200, 20, 400, 20))
        pygame.draw.rect(surface, RED, (WIDTH//2 - 200, 20, 400 * (boss.hp / boss.max_hp), 20))
        pygame.draw.rect(surface, WHITE, (WIDTH//2 - 200, 20, 400, 20), 2)

def main():
    clock = pygame.time.Clock()
    state = "MENU"
    
    starfield = ParallaxStarfield()
    all_sprites = pygame.sprite.Group()
    mobs = pygame.sprite.Group()
    bullets = pygame.sprite.Group()
    enemy_bullets = pygame.sprite.Group()
    powerups = pygame.sprite.Group()
    particles = pygame.sprite.Group()
    
    player = Player()
    boss = None
    score = 0
    shake_timer = 0

    def spawn_particles(center, color, count=10):
        for _ in range(count):
            p = Particle(center, color)
            all_sprites.add(p); particles.add(p)

    def reset_game():
        nonlocal score, player, boss, shake_timer
        all_sprites.empty(); mobs.empty(); bullets.empty(); enemy_bullets.empty(); powerups.empty(); particles.empty()
        player = Player()
        all_sprites.add(player)
        boss = None
        score = 0
        shake_timer = 0

    running = True
    while running:
        clock.tick(FPS)
        keys = pygame.key.get_pressed()

        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                running = False
            if event.type == pygame.KEYDOWN and event.key == pygame.K_SPACE:
                if state in ["MENU", "GAMEOVER", "VICTORY"]:
                    reset_game()
                    state = "PLAY"

        if state == "PLAY":
            if keys[pygame.K_SPACE]: 
                player.shoot(all_sprites, bullets)

            if score >= 500 and not boss:
                boss = Boss(all_sprites, enemy_bullets)
                all_sprites.add(boss)

            if not boss and random.randint(1, max(20, 60 - score//10)) == 1:
                enemy_class = Chaser if random.random() > 0.7 else Asteroid
                m = enemy_class(player) if enemy_class == Chaser else enemy_class()
                all_sprites.add(m); mobs.add(m)

            all_sprites.update()

            # Collisions: Bullets hitting Mobs
            hits = pygame.sprite.groupcollide(mobs, bullets, False, True, pygame.sprite.collide_circle)
            for hit in hits:
                hit.hp -= 1
                if hit.hp <= 0:
                    score += hit.size
                    spawn_particles(hit.rect.center, ORANGE, 15)
                    hit.kill()
                    if random.random() > 0.92:
                        pow = PowerUp(hit.rect.center)
                        all_sprites.add(pow); powerups.add(pow)

            # Collisions: Bullets hitting Boss
            if boss:
                boss_hits = pygame.sprite.spritecollide(boss, bullets, True, pygame.sprite.collide_circle)
                for _ in boss_hits:
                    boss.hp -= 1
                    spawn_particles(boss.rect.midbottom, RED, 5)
                    if boss.hp <= 0:
                        spawn_particles(boss.rect.center, YELLOW, 100)
                        boss.kill()
                        state = "VICTORY"

            # Collisions: Player hitting Powerups
            for p in pygame.sprite.spritecollide(player, powerups, True):
                if p.type == 'health': 
                    player.health = min(100, player.health + 25)
                elif p.type == 'weapon': 
                    player.weapon_level = min(3, player.weapon_level + 1)

            # Collisions: Player taking damage
            damage_taken = False
            for hit in pygame.sprite.spritecollide(player, mobs, True, pygame.sprite.collide_circle):
                player.health -= 20
                damage_taken = True
                spawn_particles(player.rect.center, CYAN, 15)
            
            for hit in pygame.sprite.spritecollide(player, enemy_bullets, True):
                player.health -= 15
                damage_taken = True

            if damage_taken:
                shake_timer = 10
                player.weapon_level = max(1, player.weapon_level - 1)
                if player.health <= 0:
                    player.kill()
                    state = "GAMEOVER"

        # Render Loop
        render_surface = pygame.Surface((WIDTH, HEIGHT))
        render_surface.fill(BLACK)
        
        shake_x, shake_y = 0, 0
        if shake_timer > 0:
            shake_x, shake_y = random.randint(-5, 5), random.randint(-5, 5)
            shake_timer -= 1
            render_surface.fill(DARK_RED)

        starfield.update_and_draw(render_surface, dy_offset=shake_y)

        if state == "MENU":
            text_surf = font_large.render("APEX DEFENDER", True, CYAN)
            render_surface.blit(text_surf, text_surf.get_rect(center=(WIDTH//2, HEIGHT//2 - 50)))
            text_surf = font_medium.render("Press SPACE to Start", True, WHITE)
            render_surface.blit(text_surf, text_surf.get_rect(center=(WIDTH//2, HEIGHT//2 + 20)))

        elif state == "PLAY":
            all_sprites.draw(render_surface)
            draw_ui(render_surface, score, player.health, boss)

        elif state == "GAMEOVER":
            text_surf = font_large.render("SYSTEM FAILURE", True, RED)
            render_surface.blit(text_surf, text_surf.get_rect(center=(WIDTH//2, HEIGHT//2 - 50)))
            text_surf = font_medium.render(f"Final Score: {score}", True, WHITE)
            render_surface.blit(text_surf, text_surf.get_rect(center=(WIDTH//2, HEIGHT//2 + 20)))

        elif state == "VICTORY":
            text_surf = font_large.render("BOSS DEFEATED", True, YELLOW)
            render_surface.blit(text_surf, text_surf.get_rect(center=(WIDTH//2, HEIGHT//2 - 50)))
            text_surf = font_medium.render(f"Final Score: {score + 1000}", True, WHITE)
            render_surface.blit(text_surf, text_surf.get_rect(center=(WIDTH//2, HEIGHT//2 + 20)))

        WIN.blit(render_surface, (shake_x, shake_y))
        pygame.display.flip()

    pygame.quit()

if __name__ == "__main__":
    main()