"""ASTRAL AGE — entrypoint for the make.fun grader (stdlib only).

The video (video.mp4) and its 8-still sheet (keyframes.jpg) are made ahead
of time by gen_video.py on the builder's own machine. This program simply
hands the sheet to the grader: it copies keyframes.jpg to /output/entry.png
and prints that path.
"""
import os
import shutil

out = os.path.join(os.environ.get("MAKEFUN_OUTPUT_DIR", "/output"), "entry.png")
shutil.copyfile(os.path.join(os.path.dirname(os.path.abspath(__file__)), "keyframes.jpg"), out)
print(out)
