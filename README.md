# ComfyUI-AusBoss-H3-Studio

One ComfyUI node that makes a whole video with MiniMax H3: a main prompt, a row of parts (0-5s, 5-10s and on) and the
pictures, clip and sounds they use. Make a part, look at it, redo it if you want, then make the next one, which carries on
from it. Or make them all in one go.

This is a side pack while the node is being tried out. It is not part of ComfyUI-AusBoss.

- How to use it: [js/docs/AUSBOSS_NODES_H3Studio.md](js/docs/AUSBOSS_NODES_H3Studio.md)
- A workflow to start from: `example_workflows/h3-studio.json`. Its loaders name the files to download. It also uses the
  LoRA Loader from [ComfyUI-AusBoss](https://github.com/ausboss/ComfyUI-AusBoss).

## Install

1. Update ComfyUI (tested on 0.49.0).
2. Install **ComfyUI-AusBoss** from the ComfyUI Manager. The example workflow uses its LoRA Loader and note.
3. Put this folder in ComfyUI's `custom_nodes` and restart ComfyUI. There is nothing else to install.
4. Open `example_workflows/h3-studio.json`. The note on the right links every model file and says where it goes.

You need five files to start, about 45 GB. **References** and **Write the parts** use three more, about 32 GB. Until you
have those, ComfyUI marks their loaders red. You can still make videos from words or a start picture.

## Tests

```bash
python -m unittest discover -s tests   # with ComfyUI's Python
node --test tests/*.test.mjs
```

`nodes/_h3_*_helpers.py`, `nodes/_route_errors.py`, `js/shared/` and `js/canvas_passthrough/` are copies from
ComfyUI-AusBoss. Change them there first.
