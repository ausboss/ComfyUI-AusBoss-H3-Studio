# ComfyUI-AusBoss-H3-Studio

One ComfyUI node that makes a whole video with MiniMax H3: a main prompt, a row of parts (0-5s, 5-10s and on) and the
pictures, clip and sounds they use. Make a part, look at it, redo it if you want, then make the next one, which carries on
from it. Or make them all in one go.

This is a side pack while the node is being tried out. It is not part of ComfyUI-AusBoss.

- How to use it: [js/docs/AUSBOSS_NODES_H3Studio.md](js/docs/AUSBOSS_NODES_H3Studio.md)
- A workflow to start from: `example_workflows/h3-studio.json`. Its loaders name the files to download. It also uses the
  LoRA Loader from [ComfyUI-AusBoss](https://github.com/ausboss/ComfyUI-AusBoss).

## Install

Put this folder in ComfyUI's `custom_nodes` and restart ComfyUI. It needs nothing besides what ComfyUI has.

## Tests

```bash
python -m unittest discover -s tests   # with ComfyUI's Python
node --test tests/*.test.mjs
```

`nodes/_h3_*_helpers.py`, `nodes/_route_errors.py`, `js/shared/` and `js/canvas_passthrough/` are copies from
ComfyUI-AusBoss. Change them there first.
