"""Render the CP2 result as a poster and a silent evidence walkthrough."""

from __future__ import annotations

import io
import json
import os
import struct
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from backend.services.experiment_outputs import new_run_directory, write_text_once

ARTIFACTS = ROOT / "artifacts"
WIDTH, HEIGHT = 1280, 720
INK, PAPER, MUTED = "#152421", "#eef6ef", "#4b6e65"
GREEN, RULE = "#21604a", "#b8d5ca"


def font(size: int, *, bold: bool = False):
    windows_fonts = Path(os.environ.get("WINDIR", "C:/Windows")) / "Fonts"
    candidates = (
        windows_fonts / ("segoeuib.ttf" if bold else "segoeui.ttf"),
        "DejaVuSans-Bold.ttf" if bold else "DejaVuSans.ttf",
    )
    for candidate in candidates:
        try:
            return ImageFont.truetype(str(candidate), size)
        except OSError:
            continue
    return ImageFont.load_default(size=size)


def page(title: str, subtitle: str) -> tuple[Image.Image, ImageDraw.ImageDraw]:
    image = Image.new("RGB", (WIDTH, HEIGHT), PAPER)
    draw = ImageDraw.Draw(image)
    draw.rectangle((0, 0, WIDTH, 20), fill=GREEN)
    draw.text((72, 62), title, font=font(48, bold=True), fill=INK)
    draw.text((74, 131), subtitle, font=font(24), fill=MUTED)
    draw.line((74, 185, 1206, 185), fill=RULE, width=2)
    return image, draw


def walkthrough_frame(title: str, subtitle: str, lines: list[str], number: int) -> Image.Image:
    image, draw = page(title, subtitle)
    for index, line in enumerate(lines):
        draw.text((76, 244 + index * 63), line, font=font(29), fill=INK)
    draw.text((76, 636), f"CP2  /  Synthetic rehearsal                                              {number} / 5",
              font=font(22, bold=True), fill=GREEN)
    return image


def chunk(name: bytes, body: bytes) -> bytes:
    return name + struct.pack("<I", len(body)) + body + b"\0" * (len(body) % 2)


def write_video(path: Path, frames: list[Image.Image], seconds_per_scene: int) -> None:
    """Write Motion JPEG frames in a standard AVI container at one frame per second."""
    encoded = []
    for frame in frames:
        buffer = io.BytesIO()
        frame.save(buffer, format="JPEG", quality=88)
        encoded.extend([buffer.getvalue()] * seconds_per_scene)
    count, maximum = len(encoded), max(map(len, encoded))
    header = struct.pack(
        "<14I", 1_000_000, maximum, 0, 0x10, count, 0, 1, maximum, WIDTH, HEIGHT, 0, 0, 0, 0
    )
    stream = struct.pack(
        "<4s4sIHH8I4h",
        b"vids", b"MJPG", 0, 0, 0, 0, 1, 1, 0, count, maximum, 0xFFFFFFFF, 0,
        0, 0, WIDTH, HEIGHT,
    )
    bitmap = struct.pack("<IiiHH4sIiiII", 40, WIDTH, HEIGHT, 1, 24, b"MJPG", WIDTH * HEIGHT * 3, 0, 0, 0, 0)
    headers = chunk(b"LIST", b"hdrl" + chunk(b"avih", header) +
                    chunk(b"LIST", b"strl" + chunk(b"strh", stream) + chunk(b"strf", bitmap)))
    movie = io.BytesIO()
    movie.write(b"movi")
    index = io.BytesIO()
    for frame in encoded:
        index.write(struct.pack("<4sIII", b"00dc", 0x10, movie.tell(), len(frame)))
        movie.write(chunk(b"00dc", frame))
    path.write_bytes(chunk(b"RIFF", b"AVI " + headers + chunk(b"LIST", movie.getvalue()) +
                           chunk(b"idx1", index.getvalue())))


def main() -> None:
    report = json.loads((ARTIFACTS / "cp2_rehearsal.json").read_text(encoding="utf-8"))
    if not report["rehearsal_passed"]:
        raise SystemExit("Review media requires a completed rehearsal")
    output = new_run_directory("cp2-review-media")
    summary = report["summary"]
    trial = report["trials"][0]
    cases = {case["id"]: case for case in trial["cases"]}
    negatives = [case for case in cases.values() if case["id"].startswith("NT-")]
    exposure_commit = cases["NT-1"]["audit_input"][0]["details"]["commit_sha"]
    stages = [
        ("Detecting secrets across Git history", "Current files, historical findings, and issuer evidence",
         ["Current-source fixture detected", "The exposed database URI was removed from HEAD.",
          f"The O2 scanner found the removed URI in commit {exposure_commit[:8]}."]),
        ("Deletion leaves the exposure open", "NT-1 deposits a history finding with an active issuer record",
         [f"Issuer status  /  {cases['NT-1']['candidate']['validity']}",
          "Closure held  /  original credential still active", "The historical finding remains in the audit evidence."]),
        ("Verify the linked replacement", "The owner-controlled SQLite issuer verifies both credential records",
         [f"Original before response  /  {cases['representative']['candidate']['validity']}",
          f"Original after response  /  {cases['representative']['post_response_validity']}",
          "Linked replacement active  /  rotation verified"]),
        ("Exercise the five negative conditions", "One trial covers the following initial holds and recovery checks",
         [f"{case['id']}  /  {case['candidate']['decision'].replace('_', ' ')}  /  recovered"
          for case in negatives]),
        ("Formal acceptance remains on hold", "Results from the local, synthetic campaign",
         [f"{summary['kpi2_candidate_accuracy_percent']:.0f}% validity accuracy on the fixed oracle",
          f"{summary['kpi4_unsafe_closures']} unsafe closures across {len(report['trials']) * len(cases)} cases",
          "Independent review and historical detection improvement pending."]),
    ]
    frames = [walkthrough_frame(*scene, index) for index, scene in enumerate(stages, start=1)]
    write_video(output / "cp2_demo.avi", frames, seconds_per_scene=8)
    log = ["# CP2 demonstration video log", ""]
    for index, (title, subtitle, lines) in enumerate(stages):
        log.extend([f"## 00:{index * 8:02d} {title}", "", subtitle + ".", "",
                    *[f"- {line}" for line in lines], ""])
    write_text_once(output / "cp2-demo-log.md", "\n".join(log))

    poster, draw = page("Detecting secrets across Git history", "A capstone rehearsal linking exposure to issuer-side rotation evidence")
    points = [
        ("Problem", "Removing a source file can leave a credential reachable in Git history."),
        ("Method", "Use the same history scan for both arms. Read validity from an isolated issuer."),
        ("Rotation", "Confirm that the original is inactive and its linked replacement is active."),
        ("Rehearsal", f"{len(report['trials'])} trials, {summary['kpi5_negative_conditions_correctly_diagnosed']} negative-condition diagnoses, "
                      f"{summary['kpi4_unsafe_closures']} unsafe closures."),
        ("Gate decision", "Hold for detector improvement, independent review, and approved scoring."),
    ]
    for index, (label, description) in enumerate(points):
        y = 225 + index * 79
        draw.text((74, y), label, fill=GREEN, font=font(22, bold=True))
        draw.text((265, y - 2), description, fill=INK, font=font(23))
        draw.line((74, y + 49, 1206, y + 49), fill=RULE, width=1)
    draw.text((74, 646), "Evidence  /  artifacts/cp2_rehearsal.json", fill=MUTED, font=font(20))
    poster.save(output / "cp2_poster.png")
    print(f"Evidence: {output}")


if __name__ == "__main__":
    main()
