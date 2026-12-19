"""Load a continuous sequence of stills and move the camera towards a focal point."""

from PIL import Image, ImageOps


def asset(folder, name):
    path = (folder / name).resolve()
    if not path.is_relative_to(folder.resolve()):
        raise ValueError("Assets must be inside the storyboard folder")
    return path


def ease(value):
    value = max(0.0, min(1.0, value))
    return value * value * (3 - 2 * value)


def camera(world, x, y, zoom, *, resolution):
    width, height = resolution
    dx, dy = width / (2 * zoom), height / (2 * zoom)
    bounds = (x - dx, y - dy, x + dx, y + dy)
    bounds = (max(0, bounds[0]), max(0, bounds[1]), min(width, bounds[2]), min(height, bounds[3]))
    return world.transform(
        resolution, Image.Transform.EXTENT, bounds, Image.Resampling.BICUBIC
    ).convert("RGB")


class Storyboard:
    def __init__(self, storyboard, folder):
        self.shots = storyboard["scenes"]
        duration = storyboard["duration_seconds"]
        if (
            not self.shots
            or self.shots[0]["start"] != 0
            or self.shots[-1]["end"] != duration
            or any(shot["end"] - shot["start"] <= shot.get("hold", 0) for shot in self.shots)
            or any(a["end"] != b["start"] for a, b in zip(self.shots, self.shots[1:]))
        ):
            raise ValueError("The storyboard must have continuous, positive-length shots")

        resolution = storyboard["resolution"]
        self.resolution = resolution["width"], resolution["height"]
        if any(not isinstance(n, int) or n <= 0 or n % 2 for n in self.resolution):
            raise ValueError("H.264 output requires positive even dimensions")
        if len({s["scene_id"] for s in self.shots}) != len(self.shots):
            raise ValueError("Use a unique scene_id for each scene")
        for shot in self.shots:
            x, y = shot.get("focus", (0.5, 0.5))
            if not (
                0 <= x <= 1
                and 0 <= y <= 1
                and shot.get("zoom", 1) >= 1
                and shot.get("hold", 0) >= 0
            ):
                raise ValueError("Invalid focus, zoom or hold")
        self.stills = []
        for shot in self.shots:
            with Image.open(asset(folder, shot["image"])) as source:
                still = ImageOps.fit(
                    source.convert("RGB"), self.resolution, Image.Resampling.LANCZOS
                )
            self.stills.append(still)

    def picture(self, index, time):
        return self.stills[index]

    def frame(self, index, time):
        shot = self.shots[index]
        moving_seconds = shot["end"] - shot["start"] - shot.get("hold", 0)
        zoom = 1 + (shot.get("zoom", 1) - 1) * ease(time / moving_seconds)
        width, height = self.resolution
        crop_width = width / zoom
        crop_height = height / zoom
        focus_x, focus_y = shot.get("focus", (0.5, 0.5))
        x = crop_width / 2 + (width - crop_width) * focus_x
        y = crop_height / 2 + (height - crop_height) * focus_y
        return camera(self.picture(index, time), x, y, zoom, resolution=self.resolution)
