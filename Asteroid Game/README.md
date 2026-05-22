# Space Defender: Apex 🚀

A robust, object-oriented 2D arcade shooter built entirely in Python using Pygame. 

This project was developed to demonstrate core software engineering principles, including Object-Oriented Programming (OOP), state machine logic, separation of concerns, and performant game loops.

## ✨ Technical Highlights

* **Architecture (Separation of Concerns):** The codebase is modularized into settings, sprite classes, and the main game loop, mimicking real-world software architecture.
* **Polymorphism & Inheritance:** Implements a base `BaseEnemy` class that branches into specific variants (`Asteroid`, `Chaser`) with unique update logic.
* **Entity Component System (ECS):** Utilizes Pygame's `Sprite` and `Group` classes for O(1) rendering and bulk entity updates.
* **State Machine Logic:** Manages game lifecycles seamlessly across multiple states (Menu, Play, Game Over, Victory).
* **"Juice" & UX Engineering:** Features custom mathematical rendering offsets for dynamic screen-shake, impact flashes, and a multi-layered parallax starfield for 3D depth perception.
* **Memory Management:** Includes a dynamic particle generator that handles its own velocity physics and garbage collection (lifetime bounds) without slowing down the main thread.

## 📁 Project Structure

\`\`\`text
├── main.py        # Entry point, game loop, and state machine manager
├── sprites.py     # OOP entity classes (Player, Enemies, Boss, Particles)
├── settings.py    # Global configuration, constants, and color palettes
├── requirements.txt
└── README.md
\`\`\`

## 🚀 Installation & Execution

1. Clone this repository:
   \`\`\`bash
   git clone https://github.com/yourusername/space-defender-apex.git
   cd space-defender-apex
   \`\`\`

2. Install the required dependencies (preferably in a virtual environment):
   \`\`\`bash
   pip install -r requirements.txt
   \`\`\`

3. Run the game:
   \`\`\`bash
   python main.py
   \`\`\`

## 🎮 Controls

* **Movement:** Arrow Keys or `W`, `A`, `S`, `D`
* **Shoot:** `Spacebar` (Hold for continuous fire)
* **Start/Restart Game:** `Spacebar`

## 🏆 Gameplay Mechanics

* **Progression:** The enemy spawn rate scales dynamically based on your current score.
* **Power-ups:** Defeated enemies have a chance to drop Weapon Upgrades (Purple) or Health Packs (Green).
* **Boss Phase:** Reaching 500 points triggers a state-shift, pausing normal enemy spawns and initiating a Boss fight with unique attack patterns.