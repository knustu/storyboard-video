"""Feathered pose transitions and local head movement."""

import math
from bisect import bisect_right

import cv2
import numpy as np
from PIL import Image, ImageOps

from storyboard import Storyboard, asset, ease


def smooth_unit(values):
    values = np.clip(values, 0.0, 1.0)
    return values * values * (3.0 - 2.0 * values)


def sample(image, coordinates):
    return cv2.remap(image, coordinates, None, cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)


class LocalPicture:
    def __init__(self, base, bounds):
        self.base = base
        self.width, self.height = base.size
        dimensions = (self.width, self.height, self.width, self.height)
        self.box = tuple(round(coordinate * size) for coordinate, size in zip(bounds, dimensions))
        left, top, right, bottom = self.box
        if not (0 <= left < right <= self.width and 0 <= top < bottom <= self.height):
            raise ValueError(f"Invalid action bounds: {bounds}")
        self.patch = np.asarray(base.crop(self.box))
        y, x = np.mgrid[: bottom - top, : right - left].astype(np.float32)
        self.grid = np.dstack((x, y))
        feather = 21
        alpha = np.ones_like(x)
        for active, distance in (
            (left > 0, x),
            (top > 0, y),
            (right < self.width, right - left - 1 - x),
            (bottom < self.height, bottom - top - 1 - y),
        ):
            if active:
                alpha = np.minimum(alpha, smooth_unit(distance / feather))
        self.mask = Image.fromarray(np.rint(alpha * 255).astype(np.uint8))

    def position(self, point):
        return np.array(
            (point[0] * self.width - self.box[0], point[1] * self.height - self.box[1]),
            dtype=np.float32,
        )

    def composite(self, patch):
        picture = self.base.copy()
        picture.paste(Image.fromarray(patch), self.box[:2], self.mask)
        return picture


class PoseTransition:
    """Blend two crops, preserving the optional fast switch across occlusions."""

    def __init__(self, first, last, stepped):
        self.first, self.last, self.stepped = first, last, stepped

    def at(self, amount):
        if self.stepped:
            amount = 0.5 * amount if amount < 0.5 else 0.5 + 0.5 * amount
        return cv2.addWeighted(self.first, 1 - amount, self.last, amount, 0)


class PoseAction:
    def __init__(self, local, spec, length, assets):
        self.local = local
        keys = spec["keys"]
        self.times = [key["at"] for key in keys]
        if (
            len(keys) < 2
            or keys[0]["image"] is not None
            or not 0 <= self.times[0] < self.times[-1] <= length
            or any(a >= b for a, b in zip(self.times, self.times[1:]))
        ):
            raise ValueError(f"Invalid pose timing for {spec['scene_id']}")

        self.poses = [local.patch]
        for key in keys[1:]:
            with Image.open(asset(assets, key["image"])) as source:
                pose = ImageOps.fit(
                    source.convert("RGB"), local.base.size, Image.Resampling.LANCZOS
                )
                self.poses.append(np.asarray(pose.crop(local.box)))
        stepped = spec.get("stepped_segments", [])
        self.curves = [
            PoseTransition(first, last, i in stepped)
            for i, (first, last) in enumerate(zip(self.poses, self.poses[1:]))
        ]
        self.held = local.composite(self.poses[-1])

    def at(self, time):
        if time <= self.times[0]:
            return self.local.base
        if time >= self.times[-1]:
            return self.held
        i = bisect_right(self.times, time) - 1
        progress = ease((time - self.times[i]) / (self.times[i + 1] - self.times[i]))
        return self.local.composite(self.curves[i].at(progress))


class HeadNod:
    def __init__(self, local, spec, length):
        self.local = local
        self.start, self.peak, self.end = (spec[key] for key in ("start", "peak", "end"))
        if not 0 <= self.start < self.peak < self.end <= length:
            raise ValueError("The head nod must fit inside the shot")
        self.pivot = local.position(spec["pivot"])
        center = local.position(spec["center"])
        radius = np.array(spec["radius"], dtype=np.float32) * (local.width, local.height)
        location = (local.grid - center) / radius
        self.weight = smooth_unit((1.0 - np.linalg.norm(location, axis=2)) / 0.34).astype(
            np.float32
        )
        self.degrees = spec["degrees"]
        self.drop = spec["drop_px"]

    def at(self, time):
        if not self.start < time < self.end:
            return self.local.base
        if time <= self.peak:
            strength = ease((time - self.start) / (self.peak - self.start))
        else:
            strength = ease((self.end - time) / (self.end - self.peak))
        amount = self.weight * strength
        theta = np.float32(math.radians(self.degrees)) * amount
        x, y = np.moveaxis(self.local.grid - self.pivot, -1, 0)
        y = y - self.drop * amount
        cos, sin = np.cos(theta), np.sin(theta)
        coordinates = np.dstack((cos * x + sin * y, cos * y - sin * x)) + self.pivot
        return self.local.composite(sample(self.local.patch, coordinates))


class MotionCut(Storyboard):
    def __init__(self, storyboard, folder, manifest, assets):
        super().__init__(storyboard, folder)
        self.actions = {}
        specs = {action["scene_id"]: action for action in manifest["actions"]}
        if not specs.keys() <= {shot["scene_id"] for shot in self.shots}:
            raise ValueError("An action points to an unknown shot")
        for i, shot in enumerate(self.shots):
            spec = specs.get(shot["scene_id"])
            if spec:
                local = LocalPicture(self.stills[i], spec["box"])
                length = shot["end"] - shot["start"]
                self.actions[i] = (
                    HeadNod(local, spec["nod"], length)
                    if "nod" in spec
                    else PoseAction(local, spec, length, assets)
                )
                print(f"Action {shot['scene_id']} loaded", flush=True)

    def picture(self, index, time):
        action = self.actions.get(index)
        return action.at(time) if action else super().picture(index, time)
