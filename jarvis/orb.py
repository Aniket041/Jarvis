"""Procedural particle surface for the UI; never captures or analyzes audio."""
import math
import tkinter as tk


class ParticleOrb(tk.Canvas):
    def __init__(self, parent, background, **kwargs):
        super().__init__(parent, background=background, highlightthickness=0, **kwargs)
        self.active = False
        self.paused = True
        self.phase = 0.0
        self.job = None
        self.points = []
        # Regular latitude rings produce the woven, dotted surface in the reference.
        for row in range(1, 30):
            latitude = math.pi * row / 30
            for col in range(56):
                longitude = 2 * math.pi * col / 56
                item = self.create_oval(0, 0, 1, 1, outline='')
                self.points.append((item, latitude, longitude))
        self.bind('<Configure>', lambda event: self.draw())
        self.tick()

    def destroy(self):
        if self.job is not None:
            try:
                self.after_cancel(self.job)
            except tk.TclError:
                pass
            self.job = None
        super().destroy()

    def set_status(self, status):
        value = status.lower()
        self.paused = any(word in value for word in ('paused', 'pausing', 'ready', 'error'))
        self.active = any(word in value for word in ('awake', 'speaking', 'processing', 'working', 'recognizing'))

    def tick(self):
        self.phase += 0.035 if self.active else 0.012
        if self.winfo_ismapped() and not self.paused:
            self.draw()
        self.job = self.after(80, self.tick)

    def draw(self):
        width, height = self.winfo_width(), self.winfo_height()
        radius = min(width * .35, height * .39)
        phase = self.phase
        rotation = phase * .25
        cr, sr = math.cos(rotation), math.sin(rotation)
        for item, lat, lon in self.points:
            ripple = 1 + .12 * math.sin(5 * lon + phase) * math.sin(3 * lat - phase) + .045 * math.cos(7 * lat + phase)
            x = math.sin(lat) * math.cos(lon) * ripple
            y = math.cos(lat) * ripple
            z = math.sin(lat) * math.sin(lon) * ripple
            x, z = x * cr + z * sr, z * cr - x * sr
            # Tilt the woven surface diagonally, like a softly folded sphere.
            x, y = x * .91 - y * .41, x * .41 + y * .91
            depth = max(0, min(1, (z + 1.2) / 2.4))
            perspective = 1 + z * .10
            px, py = width / 2 + x * radius * perspective, height / 2 + y * radius * perspective
            size = .45 + depth * .85
            red = int(55 + 170 * depth)
            green = int(35 + 115 * depth)
            blue = int(100 + 150 * depth)
            self.coords(item, px-size, py-size, px+size, py+size)
            self.itemconfigure(item, fill=f'#{red:02x}{green:02x}{blue:02x}')
